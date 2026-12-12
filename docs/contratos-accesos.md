# SmartConnect — Contratos de Integración (Nicolás ↔ Carlos)

Este documento es el acuerdo técnico entre ambos integrantes para evitar duplicaciones,
conflictos y dependencias circulares entre las aplicaciones `personas/`, `accesos/`
y `propiedades/` / `invitaciones/`.

## 1. Responsabilidades definitivas

| Área | Nicolás | Carlos |
|------|---------|--------|
| Aplicaciones | `personas/`, `accesos/` | `propiedades/`, `invitaciones/` |
| Modelos de acceso | `Persona`, `RelacionPersonal`, `AutorizacionAcceso`, `IntentoAcceso`, `Credencial`, `DispositivoAcceso` | `Terreno`, `Vivienda`, `PuntoAcceso`, `AsignacionVivienda`, `AsignacionTerreno`, `Invitacion` |
| Servicios | `puede_acceder(persona, acceso)`, `registrar_intento(...)`, `registrar_intento_uid(...)`, `registrar_intento_movil(...)` | `canjear_invitacion(codigo_qr, acceso)` |
| Endpoints | `/api/intentos-acceso/`, `/api/accesos/uid/`, `/api/accesos/movil/`, `/api/registros-acceso/` | QR, invitaciones, asignaciones de terreno |
| Migraciones | `personas/`, `accesos/` | `propiedades/`, `invitaciones/` |
| Semillas | `seed_personas`, comandos de credenciales/dispositivos | `seed_propiedades`, escenarios de trabajadores e invitaciones |
| AWS | Despliegue general, configuración, evidencias | — |

## 2. Modelos prohibidos (no duplicar)

- **No crear `PermisoAcceso` como modelo adicional.** Reutilizar `AutorizacionAcceso` existente en `accesos/`.
- **No crear `RegistroAcceso` como modelo adicional.** Reutilizar `IntentoAcceso` existente en `accesos/`.
- **No crear modelos duplicados** de `Terreno`, `Vivienda`, `PuntoAcceso`, `AsignacionVivienda`, `AsignacionTerreno` o `Invitacion`.
- **No generar migraciones** de las aplicaciones de Carlos.

## 3. Contrato de autorización: `puede_acceder(persona, acceso)`

**Responsable:** Nicolás (ubicado en `accesos/services.py`).

**Uso:** Será utilizado por ambos integrantes (acceso UID, acceso móvil, canje QR de Carlos).

**Firma propuesta:**

```python
def puede_acceder(persona, acceso) -> dict:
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

1. `persona` no es `None` y `persona.activo == True`. Si no: `{"permitido": False, "motivo": "Persona inactiva o inexistente"}`.
2. `acceso` no es `None` y `acceso.activo == True`. Si no: `{"permitido": False, "motivo": "Punto de acceso deshabilitado"}`.
3. Existe una `AutorizacionAcceso` activa donde:
   - `persona_id == persona.id`
   - `acceso_id == acceso.id`
   - `activa == True`
   - `fecha_inicio <= hoy`
   - `fecha_fin is None or fecha_fin >= hoy`
   Si existe: `{"permitido": True, "motivo": "Autorización vigente"}`.
   Si no: `{"permitido": False, "motivo": "No existe una autorización vigente"}`.

**Reglas de negocio:**

- Una asignación a vivienda **no** concede automáticamente acceso a todos los puntos del terreno. Solo `AutorizacionAcceso` explícita por persona y punto de acceso otorga acceso.
- Los trabajadores pueden tener autorizaciones explícitas sin necesidad de vivienda asignada.
- La decisión se basa exclusivamente en `AutorizacionAcceso`, no en roles globales ni asignaciones de vivienda.

## 4. Contrato de registro: `registrar_intento(...)`

**Responsable:** Nicolás (ubicado en `accesos/services.py`).

**Firma propuesta (ampliación compatible del servicio existente):**

```python
def registrar_intento(
    acceso,
    medio,
    resultado,
    motivo,
    persona=None,
    invitacion=None,
    invitado=None,
    solicitante=None,
) -> IntentoAcceso:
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
| `invitacion` | `Invitacion` | No | Referencia a invitación cuando corresponda |
| `invitado` | `str` | No | Nombre del invitado (datos del invitado, no código QR completo) |
| `solicitante` | `User` | No | Usuario que solicita el acceso (cuando corresponde) |

**Reglas:**

- La fecha es generada por el servidor (`timezone.now()`).
- El terreno se obtiene automáticamente desde `acceso.terreno`.
- No se aceptan JWT, secretos de dispositivos ni códigos QR completos en el historial.
- La decisión de autorización (llamada a `puede_acceder`) se separa de la persistencia del intento.
- No se registran eventos duplicados para la misma operación.
- `persona` puede ser `None` para UID desconocido o QR desconocido.

**Compatibilidad:**

- La firma original `registrar_intento(persona, acceso)` sigue funcionando para retrocompatibilidad con las pruebas existentes.
- Los campos nuevos (`medio`, `invitacion`, `invitado`, `solicitante`) se agregan al modelo `IntentoAcceso` mediante migración de `accesos/`.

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
6. Llamar a `registrar_intento(...)` con `medio="qr"`, `resultado="permitido"`, persona identificada, referencia a invitación, dentro de la misma transacción.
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
| 400 | Datos inválidos | JSON malformed, campos inválidos, filtros inválidos |
| 401 | Autenticación ausente o inválida | JWT ausente, vencido o inválido; autenticación de lector ausente |
| 403 | Operación de gestión no autorizada | Usuario sin permisos, Operador fuera de alcance, persona inactiva |
| 404 | Recurso inexistente | Punto de acceso no existe, persona no existe, página inexistente |
| 409 | Conflicto de integridad | Eliminación protegida, duplicado de unicidad |

## 8. Contrato de paginación

**Responsable:** Nicolás (`config/pagination.py`).

**Configuración propuesta:**

| Parámetro | Valor | Descripción |
|-----------|-------|-------------|
| Tamaño de página | 10 registros | Configurable por vista |
| Parámetro de página | `page` | Comenzando en 1 |
| Parámetro de ordenamiento | `ordering` | Campo con prefijo `-` para descendente |
| Orden predeterminado | `fecha_hora` descendente, `id` descendente | Desempate estable |
| Dirección permitida | Ascendente y descendente | `-fecha_hora` o `fecha_hora` |

**Regla de aplicación:**

Los permisos se aplican **antes** del filtrado, ordenamiento y paginación. Un usuario nunca puede ampliar su alcance mediante filtros.

Carlos utilizará esta configuración en sus propias aplicaciones sin modificar los archivos de Nicolás.

## 9. Contrato de semillas

**Responsable:** Nicolás (`seed_personas`, `seed_demo` orquestador) y Carlos (`seed_propiedades`).

**Conservar:** `seed_demo` existente con su comportamiento idempotente.

**Orden de ejecución (`seed_demo` orquestador):**

1. Personas (`seed_personas`)
2. Propiedades (`seed_propiedades` — Carlos)
3. Asignaciones y autorizaciones
4. Credenciales y dispositivos
5. Invitaciones e historial de demostración

**Reglas:**

- La ejecución repetida no debe duplicar registros (`get_or_create`, `update_or_create`, identificadores deterministas).
- No borrar datos existentes.
- Carlos aportará escenarios de trabajadores e invitaciones mediante funciones o comandos propios, sin modificar `seed_demo` de Nicolás simultáneamente.
- Las contraseñas de prueba deben configurarse de forma segura y no publicarse como secretos operativos.

## 10. Estrategia de migraciones

| App | Responsable | Reglas |
|-----|-------------|--------|
| `personas` | Nicolás | Solo migraciones propias. Sin FK a modelos de Carlos. |
| `accesos` | Nicolás | FK a `personas.Persona` y `propiedades.PuntoAcceso`. FK opcional a `Invitacion` (definida por Carlos). |
| `propiedades` | Carlos | Sin modificar. |
| `invitaciones` | Carlos | Sin FK a `accesos.IntentoAcceso` (evita circular). |

- Nicolás no genera migraciones de `propiedades/` ni `invitaciones/`.
- Antes de crear FK entre `accesos` e `invitaciones`, acordar el nombre de la app y el modelo de `Invitacion`.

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

1. ¿La función `puede_acceder` retornará un booleano simple o un diccionario estructurado `{"permitido": bool, "motivo": str}`? (Propuesto: estructurado)
2. ¿En qué aplicación residirá el modelo `Invitacion` (`invitaciones/` o `propiedades/`)?
3. ¿Cuál será la duración configurable predeterminada de las invitaciones QR?
4. ¿El retorno de `canjear_invitacion` será un booleano o un resultado estructurado?
5. ¿Cuáles serán los nombres exactos de los endpoints QR para que Nicolás los documente?

## 14. Resumen para Carlos

Hola Carlos,

Este documento acuerda los contratos de integración entre nuestras aplicaciones:

**Lo que yo (Nicolás) entrego:**
- `puede_acceder(persona, acceso)` en `accesos/services.py` — retorna `{"permitido": bool, "motivo": str}`.
- `registrar_intento(...)` ampliado en `accesos/services.py` — acepta medio, resultado, motivo, persona opcional, invitación, invitado, solicitante.
- `config/pagination.py` — paginación compartida de 10 registros por página.
- `seed_personas` y actualización de `seed_demo` como orquestador.

**Lo que necesito de ti:**
- Confirmar si `puede_acceder` debe retornar booleano o diccionario estructurado.
- Definir en qué app estará `Invitacion` y su nombre exacto del modelo.
- Implementar `canjear_invitacion(codigo_qr, acceso)` que llame a `registrar_intento` dentro de una transacción.
- `seed_propiedades` para el orquestador de semillas.

**No duplicamos:** No crearemos `PermisoAcceso` ni `RegistroAcceso`. Reutilizamos `AutorizacionAcceso` e `IntentoAcceso`.

Quedo atento a tu confirmación para continuar con la implementación.

— Nicolás
