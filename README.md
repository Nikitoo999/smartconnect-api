# SmartConnect API

API REST académica de Programación Back End (TI3041), INACAP. El segundo avance integra Personas y Propiedades en `feature/permisos-propiedades`, a partir de `origin/main` en `905c1c0`. La operación principal es asignar una persona a una vivienda con un tipo de participación y un período de vigencia.

## Instalación reproducible en PowerShell

Se verificó con Python 3.11, Django 5.2, Django REST Framework, SimpleJWT, python-dotenv y SQLite. Las versiones exactas están en `requirements.txt`. Desde la copia de la rama de trabajo, junto a `manage.py`, ejecutar:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

En una instalación nueva, generar el archivo local a partir de la plantilla. Este comando usa creación exclusiva y escribe la clave directamente en disco. Si ya existe un `.env`, conservarlo. Cada entorno necesita su propia clave. Una clave compartida anteriormente debe rotarse, lo que invalida los JWT emitidos con ella.

```powershell
python -c "from pathlib import Path; from secrets import token_urlsafe; plantilla=Path('.env.example').read_text().strip(); f=open('.env','x',encoding='utf-8'); f.write(plantilla+token_urlsafe(64)+'\n'); f.close()"
```

`.env` y `db.sqlite3` están ignorados por Git. `DEBUG=True` corresponde al desarrollo local. Para comenzar con una SQLite **nueva e independiente**, ejecutar en la misma sesión:

```powershell
$env:SMARTCONNECT_SQLITE_PATH = Join-Path $env:TEMP ("smartconnect-" + [guid]::NewGuid() + ".sqlite3")
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py migrate
python manage.py showmigrations
python manage.py createsuperuser
python manage.py runserver
```

La API local escucha en `http://127.0.0.1:8000/`. Mantener la misma ruta de SQLite para retomar los datos de la demostración. Sin la variable se utiliza `db.sqlite3` del proyecto.

## SQLite existente y reconciliación pendiente

La base local inspeccionada registra `propiedades.0001_initial`, `0002_terreno_administrador`, `0003_asignacionvivienda` y `0004_asignacionterreno_puntoacceso`. Django marca como pendientes las migraciones oficiales `0002_puntoacceso` y `0003_terreno_administrador_asignacionvivienda`. La columna `propiedades_terreno.administrador_id` ya existe. También existen las tablas locales `asignacion_vivienda`, `asignacion_terreno` y `punto_acceso`, esta última con una FK adicional a Vivienda. Las tres estaban vacías en la inspección. El esquema oficial usa `propiedades_asignacionvivienda` y `propiedades_puntoacceso`. Aplicar el plan sobre el original colisionaría con la columna existente.

1. Conservar el original y su respaldo privado. Usar la API de backup de SQLite y verificar `PRAGMA integrity_check`, las claves foráneas y la equivalencia de esquema y filas. Tratar el respaldo como datos privados.
2. Crear otra base con las migraciones oficiales. En una copia del respaldo, inventariar todas las tablas, índices, FK y recuentos. Acordar el mapeo de IDs, permisos y tipos de contenido de Django, así como el destino de las relaciones locales sin equivalente.
3. Ensayar la transferencia de datos a la base nueva en orden de dependencias, conservando PK y FK. Mantener el historial de migraciones generado por Django en el destino. Comparar filas, restricciones, secuencias y `PRAGMA foreign_key_check`; ejecutar las pruebas y verificar el acceso de cuentas de prueba.
4. Revisar el resultado con ambos integrantes antes de elegir la base reconciliada. Hasta entonces usar la base independiente. El original y las migraciones históricas del stash se conservan.

## Datos ficticios reproducibles

Desde `/admin/`, crear cuentas normales con claves locales y vincular las personas mediante el campo `usuario`. Los menores pueden quedar sin cuenta.

| Identificador | Nombre | Apellido | Fecha de nacimiento | Usuario |
| --- | --- | --- | --- | --- |
| PER001 | Carlos Alberto | Gonzalez | 1985-04-15 | carlos |
| PER002 | Maria | Muñoz | 1988-08-20 | maria |
| PER003 | Martin | Gonzalez Muñoz | 2015-06-12 | — |
| PER004 | Sofia | Gonzalez Muñoz | 2019-09-25 | — |

Crear relaciones PADRE de Carlos hacia Martin y Sofia, MADRE de Maria hacia ambos y PAREJA de Carlos hacia Maria. Como superusuario, crear los terrenos Norte y Sur con Maria como administradora, Casa 12 en Norte y Depto 301 en Sur, y un portón en cada terreno. Asignar a Carlos como `propietario_admin` vigente de Casa 12. Registrar los IDs devueltos para la demostración. La suite automatizada crea además dos administradores distintos, dos propietarios administradores y asignaciones futuras y vencidas.

## Endpoints y permisos

| Ruta bajo `/api/` | Métodos | Acceso |
| --- | --- | --- |
| `token/`, `token/refresh/` | POST | Credenciales o refresh válidos |
| `personas/`, `personas/{id}/` | CRUD | Superusuario. Cada usuario puede consultar su propio perfil activo |
| `relaciones-personales/`, `relaciones-personales/{id}/` | CRUD | Superusuario |
| `terrenos/`, `viviendas/`, `puntos-acceso/`, `asignaciones-viviendas/` | GET, POST | Según matriz |
| Las cuatro rutas anteriores seguidas de `{id}/` | GET, PUT, PATCH, DELETE | Según matriz |

| Rol sobre el recurso | Terrenos | Viviendas | Puntos de acceso | Asignaciones |
| --- | --- | --- | --- | --- |
| Superusuario | CRUD | CRUD | CRUD | CRUD, incluidos ambos roles de propietario |
| Administrador del terreno | Leer y editar nombre/dirección propios | CRUD dentro de sus terrenos | CRUD dentro de sus terrenos | Requiere participación en una vivienda |
| Propietario administrador | Leer asociados | Leer y editar `descripcion` de las propias | Leer los del terreno asociado | Leer sus asignaciones vigentes y gestionar arrendatarios y residentes de sus viviendas, incluido su historial |
| Propietario, arrendatario o residente | Leer asociados | Leer las asociadas | Leer los del terreno asociado | Leer sus asignaciones vigentes |
| Cuenta sin Persona o con Persona inactiva | 403 | 403 | 403 | 403 |

Cada rol se evalúa por relación. Una asignación otorga permisos desde `fecha_inicio` hasta `fecha_fin` inclusive, con `activa=true`. Un fin nulo deja el período abierto. El superusuario está exento del requisito de Persona. La consulta de un punto de acceso devuelve sus datos descriptivos. La apertura física queda para otro avance.

Solo el superusuario crea o elimina terrenos y cambia su administrador. Crear o actualizar un terreno exige un administrador activo. Los terrenos históricos con administrador nulo se pueden leer y regularizar. El propietario administrador conserva terreno, tipo e identificador de vivienda. En las modificaciones de asignaciones se controlan participación y vivienda tanto de origen como de destino. Un cambio de persona exige una persona activa y autoridad para gestionar esa asignación.

Los listados intersectan el alcance con los filtros de URL. Terrenos acepta `administrador`, viviendas admite `terreno` y `tipo`, puntos admite `terreno`, `tipo` y `activo`, y asignaciones admite `persona`, `vivienda`, `tipo_participacion` y `activa`. Usar `true` o `false` para booleanos. Un listado puede devolver `200 []`. El detalle ajeno devuelve 403 y un ID inexistente devuelve 404 para un usuario habilitado.

## Operación de negocio y JWT

Enviar `POST /api/token/` con `{"username":"{{username}}","password":"{{password}}"}`. Guardar la respuesta en variables locales privadas. Usar `Authorization: Bearer {{access}}` en las solicitudes protegidas. Renovar con `POST /api/token/refresh/` y `{"refresh":"{{refresh}}"}`. Login y renovación devuelven 200. Un JWT ausente o inválido devuelve 401.

Como propietario administrador, enviar `POST /api/asignaciones-viviendas/`. Sustituir los IDs del ejemplo por los de una persona activa y la vivienda administrada:

```json
{"persona": 2, "vivienda": 1, "tipo_participacion": "arrendatario"}
```

La creación devuelve 201 con el ID, la fecha de inicio del día y `activa=true`. Repetirla devuelve 400. La unicidad activa es por persona, vivienda y tipo, incluso si las fechas de una fila activa ya pasaron. Se permiten históricos inactivos coherentes. Los tipos válidos son `propietario_admin`, `propietario`, `arrendatario` y `residente`. Un PATCH usa los campos existentes al validar relaciones, duplicados y fechas. Fin anterior al inicio devuelve 400. Asignar fuera del alcance o elevar un rol devuelve 403. Eliminar un recurso protegido por dependencias devuelve 409 y una eliminación permitida devuelve 204.

## Pruebas y evidencia

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py test
python manage.py check
git diff --check
```

Los `APITestCase` crean sus datos en la base de pruebas de Django. Las solicitudes rechazadas de Propiedades se comprueban comparando los registros antes y después. Para repetir los casos en Apidog, consultar [la guía manual](docs/apidog/PRUEBAS.md). El [DER editable](docs/DER_SmartConnect_v3.drawio) separa los modelos implementados del alcance futuro.

## Distribución de responsabilidades y pendientes

Personas aporta personas, relaciones, JWT, permisos, documentación y pruebas de seguridad. Propiedades aporta terrenos, viviendas, puntos de acceso, asignaciones y migraciones. Ambos integrantes revisan la integración y los datos de prueba. Quedan pendientes de coordinación `AsignacionTerreno`, la reconciliación del SQLite histórico y cualquier regla de propietario único o participación única. RFID, credenciales de dispositivos, visitas, historial de acceso y apertura física quedan para avances posteriores.
