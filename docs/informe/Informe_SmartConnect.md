# SmartConnect API

## 1. Portada

Evaluación Sumativa IV · Programación Back End (TI3041) · INACAP

Integrantes: Nicolás Saavedra y Carlos (nombre completo pendiente de confirmación).

Sección y docente pendientes de confirmación. Fecha de revisión técnica: 14 de diciembre de 2026.

Estado de entrega: cierre funcional verificado en SQLite y PostgreSQL local. La validación pública depende del despliegue AWS.

## 2. Contexto y objetivo

SmartConnect simula el control residencial de ingresos por punto de acceso. Registra decisiones permitidas y denegadas, conserva la trazabilidad y restringe la consulta según la persona o el ámbito territorial. La API admite lectores RFID simulados, solicitudes móviles autenticadas e invitaciones QR de uso único. El proyecto se evalúa con solicitudes HTTP y datos ficticios.

## 3. Arquitectura y flujo de solicitud

Django configura rutas y middleware. Django REST Framework valida el cuerpo y aplica autenticación y permisos. Los servicios evalúan autorizaciones y escriben intentos mediante el ORM. `personas/` implementa identidad. `propiedades/` administra terrenos, viviendas, puntos y asignaciones. `invitaciones/` emite, sirve y canjea QR. `accesos/` registra las decisiones y expone el historial. SQLite se utiliza en desarrollo y PostgreSQL se comprobó en un entorno local separado.

Flujo de producción previsto: cliente HTTPS → Nginx → socket Unix de Gunicorn → Django/DRF → PostgreSQL. En un canje, la aplicación bloquea la invitación y registra la decisión antes de confirmar la transacción. Los estáticos se recogen con `collectstatic` y Nginx los sirve directamente.

## 4. Modelo ER y modelo físico

| Entidad | Relaciones y restricciones relevantes |
| --- | --- |
| Persona y RelacionPersonal | Usuario 0..1 ↔ 0..1 Persona. Identificador de Persona único. Cada relación contiene dos FK a Persona. |
| Terreno, Vivienda y PuntoAcceso | Cada vivienda y punto tiene un terreno. Terreno tiene un administrador opcional. La vivienda es única por terreno e identificador. El nombre del punto es único por terreno. |
| AsignacionVivienda y AsignacionTerreno | Cada registro une una Persona con el recurso y tiene estado y fechas. Terreno admite a lo sumo una asignación activa por persona y terreno. |
| AutorizacionAcceso | Una autorización activa por Persona, PuntoAcceso y requisito de asignación. `vigente_hasta` es opcional y debe ser igual o posterior a `vigente_desde`. |
| Credencial y DispositivoAcceso | Credencial vincula Persona con un UID único. Dispositivo tiene identificador único, FK a PuntoAcceso y hash de su clave. |
| Invitacion y HistorialDuracionTerreno | Invitacion referencia solicitante y punto, conserva el nombre del invitado y admite una Persona invitada opcional. El código es único. La auditoría relaciona Terreno y Usuario, y opcionalmente una Invitacion. |
| IntentoAcceso | Cada fila referencia punto y terreno. Persona, solicitante e invitación son opcionales. Una invitación puede asociarse con varios intentos. |

Las PK del dominio son enteras. La estructura física se crea con migraciones de Django. `accesos.0005` añade `invitacion_id` al historial. `accesos.0006` a `0008` y `propiedades.0006` consolidan las autorizaciones. `invitaciones.0003` añade el nombre del invitado y los datos de auditoría. Los diagramas `docs/DER_SmartConnect_final.drawio` y `docs/modelo_fisico.drawio` reflejan 14 entidades y 26 relaciones del esquema integrado.

## 5. Documentación de endpoints

Las rutas de la siguiente tabla tienen el prefijo `/api/`. Los ejemplos son ilustrativos y sus IDs dependen de la base. En los CRUD, `GET` de colección lista, `POST` crea y las rutas `{id}/` sirven detalle, `PUT`, `PATCH` o `DELETE` según permisos. Se espera `200` al consultar o editar, `201` al crear y `204` al borrar o desactivar. Los ejemplos completos de solicitudes se incluyen en la colección importable.

| Método y ruta | Objetivo y control | Entrada y respuesta de ejemplo |
| --- | --- | --- |
| GET `info/` | Identificar el proyecto. Público. | Sin entrada. `200 {"proyecto":"SmartConnect", ...}` |
| POST `token/` y `token/refresh/` | Crear o renovar JWT. Público con credencial o refresh válido. | `{"username":"sc4_residente","password":"…"}` o `{"refresh":"…"}`. `200` devuelve `access` y, al iniciar, `refresh`. |
| CRUD `personas/` y `personas/{id}/` | Administrar personas. Escritura de superusuario. Consulta personal para titular activo. | `{"identificador":"DEMO-1","nombre":"Ana","apellido":"Ejemplo","fecha_nacimiento":"1990-01-01"}`. `201` devuelve `id` y campos de Persona. |
| CRUD `relaciones-personales/` y detalle | Administrar vínculos. JWT de superusuario. | `{"persona_origen":3,"persona_destino":9,"tipo_relacion":"HERMANO"}`. `201` devuelve los IDs y el tipo. |
| CRUD `terrenos/` y detalle | Gestionar terreno y duración. JWT con ámbito; alta de superusuario. | `{"nombre":"Parcela Demo","direccion":"Camino Demo","administrador":1}`. `201` incluye `id` y `duracion_invitacion_minutos`. |
| CRUD `viviendas/` y detalle | Administrar viviendas según rol y terreno. | `{"terreno":1,"tipo":"casa","identificador":"Casa Demo"}`. `201` devuelve vivienda y terreno. |
| CRUD `puntos-acceso/` y detalle | Administrar puntos según rol y terreno. | `{"terreno":1,"tipo":"puerta","nombre":"Entrada Demo"}`. `201` devuelve ID, terreno y estado. |
| CRUD `asignaciones-viviendas/` y `asignaciones-terrenos/`, y detalles | Administrar participación residencial y laboral. JWT con ámbito. | `{"persona":3,"vivienda":1,"tipo_participacion":"residente"}` o `{"persona":5,"terreno":1}`. `201` incluye asignación, fechas y estado. |
| CRUD `permisos-acceso/` y detalle | Gestionar la misma `AutorizacionAcceso` que usan UID y móvil. JWT con ámbito. | `{"persona":5,"punto_acceso":1,"estado":"activo"}`. `201` devuelve la autorización y `requiere_asignacion`. |
| CRUD `credenciales/` y detalle | Gestionar RFID. Superusuario o administrador con titular en ámbito. | `{"persona":3,"uid":"UID-EJEMPLO","estado":"activa"}`. `201` expone ID, UID y estado. DELETE bloquea la credencial. |
| CRUD `dispositivos/` y detalle | Gestionar lectores. Superusuario o administrador del punto. | `{"acceso":1,"nombre":"Lector Demo","identificador":"lector-demo","clave":"…"}`. `201` devuelve el dispositivo. DELETE desactiva. |
| POST `accesos/uid/` | Simular ingreso RFID. Encabezados `X-Device-ID` y `X-Device-Key`. | `{"uid":"SC4-UID-RES","acceso":1}`. `201` devuelve intento, acceso, resultado y motivo. |
| POST `accesos/movil/` | Simular ingreso por la persona del JWT. | `{"acceso":1}`. `201` devuelve intento, acceso, resultado y motivo. |
| GET `invitaciones/`, `invitaciones/{id}/` y `invitaciones/{id}/qr/` | Consultar invitaciones y descargar PNG. JWT con alcance. | Parámetro de detalle `id`. `200` devuelve datos de invitación o imagen `image/png`. |
| POST `invitaciones/` | Emitir un QR por nombre. JWT con Persona activa y autorización de emisión. | `{"nombre_invitado":"Invitado Demo","acceso":1}`. `201` incluye `id`, `acceso`, `nombre_invitado`, `duracion_minutos`, `vence_en`, `link_qr` y `codigo_qr`. |
| POST `invitaciones/crear/` | Emitir usando una Persona conocida. Conserva el contrato anterior. | `{"invitado":12,"punto_acceso":1}`. `201` devuelve los datos de invitación. |
| PATCH `invitaciones/{id}/duracion/` | Ajustar una invitación vigente dentro del alcance. | `{"duracion_minutos":60}`. `200` devuelve el nuevo vencimiento y el mismo código. `410` si venció. |
| POST `invitaciones/{id}/revocar/` | Revocar una invitación disponible. JWT autorizado. | Sin cuerpo. `200` devuelve `estado: revocada`. `410` si venció y `400` si ya usada o revocada. |
| PATCH `terrenos/{id}/` | Cambiar la duración de invitaciones del terreno. JWT autorizado. | `{"duracion_invitacion_minutos":45}`. `200` devuelve el valor actualizado. |
| POST `accesos/invitacion/` | Canje público con límite de frecuencia. | `{"codigo_qr":"…","acceso":1}`. `201 {"intento_id":41,"resultado":"permitido","motivo":"Acceso autorizado.","persona":null,...}`. |
| POST `invitaciones/canjear/` | Contrato de canje anterior. Público con límite de frecuencia compartido. | `{"codigo":"…","punto_acceso":1}`. `200` al permitir, `400` por punto incorrecto, `404` por desconocido, `409` por usado o inválido y `410` por vencido. |
| GET `intentos-acceso/` y `intentos-acceso/{id}/` | Consultar eventos dentro del alcance JWT. | `?medio=qr&resultado=denegado&ordering=-fecha&page=1`. `200` devuelve página o registro. `405` para escritura. |

## 6. Autenticación, roles y permisos

JWT identifica la cuenta. El login y el refresh usan SimpleJWT. Móvil obtiene la Persona vinculada a la cuenta. El UID obtiene la Persona de la credencial y exige un lector activo cuyo hash valide y que corresponda al punto solicitado. El código de invitación contiene entropía aleatoria y el canje no requiere usuario.

El superusuario consulta todo el historial. El administrador de terreno consulta registros de su ámbito. Residentes, trabajadores y propietarios administradores ordinarios consultan sus propios registros. El administrador de terreno gestiona RFID de titulares con una asignación vigente de vivienda o terreno en su ámbito. Para ver o ajustar una invitación, la cuenta debe ser del solicitante, del administrador del terreno o del superusuario. Un propietario administrador puede emitir su propia invitación si tiene autorización vigente para ese punto.

## 7. Reglas de negocio e invitaciones

La autorización de UID y móvil depende de Persona y punto activos y una `AutorizacionAcceso` explícita, activa y vigente. Si la autorización exige asignación, el servicio comprueba también una asignación vigente de vivienda o terreno. Móvil simula cercanía con un punto activo. Un invitado nuevo puede registrarse solo por nombre. El predeterminado del terreno parte en 30 minutos y sus cambios afectan nuevas emisiones. Ajustar una invitación vigente recalcula su vencimiento desde la emisión, conserva el código y registra actor, fecha y valores anterior y nuevo. El rango se valida entre 1 y 1440 minutos.

Canjear con un punto incorrecto conserva la invitación disponible. Un código desconocido registra un evento sin Persona. El canje válido y el historial se confirman juntos. Una prueba PostgreSQL simultánea comprobó un intento permitido y uno denegado. Las respuestas del canje público omiten identidad y el historial no guarda el código QR completo. Nginx ofrece un límite compartido por IP para el entorno de despliegue previsto.

## 8. Paginación, ordenamiento y filtros

Las colecciones paginadas devuelven `count`, `next`, `previous` y `results`. El tamaño es 10. En `PaginaEstandar`, los campos válidos se declaran por vista. Un prefijo `-` ordena en sentido descendente. Los empates se resuelven por ID en propiedades, invitaciones y las colecciones de accesos. El historial admite `persona`, `acceso`, `medio`, `resultado`, `fecha_desde` y `fecha_hasta`. Se aplica alcance, filtros, orden y página.

## 9. Validaciones y errores HTTP

`400` representa campos o filtros inválidos, `401` autentica credenciales ausentes o incorrectas y `403` indica una operación prohibida por el rol. `404` representa recursos o rutas inexistentes y detalles de historial fuera de alcance. `405` rechaza métodos no admitidos, `409` representa conflictos, `410` aparece en operaciones sobre invitaciones vencidas y `429` aplica el límite de solicitudes. Una respuesta `201` en las rutas de acceso canónicas significa intento persistido. Leer `resultado` para determinar la decisión.

Los nombres de Persona se validan con un mínimo de tres caracteres. El identificador es único y la fecha de nacimiento no puede ser futura. Las fechas de vigencia se validan en sus modelos. El `404` de una ruta inexistente se comprobó como JSON con `DEBUG=false`.

## 10. Pruebas locales y evidencia AWS pendiente

El 14 de diciembre se usó Django APIClient con SQLite independiente recién migrada y solicitudes de la colección. Se consultaron los seis registros por el historial autenticado. Estos IDs pertenecen solo a esa ejecución. La URL HTTPS de AWS, los resultados públicos y sus registros persistidos quedan pendientes.

| Objetivo | Método y ruta | Datos locales | HTTP y resultado local | Intento local |
| --- | --- | --- | --- | --- |
| UID permitido | POST `/api/accesos/uid/` | `SC4-UID-RES`, acceso 1, lector de entrada | 201 permitido | 37 |
| UID denegado | POST `/api/accesos/uid/` | `SC4-UID-RES`, acceso 3, lector lateral | 201 denegado | 38 |
| Móvil permitido | POST `/api/accesos/movil/` | JWT del residente, acceso 1 | 201 permitido | 39 |
| Móvil denegado | POST `/api/accesos/movil/` | JWT del residente, acceso 3 | 201 denegado | 40 |
| QR permitido | POST `/api/accesos/invitacion/` | Código emitido en la prueba, acceso 1 | 201 permitido | 41 |
| QR reutilizado | POST `/api/accesos/invitacion/` | Mismo código, acceso 1 | 201 denegado | 42 |

Regresión SQLite: 122 casos, 121 aprobados y 1 omitido por requerir bloqueo de fila. PostgreSQL 17.12 local: 105 pruebas aprobadas, incluidas autorización UID y móvil, concurrencia QR, reversión, duración y revocación. Se verificó en ambos motores la actualización de datos con identificadores antiguos superpuestos. La doble carga dejó las mismas filas, con 102 personas, 101 terrenos, 101 viviendas, 101 puntos, 6 autorizaciones y 36 intentos antes de la demostración.

## 11. Despliegue AWS

`deploy/` incluye Gunicorn, servicio systemd, Nginx, plantilla de entorno, pasos de conexión PostgreSQL, migraciones, estáticos, emisión y renovación TLS, respaldo y actualización. `check --deploy` conservó avisos sobre HSTS de subdominios y precarga. Pendientes: EC2 y DNS autorizados, validación de Nginx y Gunicorn en Ubuntu, certificado, URL pública y prueba externa mediante Apidog.

## 12. Repositorio, hashes y aportes

Repositorio: github.com/Nikitoo999/smartconnect-api. Base común `e94c4f4`. Nicolás implementó Personas, JWT, RFID, móvil, historial, semillas y configuración. El PR #11 incorporó su rama en `main` mediante `c23950d`. Carlos implementó propiedades, asignaciones territoriales, invitaciones y documentación de modelos en `a32df93`. La integración `cb23107` conectó QR con el historial. El PR #12 permanece en borrador sobre `8099007`. El cierre local `d71032d` contiene la autorización unificada y las reglas QR finales.

## 13. Limitaciones y correcciones pendientes

La simulación opera sin dispositivos físicos ni geolocalización. La migración conserva los IDs publicados por el CRUD de permisos. Si una autorización directa comparte uno de esos IDs, se reasigna internamente con sus referencias de Django Admin. Una vuelta al esquema anterior exige restaurar el respaldo. El PDF queda como revisión hasta recibir los datos de portada y comprobar URL, certificado, demostración y evidencia pública de AWS.
