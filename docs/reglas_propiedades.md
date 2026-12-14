# Reglas de propiedades, autorizaciones e invitaciones

## Propiedades

- Todo terreno tiene un administrador activo; los terrenos históricos sin administrador pueden consultarse y regularizarse.
- Una vivienda es única por terreno e identificador.
- Un punto de acceso es único por terreno y nombre.
- Las asignaciones de vivienda mantienen fechas inclusivas, estado activo y una única asignación activa por persona, vivienda y tipo.
- Las asignaciones de terreno permiten trabajadores sin vivienda. No pueden solaparse mientras estén activas.
- Las eliminaciones protegidas responden `409`; los cambios fuera del alcance responden `403`.
- Los listados aplican el alcance antes de `search`, `ordering` y `page`. Hay 10 filas por página y desempate estable por ID.

## Autorizaciones

- `AutorizacionAcceso` vincula persona y punto de acceso con estado, vigencia y requisito de asignación. `/api/permisos-acceso/` conserva su contrato y escribe en esta tabla.
- El administrador de terreno gestiona autorizaciones de su ámbito. Un propietario administrador puede gestionar las autorizaciones con requisito de asignación de otros titulares con asignación vigente en sus viviendas.
- UID y móvil comparten la evaluación. Punto y Persona deben estar activos. Una autorización activa y vigente con requisito de asignación exige una asignación vigente de terreno o de vivienda en ese terreno. Una autorización directa permite evaluar al titular aunque carezca de asignaciones.
- Una autorización vencida, revocada o suspendida carece de vigencia para autorizar.

## Invitaciones QR

- El solicitante es una Persona activa vinculada a su usuario. Para el invitado basta el nombre. La ruta anterior conserva la opción de vincular una Persona existente.
- El código usa `secrets.token_urlsafe(32)`, es único, indexado y no secuencial.
- La duración predeterminada es 30 minutos. Cada terreno puede configurarla entre 1 y 1440 para nuevas invitaciones. El ajuste individual aplica el mismo rango desde `emitida_en`, conserva el código y audita instante, actor, valores anterior y nuevo.
- El solicitante, el administrador del terreno y el superusuario pueden consultar, descargar y gestionar cada invitación visible. Un propietario administrador con autorización vigente en el punto puede emitir sus propias invitaciones.
- El canje es público y valida código, punto de acceso, estado y vigencia.
- Una puerta incorrecta no consume la invitación.
- El canje usa transacción, bloqueo y actualización condicional para permitir un solo uso.
- Las invitaciones usadas, revocadas y vencidas quedan fuera de ajustes. La revocación registra su actor y fecha.
- `POST /api/accesos/invitacion/` registra la decisión con `201` si el punto existe y el cuerpo es válido. La ruta anterior conserva `400`, `404`, `409` y `410` según la denegación. Los detalles privados fuera de alcance devuelven `404`.
