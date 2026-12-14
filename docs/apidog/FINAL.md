# Ejecutar la colección SmartConnect

Importar [SmartConnect.Final.postman_collection.json](SmartConnect.Final.postman_collection.json) mediante la opción de importación Postman en Apidog. Las colecciones de Clase 4 y los OpenAPI de Carlos siguen disponibles para revisión histórica. La colección de integración refleja los contratos que ejecuta la rama local.

## Entorno privado

Asignar `base_url` al servidor local o a la URL pública verificada, sin barra final. Configurar `username` y `password` privados y recuperar `access_token` y `refresh_token` con la carpeta JWT. Si Apidog no ejecuta la asignación automática de variables, copiar los valores desde la respuesta a los valores locales del entorno. Completar `device_key` con la clave privada de la demostración. En SQLite, `device_id` y `device_id_lateral` se corresponden con `sc4_lector_entrada` y `sc4_lector_lateral`. Cargar en `acceso_id` y `acceso_lateral_id` los IDs de las entradas 001 y 003 que imprime `seed_demo`. Usar un nombre ficticio en `nombre_invitado`.

## Orden de la demostración

1. Consultar Información pública y obtener JWT con `sc4_residente`. Probar la renovación.
2. Ejecutar UID permitido y denegado con la misma credencial en los dos puntos respectivos. Ejecutar móvil permitido y denegado con la cuenta del residente. Guardar los cuatro `intento_id`.
3. Iniciar sesión con `sc4_admin_a`. Crear por nombre una invitación para la entrada 001. La colección guarda `codigo_qr` e `invitacion_id` desde la respuesta. Descargar el PNG usando el JWT. Para probar el ajuste individual, ejecutarlo ahora y comprobar que el código coincide. Opcionalmente, probar el acceso 003 antes de canjear.
4. Ejecutar QR permitido y QR reutilizado en secuencia con el mismo código y el acceso 001. Guardar ambos `intento_id`. La respuesta de canje omite los datos personales.
5. Consultar el historial y su detalle para los seis IDs con `sc4_admin_a`. Comparar `resultado`, `acceso`, `terreno`, `medio` y referencia a invitación. Probar otra cuenta para comprobar el alcance.
6. Ejecutar el cambio de duración predeterminada en un terreno de ensayo y emitir una nueva invitación para comprobarlo. Para revocar, emitir una invitación aparte. Para vencimiento, esperar hasta el vencimiento de una invitación de ensayo. La concurrencia debe probarse además con dos clientes independientes.
7. Ejecutar la secuencia de CRUD en una base de evaluación aislada, con el orden de creación Persona, Terreno, Vivienda, Punto de acceso y Asignaciones. Eliminar solo registros descartables. Usar las cuentas según los permisos y volver a poner `acceso_id` e IDs de demostración después de apartar los IDs CRUD.

Para el informe, conservar método, URL, estado, decisión y registro persistido por caso. Sustituir contraseñas, JWT, clave de lector y QR completo por valores ocultos. Mantener los datos de administración de infraestructura fuera de la colección.
