# Reglas de propiedades, autorizaciones e invitaciones

## Propiedades

- Todo terreno tiene un administrador activo; los terrenos históricos sin administrador pueden consultarse y regularizarse.
- Una vivienda es única por terreno e identificador.
- Un punto de acceso es único por terreno y nombre.
- Las asignaciones de vivienda mantienen fechas inclusivas, estado activo y una única asignación activa por persona, vivienda y tipo.
- Las asignaciones de terreno permiten trabajadores sin vivienda. No pueden solaparse mientras estén activas.
- Las eliminaciones protegidas responden `409`; los cambios fuera del alcance responden `403`.
- Los listados admiten `search`, `ordering` y paginación por página.

## Autorizaciones

- `PermisoAcceso` vincula persona y punto de acceso con estado y vigencia.
- Solo el administrador del terreno o el propietario administrador de una vivienda del terreno puede gestionar permisos.
- Una persona tiene acceso cuando el permiso está activo, su vigencia incluye el instante consultado, el punto está activo y existe una asignación vigente de terreno o vivienda.
- Los permisos vencidos, revocados o suspendidos no autorizan.

## Invitaciones QR

- El solicitante y el invitado son personas distintas y explícitas.
- El código usa `secrets.token_urlsafe(32)`, es único, indexado y no secuencial.
- La duración predeterminada es 30 minutos; cada terreno puede configurarla.
- Cambiarla recalcula únicamente invitaciones pendientes vigentes desde `emitida_en`, conserva el instante de emisión y registra auditoría.
- La descarga QR exige autenticación y permiso sobre el terreno.
- El canje es público y valida código, punto de acceso, estado y vigencia.
- Una puerta incorrecta no consume la invitación.
- El canje usa transacción, bloqueo y actualización condicional para permitir un solo uso.
- Una invitación usada es inmutable y no puede reactivarse.
- Los estados HTTP son `400` para datos o puerta incorrectos, `403` para falta de permiso, `404` para código desconocido, `409` para uso/revocación conflictiva y `410` para vencimiento.
