# Guion de defensa SmartConnect

Usar Apidog con la URL HTTPS verificada cuando esté disponible. La colección incluye datos de prueba locales y permite preparar el ensayo sin hardware. [Orden de ejecución](apidog/FINAL.md)

## Nicolás · Identidad, accesos y despliegue

1. Mostrar `GET /api/info/`, iniciar sesión, renovar el JWT y consultar el perfil. Explicar el vínculo explícito Usuario–Persona y el control de la Persona activa.
2. Ejecutar UID permitido en la entrada y denegado en la lateral. Mostrar los encabezados de lector con sus valores ocultos. Explicar hash, estado del lector, vínculo con el punto y credencial RFID.
3. Ejecutar móvil permitido y denegado con el JWT del residente. Explicar la cercanía simulada y la vigencia de la autorización por punto. Mostrar al trabajador con asignación de terreno y sin vivienda.
4. Consultar el historial como administrador de terreno y después como residente. Mostrar un filtro por medio, el orden y la segunda página. Explicar por qué cada resultado genera `201` y por qué un detalle fuera de alcance devuelve `404`.
5. Mostrar la URL pública, el certificado y el SHA desplegado cuando se verifiquen. Describir la ruta Nginx, socket Gunicorn, Django y PostgreSQL.

## Carlos · Propiedades, invitaciones y datos

1. Mostrar un terreno, su vivienda, un punto y ambas clases de asignación. Distinguir ámbito de administración de vivienda, ámbito de terreno y autorización de acceso.
2. Crear una invitación, descargar su PNG y canjearla como invitado sin cuenta. Repetir el canje y consultar los dos registros. Mostrar el rechazo por puerta incorrecta con otra invitación y probar luego la puerta correcta.
3. Mostrar el predeterminado del terreno para nuevas emisiones. Ajustar una invitación vigente, comprobar que conserva el código y mostrar la auditoría. Revocar una invitación de ensayo y presentar el resultado concurrente, con un permiso y una denegación persistidos.
4. Presentar el DER y el modelo físico actualizados. Señalar PK y FK entre Persona, Terreno, PuntoAcceso, Invitacion e IntentoAcceso y explicar la FK opcional del historial.

## Preguntas técnicas

**¿Un residente puede enviar el ID de otra persona para entrar?** El cuerpo de móvil admite solo `acceso`. Django toma la Persona de la cuenta que identifica el token. UID identifica al titular buscando la credencial tras autenticar al lector.

**¿Una asignación concede ingreso a todos los puntos?** UID y móvil consultan la misma `AutorizacionAcceso` con persona, punto, estado y vigencia. Cuando la autorización exige asignación, el servicio comprueba además una asignación vigente en el terreno.

**¿Qué impide dos canjes exitosos?** PostgreSQL bloquea la fila de la invitación mientras el primer canje cambia su estado y registra el evento. El segundo canje lee el estado usado después de esperar y registra la denegación. La prueba local verificó ambos registros.

**¿Qué ocurre ante un QR desconocido o un acceso incorrecto?** Ambos quedan como denegaciones si el punto existe. El caso desconocido carece de identidad. El acceso incorrecto conserva el código disponible para el punto original.

**¿Cómo se protege el historial?** El queryset aplica el alcance territorial o personal antes de filtros y paginación. Solo admite lectura. El evento guarda medio, decisión y motivo. El historial excluye códigos QR, claves y JWT.

**¿Qué evidencia distingue el entorno local de AWS?** La regresión y la prueba de concurrencia corresponden a entornos locales. AWS se valida con el SHA desplegado, certificado válido, solicitudes externas a la URL pública y consulta de los IDs efectivamente persistidos allí.
