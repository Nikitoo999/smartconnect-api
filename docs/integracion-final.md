# Estado de integración de SmartConnect

Revisión local del 14 de diciembre de 2026. Base común `e94c4f4`. Nicolás respaldó las fases 8 y 9 en `33c0e9c`. Carlos publicó `a32df93` en `feature/propiedades-final`, asociado al [PR #10 abierto](https://github.com/Nikitoo999/smartconnect-api/pull/10). La integración local `integration/smartconnect-final` tiene como commit de merge `cb23107`. `feature/personas-final` continúa local, a la espera de aprobación para publicar. [Texto del PR de Nicolás](pr-personas-final.md)

## Cambios comprobados

- Los conflictos estuvieron en `config/settings.py` y `config/urls.py`. Se registraron ambas aplicaciones y sus rutas, con la configuración de producción y `GET /api/info/` de Nicolás. `requirements.txt` incluye psycopg, qrcode y Pillow. Git integró los requisitos sin conflicto manual.
- `accesos/migrations/0005_intento_invitacion.py` agrega una FK nullable y protegida a `invitaciones.Invitacion`. Depende de `invitaciones.0002` y `accesos.0004`. Los intentos previos conservan su información. Los archivos de Carlos coinciden con su rama remota.
- `accesos/qr.py` delega la decisión en el servicio de Carlos. El bloqueo de la invitación, su consumo y el registro se ejecutan bajo una transacción común. La ruta anterior conserva su cuerpo y respuestas HTTP. La ruta nueva registra decisiones con `201`, incluidas las denegaciones para un punto existente. Ambos endpoints comparten límite de peticiones por IP en Django y la configuración Nginx añade el límite entre procesos.
- Un punto incorrecto registra el intento sin consumir la invitación. Una presentación desconocida queda sin persona ni invitación. Para evitar exposición entre terrenos, el historial omite la referencia a una invitación presentada en un punto incorrecto y el evento carece de datos personales. En la base se conserva la FK para auditoría interna.
- `accesos/permissions.py` incluye asignaciones vigentes de terreno y de vivienda para la gestión RFID. Se mantiene el alcance del administrador de terreno y la decisión explícita de UID y móvil.
- `seed_demo --con-semillas-carlos` invoca el comando de Carlos con `count=1` para permanecer cerca de 100 registros maestros. Se añade una asignación para el trabajador de demostración sin vivienda y dos intentos QR, permitido y reutilizado. Una segunda carga dejó 102 personas, 101 terrenos, 101 viviendas, 101 puntos, 2 asignaciones de terreno, 1 invitación y 36 intentos.

## Validación

| Comprobación | Resultado | Alcance |
| --- | --- | --- |
| `check`, `makemigrations --check --dry-run`, migración desde cero | Correcto | SQLite independiente, entorno virtual nuevo |
| `manage.py test --noinput` | 118 casos, 117 aprobados y 1 omitido | SQLite. La omisión requiere `SELECT FOR UPDATE` |
| `manage.py test accesos.test_qr invitaciones --noinput -v 2` | 10 aprobados | PostgreSQL 17.12 local, con migración desde cero |
| Dos canjes simultáneos | 1 permitido y 1 denegado, ambos persistidos | PostgreSQL 17.12 local |
| Error al persistir intento | La invitación permanece pendiente | Prueba de reversión transaccional |
| `check --deploy` | 2 avisos, HSTS para subdominios y precarga | Configuración de ensayo, política del dominio pendiente |
| Bases originales | SHA-256 antes y después coincidentes | `db.sqlite3` y `db_clase4.sqlite3` |
| AWS, Nginx y Gunicorn en EC2 | Pendientes | Se requiere infraestructura y DNS autorizados |

La [colección de integración](apidog/SmartConnect.Final.postman_collection.json) pasó la validación del esquema Postman v2.1. El cliente de pruebas de Django ejecutó las seis solicitudes de acceso de la colección y consultó los intentos `37` a `42` dentro del historial del administrador de terreno. El [informe de revisión](informe/Informe_SmartConnect.md) indica el resultado y el acceso de cada caso.

## Pendientes de revisión conjunta

| Requisito | Comportamiento observado | Responsable |
| --- | --- | --- |
| Una fuente de autorizaciones | `AutorizacionAcceso` rige UID y móvil. `propiedades.PermisoAcceso` existe en el PR #10 y su CRUD administra una fuente distinta. Reconciliar datos y consumidores con una migración nueva acordada. | Ambos |
| Alta con nombre por `POST /api/invitaciones/` | Carlos implementó `POST /api/invitaciones/crear/` con `invitado` y `punto_acceso` como IDs. El invitado puede carecer de usuario, pero requiere una Persona. Faltan el cuerpo por nombre y los campos `duracion_minutos` y `vence_en`. | Carlos |
| Alcance de administración y visibilidad QR | La política de invitaciones considera al solicitante, superusuario y roles de gestión. `puede_gestionar` también incluye propietario administrador de vivienda sobre el terreno; debe revisarse antes de exposición pública. | Carlos |
| Duración y revocación | Predeterminado 30, duración mínima 1, ajuste global de vigentes al cambiar el terreno y auditoría de ese cambio. Faltan el ajuste individual, un máximo de negocio y la auditoría de quién revoca y cuándo. Debe reforzarse el bloqueo de reactivación en el modelo para estados terminales. | Carlos |
| Ordenamiento de propiedades | Las colecciones de Carlos tienen 10 filas por página por configuración. Las propiedades usan `OrderingFilter` de DRF y los clientes pueden pedir `ordering=nombre,id`. Faltan el desempate automático y la adopción uniforme del contrato compartido. | Carlos |
| DER y modelo físico | El DER v3 de Carlos documenta `PermisoAcceso` e `Invitacion`. El DER v4 de Clase 4 documenta el historial anterior. El modelo físico y ambos diagramas deben reconciliarse con `accesos.0005` y la decisión del modelo de autorizaciones. | Carlos |
| AWS y entrega final | Faltan EC2 y dominio confirmados, evidencia HTTPS, validación de Apidog en AWS y datos de portada. | Ambos |
