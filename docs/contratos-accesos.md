# SmartConnect — Contratos de Integración (Nicolás ↔ Carlos)

Este documento es el acuerdo técnico entre ambos integrantes para evitar duplicaciones,
conflictos y dependencias circulares entre las aplicaciones `personas/`, `accesos/`
y `propiedades/` / `invitaciones/`.

Este documento conserva el acuerdo de origen. El [registro de integración](integracion-final.md) y las [reglas vigentes](reglas_propiedades.md) describen las rutas y reglas de la rama integrada.

## 1. Responsabilidades definitivas

| Área | Nicolás | Carlos |
|------|---------|--------|
| Aplicaciones | `personas/`, `accesos/` | `propiedades/`, `invitaciones/` |
| Modelos de acceso | `Persona`, `RelacionPersonal`, `AutorizacionAcceso`, `IntentoAcceso`, `Credencial`, `DispositivoAcceso` | `Terreno`, `Vivienda`, `PuntoAcceso`, `AsignacionVivienda`, `AsignacionTerreno`, `Invitacion` |
| Servicios | `puede_acceder(persona, acceso)`, `registrar_intento(...)` | `canjear_invitacion(codigo_qr, acceso)` pendiente de integración |
| Endpoints | `/api/info/`, `/api/intentos-acceso/`, `/api/intentos-acceso/{id}/`, `/api/accesos/uid/`, `/api/accesos/movil/`, `/api/credenciales/`, `/api/dispositivos/` | QR, invitaciones, asignaciones de terreno |
| Migraciones | `personas/`, `accesos/` | `propiedades/`, `invitaciones/` |
| Semillas | `seed_demo`, incluyendo personas, credenciales, dispositivos e historial | `seed_propiedades`, escenarios de trabajadores e invitaciones |
| AWS | Despliegue general, configuración, evidencias | — |

## 2. Modelos prohibidos (no duplicar)

- **No crear `PermisoAcceso` como modelo adicional.** Reutilizar `AutorizacionAcceso` existente en `accesos/`.
- **No crear `RegistroAcceso` como modelo adicional.** Reutilizar `IntentoAcceso` existente en `accesos/`.
- **No crear modelos duplicados** de `Terreno`, `Vivienda`, `PuntoAcceso`, `AsignacionVivienda`, `AsignacionTerreno` o `Invitacion`.
- **No generar migraciones** de las aplicaciones de Carlos.

## 3. Contrato de autorización: `puede_acceder(persona, acceso)`

**Responsable:** Nicolás (ubicado en `accesos/services.py`).

**Uso:** Será utilizado por ambos integrantes (acceso UID, acceso móvil, canje QR de Carlos).

**Firma implementada**

```python
def puede_acceder(persona, acceso):
    ...
```

**Valor de retorno (decisión estructurada):**

```python
{
    "permitido": bool,      # True si está autorizado, False si no
    "motivo": str,          # Texto legible del motivo de autorización o rechazo
}
```

**Requisitos de comprobación (en orden):**

1. La persona existe y está activa. Las denegaciones usan el motivo `Persona inexistente` o `Persona inactiva`, según corresponda.
2. `acceso` no es `None` y `acceso.activo == True`. Si no: `{"permitido": False, "motivo": "Punto de acceso deshabilitado"}`.
3. Existe una `AutorizacionAcceso` activa donde:
   - `persona_id == persona.id`
   - `acceso_id == acceso.id`
   - `activa == True`
   - `fecha_inicio <= hoy`
   - `fecha_fin is None or fecha_fin >= hoy`
   Si existe: `{"permitido": True, "motivo": "Persona autorizada"}`.
   Si no: `{"permitido": False, "motivo": "No existe una autorización vigente"}`.

**Reglas de negocio:**

- Una asignación a vivienda **no** concede automáticamente acceso a todos los puntos del terreno. Solo `AutorizacionAcceso` explícita por persona y punto de acceso otorga acceso.
- Los trabajadores pueden tener autorizaciones explícitas sin necesidad de vivienda asignada.
- La decisión se basa exclusivamente en `AutorizacionAcceso`, no en roles globales ni asignaciones de vivienda.

## 4. Contrato de registro: `registrar_intento(...)`

**Responsable:** Nicolás (ubicado en `accesos/services.py`).

**Firma implementada**

```python
def registrar_intento(
    persona=None,
    acceso=None,
    *,
    medio=None,
    resultado=None,
    motivo=None,
    invitado="",
    solicitante=None,
):
    ...
```

**Parámetros:**

| Parámetro | Tipo | Requerido | Descripción |
|-----------|------|-----------|-------------|
| `acceso` | `PuntoAcceso` | Sí | Punto de acceso donde ocurre el intento |
| `medio` | `str` | Sí | `"uid"`, `"movil"` o `"qr"` |
| `resultado` | `str` | Sí | `"permitido"` o `"denegado"` |
| `motivo` | `str` | Sí | Texto del motivo (generado por el servidor) |
| `persona` | `Persona` | No | Persona identificada (opcional, puede ser `None`) |
| `invitado` | `str` | No | Nombre del invitado de hasta 200 caracteres |
| `solicitante` | `User` | No | Usuario que solicita el acceso (cuando corresponde) |

**Reglas:**

- La fecha es generada por el servidor (`timezone.now()`).
- El terreno se obtiene automáticamente desde `acceso.terreno`.
- No se aceptan JWT, secretos de dispositivos ni códigos QR completos en el historial.
- La decisión de autorización (llamada a `puede_acceder`) se separa de la persistencia del intento.
- Cada llamada persiste una fila. El flujo UID llama una sola vez por solicitud válida. Dos solicitudes independientes generan dos intentos, aunque tengan los mismos datos.
- `persona` puede ser `None` para UID desconocido o QR desconocido.

**Compatibilidad:**

- La firma original `registrar_intento(persona, acceso)` conserva el uso interno de `seed_demo`. Calcula la decisión y registra el medio `legado`.
- Los flujos nuevos deben proporcionar medio, resultado y motivo de forma explícita. La FK a `Invitacion` y el argumento `invitacion` se incorporarán durante la integración.

## 5. Contrato QR: `canjear_invitacion(codigo_qr, acceso)`

**Responsable:** Carlos (ubicado en `invitaciones/` o `propiedades/` según su organización).

**Firma propuesta:**

```python
def canjear_invitacion(codigo_qr, acceso) -> dict:
    ...
```

**Flujo:**

1. Comprobar que el código QR existe y no ha sido consumido.
2. Comprobar que la invitación no está vencida.
3. Comprobar que la invitación no está revocada.
4. Comprobar que el acceso corresponde a la invitación (acceso correcto).
5. Si todo es válido: consumir la invitación (marcar como usada) dentro de una transacción.
6. Llamar a `registrar_intento(...)` dentro del mismo bloque `transaction.atomic()` con `medio="qr"`, `resultado="permitido"` y la persona identificada cuando corresponda. Agregar la referencia a la invitación cuando exista la FK.
7. Si el acceso es incorrecto: no consumir la invitación, registrar intento denegado.
8. Si el código es desconocido: registrar intento denegado sin persona identificada.

**Valor de retorno:**

```python
{
    "permitido": bool,
    "motivo": str,
    "invitacion_consumida": bool,
}
```

**Reglas de seguridad:**

- No guardar códigos QR completos en el historial (`IntentoAcceso`).
- El consumo de invitación y el registro del intento deben realizarse en la misma transacción de base de datos.
- La duración de la invitación es configurable (definida por Carlos).

## 6. Relación entre `IntentoAcceso` e `Invitacion`

**Estrategia para evitar dependencias circulares entre migraciones:**

- `IntentoAcceso` (en `accesos/`) tendrá una FK opcional a `Invitacion` (en `invitaciones/` o `propiedades/`).
- La migración de `accesos/` que agrega la FK a `Invitacion` dependerá de la migración inicial de la app que contenga `Invitacion`.
- `Invitacion` **no** tendrá FK a `IntentoAcceso` (evita dependencia circular).
- Carlos definirá en qué app reside `Invitacion` y Nicolás agregará la FK correspondiente en `accesos/` una vez conocido el modelo.

## 7. Contratos HTTP compartidos

| Código | Significado | Uso |
|--------|-------------|-----|
| 200 | Consulta exitosa | GET autorizado |
| 201 | Intento válido registrado (permitido o denegado) | POST que crea intento |
| 400 | Datos inválidos | JSON mal formado, campos extra o inválidos, filtros inválidos |
| 401 | Autenticación ausente o inválida | JWT ausente, vencido o inválido; autenticación de lector ausente |
| 403 | Operación de gestión no autorizada | Usuario sin permisos, Operador fuera de alcance, persona inactiva |
| 404 | Recurso inexistente | Punto de acceso no existe, persona no existe, página inexistente |
| 405 | Método fuera del contrato | Escrituras por CRUD sobre el historial |
| 409 | Conflicto de integridad | Eliminación de una persona protegida por registros relacionados |
| 415 | Tipo de contenido incompatible | Solicitud UID o móvil con un cuerpo que no es JSON |

### 7.1 Historial

`GET /api/intentos-acceso/` lista intentos. `GET /api/intentos-acceso/{id}/` consulta un intento. Ambas rutas usan JWT y devuelven `id`, `persona`, `acceso`, `terreno`, `fecha`, `medio`, `resultado`, `motivo`, `invitado` y `solicitante`. Las referencias se devuelven como identificadores y las opcionales pueden ser nulas. `invitado` es una cadena vacía cuando no corresponde.

El superusuario consulta todo el historial. El administrador de terreno consulta intentos de sus terrenos según el terreno registrado en el evento. Las demás personas activas, incluidos residentes, trabajadores y propietarios administradores, consultan sus propios intentos. Un detalle fuera de alcance devuelve `404`. Los intentos sin persona quedan visibles para el administrador del terreno y el superusuario.

El POST de Clase 4 se retiró porque un JWT podía crear eventos en el historial sin pasar por un medio de ingreso. Las pruebas de autorización y alcance ahora generan sus datos mediante el servicio interno. POST, PUT, PATCH y DELETE devuelven `405` con un JWT válido.

### 7.2 Gestión de credenciales y lectores

`/api/credenciales/` y `/api/dispositivos/` ofrecen listado y creación. Sus rutas con `{id}/` ofrecen detalle, edición y baja lógica. La gestión usa JWT. Un administrador de terreno gestiona los puntos de sus terrenos y las credenciales de personas con una asignación de vivienda vigente en sus terrenos. El superusuario tiene acceso a todos los recursos. El Django Admin exige además sus permisos de modelo.

Al crear un lector, `clave` es obligatoria. En una edición solo se rota si se proporciona. Se almacena el hash y las respuestas omiten tanto `clave` como `clave_hash`.

### 7.3 Acceso UID

`POST /api/accesos/uid/` autentica al lector con `X-Device-ID` y `X-Device-Key`. El lector debe existir, estar activo y su clave debe coincidir con el hash guardado. El JWT de usuario no sustituye los encabezados del lector.

El cuerpo JSON acepta exclusivamente `uid` (texto de 1 a 100 caracteres luego de normalizarlo) y `acceso` (identificador entero positivo).

```json
{"uid": "UID001", "acceso": 1}
```

| Caso | HTTP | Registro |
|------|------|----------|
| UID activo, persona activa y autorización vigente para ese punto | 201 | Permitido, `Persona autorizada` |
| Credencial bloqueada | 201 | Denegado, `Credencial bloqueada` |
| UID desconocido | 201 | Denegado, `UID desconocido`, persona nula |
| Persona inactiva | 201 | Denegado, `Persona inactiva` |
| Sin autorización para ese punto, o autorización futura, vencida o desactivada | 201 | Denegado, `No existe una autorización vigente` |
| Punto inactivo y lector activo vinculado | 201 | Denegado, `Punto de acceso deshabilitado` |
| JSON inválido, campo ausente, tipo incorrecto o campo adicional | 400 | Sin registro |
| Encabezado ausente, lector desconocido o inactivo, o clave incorrecta | 401 | Sin registro |
| Lector autenticado vinculado a otro punto | 403 | Sin registro |
| Punto inexistente después de autenticar y validar el cuerpo | 404 | Sin registro |

El estado del punto tiene prioridad sobre el estado de la credencial una vez validado el vínculo con el lector. `201` confirma que se creó el intento. La API simula una decisión de autorización física.

```json
{
  "intento_id": 1,
  "resultado": "permitido",
  "motivo": "Persona autorizada",
  "persona": {"id": 1, "nombre": "Persona Demo"},
  "acceso": {"id": 1, "nombre": "Entrada principal"}
}
```

Las respuestas UID denegadas devuelven `persona: null`. El historial conserva la persona si pudo identificarla.

### 7.4 Acceso móvil

`POST /api/accesos/movil/` exige `Authorization: Bearer <JWT>` y un cuerpo JSON con el identificador entero positivo del punto, por ejemplo `{"acceso": 1}`. La persona se obtiene de la cuenta autenticada. El servidor asigna el medio `movil` y usa `puede_acceder` y `registrar_intento` para decidir y registrar.

La regla de cercanía simulada considera un punto registrado y activo como una zona virtual accesible para la evaluación. El servidor usa el estado del punto en la base y luego exige autorización explícita y vigente para esa persona y ese punto, incluso si es una persona sin vivienda asignada. La simulación prescinde de GPS, RFID y lectores.

| Caso | HTTP | Registro |
|------|------|----------|
| Persona activa y autorización vigente para el punto activo | 201 | Permitido, `Persona autorizada` |
| Persona vinculada inactiva | 201 | Denegado, `Persona inactiva` |
| Autorización ausente, vencida, futura o desactivada | 201 | Denegado, `No existe una autorización vigente` |
| Punto deshabilitado | 201 | Denegado, `Punto de acceso deshabilitado` si la persona está activa |
| JSON mal formado, acceso inválido o campos adicionales | 400 | Sin registro |
| JWT ausente o inválido | 401 | Sin registro |
| Cuenta autenticada sin persona vinculada | 403 | Sin registro |
| Punto inexistente | 404 | Sin registro |

Usa el mismo formato de respuesta que UID. Un intento denegado devuelve `persona: null` en la respuesta móvil y conserva la persona vinculada en el historial sujeto a sus permisos de consulta. El intento registra una decisión simulada de ingreso.

### 7.5 Información pública

`GET /api/info/` devuelve HTTP `200` con `autor`, `asignatura`, `proyecto`, `descripcion` y `version`. La respuesta es un objeto JSON directo sin credenciales ni paginación. `SMARTCONNECT_AUTOR_CARLOS` permite configurar el nombre completo del segundo autor, pendiente de confirmación. Las rutas inexistentes devuelven un error JSON `404` con `DJANGO_DEBUG=false`.

## 8. Contrato de paginación

**Responsable:** Nicolás (`config/pagination.py`).

Las colecciones de Personas, Relaciones Personales, Credenciales, Dispositivos e Historial devuelven `count`, `next`, `previous` y `results`. El ordenamiento se aplica sobre el conjunto de registros ya autorizado y filtrado, antes de dividirlo en páginas.

| Parámetro | Valor | Descripción |
|-----------|-------|-------------|
| Tamaño de página | 10 registros | Fijo |
| Parámetro de página | `page` | Comenzando en 1 |
| Orden | `ordering` | Ascendente con el nombre del campo y descendente con prefijo `-` |
| Filtros del historial | `persona`, `acceso`, `medio`, `resultado`, `fecha_desde`, `fecha_hasta` | Fechas inclusivas en formato AAAA-MM-DD |

| Colección | Campos de `ordering` | Por defecto |
|-----------|-----------------------|-------------|
| `/api/personas/` | `id`, `identificador`, `nombre`, `apellido`, `fecha_registro` | `id` |
| `/api/relaciones-personales/` | `id`, `tipo_relacion`, `activa` | `id` |
| `/api/credenciales/` | `id`, `uid`, `estado`, `fecha_creacion`, `fecha_actualizacion` | `-fecha_creacion,-id` |
| `/api/dispositivos/` | `id`, `nombre`, `identificador`, `activo`, `fecha_creacion`, `fecha_actualizacion` | `-fecha_creacion,-id` |
| `/api/intentos-acceso/` | `id`, `fecha`, `medio`, `resultado` | `-fecha,-id` |

Usa comas para ordenar por varios campos. Cuando se omite `id`, la API lo agrega al final con la dirección del último campo. Por ejemplo, `?ordering=fecha&page=2` aplica `fecha,id`, mientras que `?ordering=-fecha,id` usa fecha descendente e ID ascendente en empates. Un campo fuera de la lista o un valor vacío o repetido devuelve `400`. `next` y `previous` conservan los filtros y el orden.

Para adoptar la configuración en una vista de Carlos, importar `PaginaEstandar` desde `config.pagination`, asignar `pagination_class = PaginaEstandar` y declarar, por ejemplo, `ordering_fields = ("id", "nombre")` y `ordering = ("nombre", "id")`. La vista sigue aplicando su alcance en `get_queryset()` antes de paginar. Los campos de orden deben pertenecer al modelo de esa vista.

## 9. Contrato de semillas

Nicolás mantiene `seed_demo`. El comando carga primero el lote de Clase 4 y luego su ampliación con cuentas, relaciones, RFID e historial UID y móvil. Cada lote tiene un marcador propio. En una base con Clase 4 ya cargada se añade solo la ampliación. Si ambos marcadores están presentes, volver a ejecutar el comando conserva los datos y las claves.

Para una primera carga o para ampliar el lote de Clase 4, usar una SQLite independiente y definir `SMARTCONNECT_DEMO_PASSWORD` y `SMARTCONNECT_DEMO_DEVICE_KEY`. El comando almacena hashes. En el terreno A, la entrada 001 y la lateral 003 permiten demostrar autorización diferenciada con una sola persona.

Durante la integración, Carlos puede registrar `seed_propiedades` como comando Django e invocarlo desde `python manage.py seed_demo --con-semillas-carlos`. El orquestador lo ejecutará después de ambos lotes y en la misma transacción. Debe poder ejecutarse repetidamente, reutilizar los identificadores del lote base y conservar datos existentes. Las asignaciones de trabajadores e invitaciones se agregan cuando estén disponibles los modelos de Carlos. El trabajador actual tiene una autorización explícita y carece de asignación de vivienda.

## 10. Estrategia de migraciones

| App | Responsable | Reglas |
|-----|-------------|--------|
| `personas` | Nicolás | Solo migraciones propias. Sin FK a modelos de Carlos. |
| `accesos` | Nicolás | FK a `personas.Persona` y `propiedades.PuntoAcceso`. FK opcional a `Invitacion` (definida por Carlos). |
| `propiedades` | Carlos | Sin modificar. |
| `invitaciones` | Carlos | Sin FK a `accesos.IntentoAcceso` (evita circular). |

- Nicolás no genera migraciones de `propiedades/` ni `invitaciones/`.
- Antes de crear FK entre `accesos` e `invitaciones`, acordar el nombre de la app y el modelo de `Invitacion`.
- `0002_credencial_dispositivoacceso` crea los modelos RFID. `0003_intentoacceso_medio_alter_intentoacceso_persona` admite una persona nula y añadió `medio` con el valor predeterminado `uid`.
- `0004_historial_medios` elimina ese valor predeterminado, añade `invitado` y `solicitante`, y restringe los medios a `uid`, `movil`, `qr` y `legado`. Clasifica como `legado` las filas etiquetadas previamente como `uid` cuyo origen es ambiguo. Conserva `uid` para los motivos exclusivos del flujo RFID `UID desconocido` y `Credencial bloqueada`, y preserva los valores explícitos `movil` y `qr`. Los demás campos históricos se conservan.

## 11. Reglas de seguridad

- No almacenar secretos de dispositivos en texto plano.
- No almacenar JWT, secretos de dispositivos ni códigos QR completos en el historial.
- La credencial del lector debe permitir autenticar el dispositivo y comprobar que corresponde al acceso solicitado.
- Un usuario con JWT normal no puede suplantar a otra persona enviando su UID.
- La identidad en acceso móvil se obtiene exclusivamente desde `request.user` y su `Persona` vinculada.
- La fecha, medio, resultado y motivo deben ser determinados por el servidor.
- Los usuarios comunes no pueden crear, modificar ni eliminar registros de intentos mediante CRUD.
- El historial es de solo lectura.
- No debilitar validaciones de seguridad para facilitar pruebas.

## 12. Estrategia de integración Git

- Rama de Nicolás: `feature/personas-final`.
- Rama de Carlos: su rama de propiedades/invitaciones.
- Integración mediante ramas y Pull Requests, sin commit/push/merge sin autorización.
- No modificar archivos de Carlos (`propiedades/`, `invitaciones/`, `docs/DER_SmartConnect_v3.drawio`, `docs/modelo_fisico.drawio`, `docs/apidog/propiedades/`, `docs/apidog/invitaciones/`).
- `docs/contratos-accesos.md` es un documento compartido que ambos revisan antes de implementar dependencias cruzadas.

## 13. Decisiones pendientes de aprobación de Carlos

1. Aplicación y nombre del modelo `Invitacion` para añadir su FK al historial.
2. Duración predeterminada, resultado del canje y rutas de invitaciones QR.
3. Alcance de gestión de credenciales para trabajadores según el modelo de asignación de Carlos. La autorización explícita de acceso ya funciona para personas sin vivienda.
4. Nombre completo de Carlos para `SMARTCONNECT_AUTOR_CARLOS`.

## 14. Resumen para Carlos

Hola Carlos,

Este documento acuerda los contratos de integración entre nuestras aplicaciones:

**Lo que yo (Nicolás) entrego:**
- `puede_acceder(persona, acceso)` en `accesos/services.py` — retorna `{"permitido": bool, "motivo": str}`.
- `registrar_intento(...)` ampliado en `accesos/services.py` — acepta medio, resultado, motivo, persona opcional, invitado y solicitante. La FK a invitaciones queda para la integración.
- `config/pagination.py` — paginación compartida de 10 registros por página.
- `seed_demo` con cuentas, RFID e historial, y la opción `--con-semillas-carlos` para la integración.

**Lo que necesito de ti:**
- Definir en qué app estará `Invitacion` y su nombre exacto del modelo.
- Implementar `canjear_invitacion(codigo_qr, acceso)` que llame a `registrar_intento` dentro de una transacción.
- `seed_propiedades` para el orquestador de semillas.

**No duplicamos:** No crearemos `PermisoAcceso` ni `RegistroAcceso`. Reutilizamos `AutorizacionAcceso` e `IntentoAcceso`.

Quedo atento a tu confirmación para continuar con la implementación.

— Nicolás
