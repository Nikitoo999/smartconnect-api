# SmartConnect API

API REST académica de Programación Back End (TI3041), INACAP. Clase 4 incorpora autorizaciones por punto, registro de intentos e historial sobre los CRUD y asignaciones del segundo avance. [Evidencias de Clase 4](docs/CLASE4_EVIDENCIAS.md) · [DER editable v4](docs/DER_SmartConnect_v4.drawio).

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

## Demostración de Clase 4 en PowerShell

Completar la instalación anterior y activar el entorno virtual. Desde la raíz del repositorio, en una consola disponible, crear una base nueva para la demostración. Para retomar esa misma base en otra consola, asignar a la variable la ruta que imprime el primer comando de consulta.

```powershell
$env:SMARTCONNECT_SQLITE_PATH = Join-Path $env:TEMP ("smartconnect-clase4-" + [guid]::NewGuid() + ".sqlite3")
$env:SMARTCONNECT_SQLITE_PATH
python manage.py migrate
$claveDemo = Read-Host "Clave ficticia exclusiva de esta demostración" -AsSecureString
$env:SMARTCONNECT_DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', $claveDemo).Password
python manage.py seed_demo
Remove-Item Env:SMARTCONNECT_DEMO_PASSWORD
python manage.py seed_demo
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py runserver
```

Las ocho cuentas usan la clave elegida en la primera carga. Django guarda su hash con `set_password()`. Para cambiar una clave después, usar `python manage.py changepassword sc4_residente`. El comando imprime los IDs reales de los tres puntos de prueba y de la persona residente.

| Usuario local | Escenario |
| --- | --- |
| `sc4_residente` | Residente de A con autorización vigente en la entrada 001 y sin autorización en la lateral 003 |
| `sc4_residente_sin` | Residente de A con autorización vencida en 001 e inactiva en 003 |
| `sc4_trabajador` | Trabajador con permiso vigente en 001 y sin asignación de vivienda |
| `sc4_admin_a`, `sc4_admin_b` | Administran las parcelas impares y pares, respectivamente |
| `sc4_propietario` | Propietario administrador de Casa 001 |
| `sc4_sin_permiso` | Persona vinculada sin autorizaciones |
| `sc4_sin_persona` | Cuenta válida sin persona vinculada |

### Registrar un intento

Obtener el JWT con `POST /api/token/` y las credenciales locales. Enviar `Authorization: Bearer {{token}}` y `Content-Type: application/json` a `POST /api/intentos-acceso/`. El único campo de entrada es el identificador del punto. Ejemplo para una base donde la entrada principal tiene ID 1.

```json
{"acceso": 1}
```

La respuesta contiene el registro persistido. Ejemplo de la comprobación local con el residente.

```json
{"id":26,"persona":3,"acceso":1,"terreno":1,"fecha":"2026-12-03T01:20:22.455004Z","resultado":"permitido","motivo":"Autorización vigente"}
```

El JWT identifica la cuenta. La API obtiene su Persona activa, verifica el estado del punto y busca una autorización activa para ese par persona–punto. Ambos extremos del período son inclusivos en UTC. Un fin vacío permite vigencia indefinida. Solo puede haber una autorización marcada activa por par. Para renovarla se puede ajustar su período o desactivar la anterior. Las autorizaciones se gestionan desde Django Admin con los permisos de modelo correspondientes.

| HTTP | Significado |
| --- | --- |
| 201 | Intento guardado. Leer `resultado` para conocer la decisión simulada |
| 400 | JSON, campos o filtros inválidos |
| 401 | JWT ausente, vencido o inválido |
| 403 | Se requiere una Persona activa para registrar el intento o para la consulta ordinaria |
| 404 | Punto inexistente, página inexistente o ruta de detalle de intento inexistente |
| 405 | Método de modificación o eliminación sobre la colección |

### Consultar el historial

`GET /api/intentos-acceso/` devuelve los intentos de todos los terrenos que la persona administra. Para quienes no administran terrenos, devuelve los intentos propios. El propietario administrador de vivienda conserva el alcance personal. Conforme a la convención del proyecto, el superusuario puede leer el historial global incluso sin Persona. Para registrar un intento se le aplican los mismos requisitos de identidad y autorización física que a cualquier cuenta.

| Parámetro | Valores |
| --- | --- |
| `persona`, `acceso` | ID entero positivo |
| `resultado` | `permitido` o `denegado` |
| `fecha_desde`, `fecha_hasta` | Día UTC inclusivo en formato AAAA-MM-DD |
| `page` | Página, comenzando en 1 |

Ejemplo combinado: `GET /api/intentos-acceso/?resultado=denegado&acceso=1&fecha_desde=2026-12-01&page=1`. Los filtros se intersectan con el alcance. Una búsqueda ajena devuelve 200 con `count: 0` y `results: []`. Cada página contiene hasta diez registros, del más reciente al más antiguo y con ID descendente en empates. `count` es el total filtrado. Seguir `next` y `previous` conserva la consulta. Esta paginación es exclusiva del historial.

Para la presentación, importar la colección de Clase 4 en Apidog como Postman Collection v2.1 y completar el entorno privado según la [secuencia de pruebas manuales](docs/apidog/PRUEBAS.md).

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

Personas aporta personas, relaciones, JWT, permisos, documentación y pruebas de seguridad. Propiedades aporta terrenos, viviendas, puntos de acceso, asignaciones y migraciones. Accesos registra la decisión simulada y conserva su historial. Ambos integrantes revisan la integración y los datos de prueba. Quedan pendientes de coordinación `AsignacionTerreno`, la reconciliación del SQLite histórico y cualquier regla de propietario único o participación única. RFID, credenciales de dispositivos, visitas y apertura física quedan para avances posteriores.
