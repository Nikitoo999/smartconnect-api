# Cierre de integración de SmartConnect

El PR #11 de Personas se fusionó en `main` en `c23950d`. La rama `integration/smartconnect-final` incorporó esa base en `8099007`. El [PR #12](https://github.com/Nikitoo999/smartconnect-api/pull/12) está publicado como borrador. El PR #10 contiene el aporte original de Carlos en `a32df93`. El cierre funcional local está en `d71032d`.

## Contratos y datos

- `AutorizacionAcceso` concentra UID, móvil, Django Admin y el CRUD `/api/permisos-acceso/`. Una autorización directa conserva su vigencia aunque el titular carezca de asignación. Una autorización de propiedades exige, además, una asignación vigente en el terreno o en una vivienda de ese terreno.
- Las migraciones nuevas `accesos.0006` a `0008` y `propiedades.0006` trasladan los permisos con su estado y su vigencia al modelo único, conservan los IDs publicados por el CRUD y retiran la tabla anterior. Si un ID choca con una autorización directa, se reasigna la autorización directa y se actualiza su referencia en el registro de Django Admin. Las fechas históricas directas conservan días completos UTC e inclusivos. Una autorización directa anterior con `activa=False` pasa a revocada.
- El modelo conserva los dos requisitos de asignación y la unicidad activa por persona, punto y requisito. Así se preservan ambas vigencias si en una base ya existían dos concesiones para el mismo punto. Una autorización vigente de cualquiera de los dos tipos puede conceder acceso según su regla.
- `POST /api/invitaciones/` recibe nombre y acceso. Evita la creación de una cuenta o Persona invitada. La ruta anterior `/api/invitaciones/crear/` sigue disponible para quien conserva un ID de Persona. `invitaciones.0003` rellena el nombre de invitaciones históricas y mantiene sus códigos, relaciones y fechas.
- Cambiar la duración del terreno aplica a nuevas emisiones. `PATCH /api/invitaciones/{id}/duracion/` modifica una invitación vigente desde su emisión, conserva el código y registra quién cambió, cuándo y los dos valores. El intervalo es de 1 a 1440 minutos. La revocación guarda usuario y fecha; los eventos históricos de revocación carecen de esos datos si nunca se registraron.
- Listado, detalle, PNG, revocación y ajuste quedan en el alcance del solicitante, del administrador del terreno y del superusuario. Un propietario administrador puede emitir su propia invitación si también tiene autorización vigente para el punto. Hace falta el alcance del recurso para ver códigos ajenos. Los detalles fuera de alcance devuelven `404`.
- El canje público y el contrato anterior comparten bloqueo, consumo e historial. Un punto incorrecto registra una denegación sin consumir el código. El historial restringe los datos personales al punto correcto. La API denegada omite identidad y el historial nunca contiene el código.
- Propiedades e invitaciones usan la paginación de 10 filas con filtros de alcance y desempate por ID.

## Migrar una instalación existente

Generar y verificar un respaldo antes de actualizar. Aplicar las migraciones con la API detenida y comprobar los estados de las autorizaciones, los accesos de muestra, la vigencia de invitaciones y la auditoría. La consolidación retira una tabla y transforma identificadores internos, por lo que el retorno al esquema anterior se hace restaurando un respaldo en otra base. En una instalación donde se delegó gestión de los permisos antiguos desde Django Admin, revisar los permisos de modelo de las cuentas de administración al pasar a `AutorizacionAcceso`.

## Verificación y entrega

- SQLite independiente: migraciones desde cero y desde el esquema anterior con datos de ambas fuentes y una invitación histórica. Regresión de 122 casos con 121 aprobados y uno omitido porque requiere bloqueo de filas.
- PostgreSQL 17.12 local: 105 pruebas aprobadas y migración desde cero y desde el esquema anterior con IDs superpuestos, vigencia, estados e historial conservados. Dos canjes simultáneos produjeron un intento permitido y uno denegado, ambos persistidos.
- La doble carga de semillas integradas mantuvo 102 personas, 101 terrenos, 101 viviendas, 101 puntos, 2 asignaciones de terreno, 6 autorizaciones, 1 invitación y 36 intentos.
- La [colección importable](apidog/SmartConnect.Final.postman_collection.json) pasó el esquema Postman v2.1. El cliente de pruebas de Django reprodujo el flujo por nombre, el ajuste individual y los seis escenarios de acceso. Consultó los intentos 37 a 42 en el historial. El [informe técnico](informe/Informe_SmartConnect.md) distingue estos resultados locales de la evidencia AWS pendiente.
- El [DER integrado](DER_SmartConnect_final.drawio) y el [modelo físico](modelo_fisico.drawio) muestran 14 entidades y 26 relaciones. Los DER de versiones anteriores quedan como antecedente.

## Pendientes reales

- Publicar los commits locales del cierre y solicitar revisión del PR #12 cuando exista autorización. La fusión a `main` se realiza por separado con autorización.
- Desplegar sobre una EC2 y dominio autorizados. Validar HTTPS, el procedimiento de respaldo y los casos públicos de Apidog. Completar datos de portada y ensayo de defensa con ambos integrantes. [Guía de despliegue](../deploy/README.md) · [Matriz de 100 puntos](matriz-cumplimiento.md)
