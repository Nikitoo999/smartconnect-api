# SmartConnect API

API REST académica de Programación Back End (TI3041), INACAP. Ofrece autorizaciones por punto, acceso UID y móvil e historial paginado. `GET /api/info/` identifica el proyecto y sus autores sin JWT. El nombre completo de Carlos se incorpora mediante `SMARTCONNECT_AUTOR_CARLOS` una vez confirmado. [Evidencias de Clase 4](docs/CLASE4_EVIDENCIAS.md) · [DER editable v4](docs/DER_SmartConnect_v4.drawio).

## Instalación reproducible en PowerShell

Se verificó con Python 3.11, Django 5.2, Django REST Framework, SimpleJWT, python-dotenv y SQLite. Las versiones exactas están en `requirements.txt`. Desde la copia de la rama de trabajo, junto a `manage.py`, ejecutar:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

En una instalación nueva, generar el archivo local a partir de la plantilla. Este comando usa creación exclusiva y escribe la clave directamente en disco. Si ya existe un `.env`, conservarlo. Cada entorno necesita su propia clave. Una clave compartida anteriormente debe rotarse, lo que invalida los JWT emitidos con ella.

```powershell
python -c "from pathlib import Path; from secrets import token_urlsafe; plantilla=Path('.env.example').read_text(encoding='utf-8'); f=open('.env','x',encoding='utf-8'); f.write(plantilla.replace('DJANGO_SECRET_KEY=', 'DJANGO_SECRET_KEY='+token_urlsafe(64), 1)); f.close()"
```

`.env` y las bases SQLite están ignorados por Git. La aplicación usa `DJANGO_DEBUG=false` si la variable está ausente. La plantilla local activa la depuración explícitamente. Para comenzar con una SQLite **nueva e independiente**, ejecutar en la misma sesión.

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

## Demostración local en PowerShell

Completar la instalación anterior y activar el entorno virtual. Desde la raíz del repositorio, en una consola disponible, crear una base nueva para la demostración. Para retomar esa misma base en otra consola, asignar a la variable la ruta que imprime el primer comando de consulta.

```powershell
$env:SMARTCONNECT_SQLITE_PATH = Join-Path $env:TEMP ("smartconnect-clase4-" + [guid]::NewGuid() + ".sqlite3")
$env:SMARTCONNECT_SQLITE_PATH
python manage.py migrate
$claveDemo = Read-Host "Clave ficticia exclusiva de esta demostración" -AsSecureString
$claveLector = Read-Host "Clave ficticia para los lectores de esta demostración" -AsSecureString
$env:SMARTCONNECT_DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', $claveDemo).Password
$env:SMARTCONNECT_DEMO_DEVICE_KEY = [System.Net.NetworkCredential]::new('', $claveLector).Password
python manage.py seed_demo
Remove-Item Env:SMARTCONNECT_DEMO_PASSWORD, Env:SMARTCONNECT_DEMO_DEVICE_KEY
python manage.py seed_demo
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py runserver
```

Las cuentas y los lectores guardan hashes de las claves elegidas al cargar su lote. El segundo arranque conserva las claves y los registros existentes. Si la base ya contiene el lote de Clase 4, ejecutar el comando con ambas variables para añadir los escenarios nuevos. Para cambiar la clave de una cuenta después, usar `python manage.py changepassword sc4_residente`. El comando imprime los IDs reales de los tres puntos de prueba y de la persona residente.

| Usuario local | Escenario |
| --- | --- |
| `sc4_residente` | Residente de A con autorización vigente en la entrada 001 y sin autorización en la lateral 003 |
| `sc4_residente_sin` | Residente de A con autorización vencida en 001 e inactiva en 003 |
| `sc4_trabajador` | Trabajador con permiso vigente en 001 y sin asignación de vivienda |
| `sc4_admin_a`, `sc4_admin_b` | Administran las parcelas impares y pares, respectivamente |
| `sc4_propietario` | Propietario administrador de Casa 001 |
| `sc4_dueno` | Propietario de Casa 001 |
| `sc4_arrendatario` | Arrendatario de Casa 001 |
| `sc4_superusuario` | Gestión administrativa e historial global |
| `sc4_operador` | Grupo Operador y consulta de su perfil activo |
| `sc4_sin_permiso` | Persona vinculada sin autorizaciones |
| `sc4_sin_persona` | Cuenta válida sin persona vinculada |

El terreno A tiene la entrada 001 y la lateral 003. Con `sc4_residente`, el acceso móvil permite la entrada 001 y deniega la lateral 003. Para reproducirlo por RFID, enviar `SC4-UID-RES` a `POST /api/accesos/uid/` con el ID del punto y los encabezados `X-Device-ID` (`sc4_lector_entrada` o `sc4_lector_lateral`) y `X-Device-Key`. El UID `SC4-UID-BLOQ` ilustra la credencial bloqueada; `sc4_lector_inactivo` ilustra un lector inhabilitado. `SC4-UID-TRAB` permite demostrar el acceso explícito de un trabajador sin vivienda en la entrada 001. El historial de A incluye intentos legados, UID y móviles distribuidos en más de dos páginas.

### Registrar un intento

Obtener el JWT con `POST /api/token/` y las credenciales locales. Enviar `Authorization: Bearer {{token}}` y `Content-Type: application/json` a `POST /api/accesos/movil/`. El único campo de entrada es el identificador del punto. Ejemplo para una base donde la entrada principal tiene ID 1.

```json
{"acceso": 1}
```

La respuesta incluye el identificador del intento y el resultado. Ejemplo para un residente autorizado.

```json
{"intento_id":26,"persona":{"id":3,"nombre":"Elena Demo 003"},"acceso":{"id":1,"nombre":"Entrada SC4-001"},"resultado":"permitido","motivo":"Persona autorizada"}
```

El JWT identifica la cuenta. La API obtiene su Persona vinculada y considera un punto activo como zona cercana en la simulación. UID y móvil exigen una persona activa y una autorización vigente para ese punto. Ambos extremos del período son inclusivos en UTC. Un fin vacío permite vigencia indefinida. `/api/permisos-acceso/` y Django Admin gestionan la misma tabla `AutorizacionAcceso`. Al conceder por la API, el ingreso también requiere una asignación vigente al terreno o a una de sus viviendas. Django Admin admite autorizaciones explícitas sin ese requisito.

| HTTP | Significado |
| --- | --- |
| 201 | Intento guardado. Leer `resultado` para conocer la decisión simulada |
| 400 | JSON, campos o filtros inválidos |
| 401 | JWT ausente, vencido o inválido |
| 403 | Cuenta sin Persona vinculada para el acceso móvil o sin Persona activa para una consulta ordinaria del historial |
| 404 | Punto inexistente, página inexistente o ruta de detalle de intento inexistente |
| 405 | Método de escritura sobre el historial |

### Consultar el historial

`GET /api/intentos-acceso/` lista los intentos y `GET /api/intentos-acceso/{id}/` consulta su detalle. El administrador de terreno consulta los eventos de sus terrenos. Para quienes no administran terrenos, la API devuelve los intentos propios. El propietario administrador de vivienda conserva el alcance personal. El superusuario consulta el historial global incluso sin Persona.

| Parámetro | Valores |
| --- | --- |
| `persona`, `acceso` | ID entero positivo |
| `resultado` | `permitido` o `denegado` |
| `medio` | `uid`, `movil`, `qr` o `legado` |
| `fecha_desde`, `fecha_hasta` | Día UTC inclusivo en formato AAAA-MM-DD |
| `page` | Página, comenzando en 1 |
| `ordering` | Ascendente con el nombre del campo, descendente con prefijo `-` |

Ejemplo combinado: `GET /api/intentos-acceso/?resultado=denegado&acceso=1&fecha_desde=2026-12-01&page=1`. Los filtros se intersectan con el alcance. Una búsqueda ajena devuelve 200 con `count: 0` y `results: []`. Cada página contiene hasta diez registros. El orden predeterminado del historial es fecha descendente, con ID descendente en empates. `next` y `previous` conservan la consulta. [Contratos de acceso y paginación](docs/contratos-accesos.md)

La colección Apidog de Clase 4 conserva el contrato de esa entrega. Para probar el acceso móvil en esta rama, usar la ruta y el cuerpo documentados arriba.

## Integración de propiedades e invitaciones

La rama `integration/smartconnect-final` añade `GET /api/asignaciones-terrenos/` y el CRUD correspondiente. El administrador de terreno puede gestionar RFID para titulares vinculados a sus terrenos mediante una asignación vigente de vivienda o de terreno. UID y móvil siguen evaluando la autorización explícita del punto.

Ejecutar `python manage.py seed_demo --con-semillas-carlos` en una SQLite independiente para cargar un conjunto adicional de propiedades, asignaciones de terreno y dos intentos QR de demostración. Para reproducir el canje, emitir con JWT por `POST /api/invitaciones/` y `{"nombre_invitado": "Invitado Demo", "acceso": 1}`, usando el ID real del punto. La emisión por nombre funciona sin crear una Persona ni una cuenta. `GET /api/invitaciones/{id}/qr/` devuelve el PNG al solicitante, al administrador del terreno o al superusuario. Enviar `{"codigo_qr": "…", "acceso": 1}` a `POST /api/accesos/invitacion/` sin JWT. Un intento registrado devuelve `201` y la decisión en `resultado`. Consultar el registro por `intento_id` con un JWT autorizado.

La duración predeterminada del terreno es 30 minutos y sus cambios aplican a nuevas emisiones. `PATCH /api/invitaciones/{id}/duracion/` recibe `{"duracion_minutos": 60}` y recalcula el vencimiento desde la emisión, conserva el código y audita el cambio. El rango es de 1 a 1440 minutos. `POST /api/invitaciones/{id}/revocar/` guarda quién revocó y cuándo. Una invitación usada, revocada o vencida queda fuera de ajustes.

Importar la [colección de integración](docs/apidog/SmartConnect.Final.postman_collection.json) y seguir el [orden de ejecución](docs/apidog/FINAL.md). El [informe de integración](docs/integracion-final.md) detalla la transición de datos y el estado de AWS. La URL pública queda pendiente de infraestructura y dominio confirmados. [Guía de despliegue](deploy/README.md)

[DER integrado](docs/DER_SmartConnect_final.drawio) · [Modelo físico PostgreSQL](docs/modelo_fisico.drawio) · [Reglas de negocio](docs/reglas_propiedades.md)

Documentos de cierre. [Informe técnico de revisión](docs/informe/SmartConnect_Informe_Revision.pdf) · [Matriz de cumplimiento](docs/matriz-cumplimiento.md) · [Guion de defensa](docs/defensa.md)

## Variables de entorno y preparación de producción

Los valores del entorno prevalecen sobre `.env`. Mantener las claves de aplicación, base de datos y lectores fuera del repositorio y de los logs. Usar encabezados para JWT y credenciales de lectores, y configurar el proxy y el servidor para que omitan encabezados sensibles, cuerpos de autenticación y consultas que contengan secretos de los logs.

| Variable | Configuración |
| --- | --- |
| `DJANGO_SECRET_KEY` | Obligatoria. Generar un valor privado independiente por entorno. |
| `DJANGO_DEBUG` | `false` en producción. Valor predeterminado `false`. |
| `DJANGO_ALLOWED_HOSTS` | Hosts separados por comas, sin esquema. Por defecto, solo direcciones locales. En producción, declarar los dominios propios. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes completos separados por comas, incluido `https://`, cuando el formulario se sirva desde otro origen de confianza. |
| `SMARTCONNECT_DB_ENGINE` | `sqlite` en desarrollo o `postgresql` en producción. |
| `SMARTCONNECT_SQLITE_PATH` | Ruta de la SQLite independiente. Sin ruta explícita, Django usa `db.sqlite3`. |
| `SMARTCONNECT_DB_NAME`, `SMARTCONNECT_DB_USER`, `SMARTCONNECT_DB_PASSWORD`, `SMARTCONNECT_DB_HOST` | Obligatorios con PostgreSQL. |
| `SMARTCONNECT_DB_PORT`, `SMARTCONNECT_DB_SSLMODE`, `SMARTCONNECT_DB_SSLROOTCERT` | Puerto `5432`, TLS con `verify-full` por defecto y ruta de la CA de PostgreSQL si corresponde. |
| `DJANGO_HTTPS_ENABLED` | `true` en producción. Activa redirección HTTPS, HSTS y cookies de sesión y CSRF seguras. Por defecto se activa con PostgreSQL y depuración desactivada. |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | `true` solo si el proxy de confianza elimina el encabezado enviado por el cliente, establece `X-Forwarded-Proto` desde el transporte real y el backend recibe tráfico exclusivamente de ese proxy. Por defecto `false`. |
| `DJANGO_HSTS_SECONDS` | Vigencia de HSTS, por defecto `31536000` con HTTPS activo. |
| `SMARTCONNECT_JWT_ACCESS_MINUTES`, `SMARTCONNECT_JWT_REFRESH_DAYS` | Duración positiva del JWT de acceso y del de renovación, por defecto 60 minutos y 1 día. |
| `SMARTCONNECT_DEMO_PASSWORD`, `SMARTCONNECT_DEMO_DEVICE_KEY` | Claves de demostración de cuentas y lectores para `seed_demo`, exclusivo de SQLite local. |
| `SMARTCONNECT_AUTOR_CARLOS` | Nombre completo confirmado del integrante que aparece en `/api/info/`. |

Con las variables de producción configuradas y las dependencias instaladas, verificar y preparar la aplicación con estos comandos. Servir los estáticos recogidos en `staticfiles/` mediante el servidor o proxy de producción.

```powershell
python manage.py check --deploy
python manage.py migrate
python manage.py collectstatic --noinput
```

Referencias de configuración. [Lista de despliegue de Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) · [Proxy HTTPS de Django](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header) · [PostgreSQL en Django](https://docs.djangoproject.com/en/5.2/ref/databases/#postgresql-notes) · [Configuración de SimpleJWT](https://django-rest-framework-simplejwt.readthedocs.io/en/stable/settings.html)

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

Nicolás mantiene Personas, JWT, RFID, móvil, historial y despliegue. Carlos aporta propiedades, asignaciones e invitaciones. El sistema opera como simulación académica. Quedan pendientes el despliegue en AWS, la validación por HTTPS, la defensa y, si se desea reutilizar el SQLite histórico, su reconciliación por separado.
