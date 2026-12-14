# Matriz de cumplimiento

Rúbrica de 100 puntos. Los puntos corresponden al peso de cada criterio. La calificación corresponde a la evaluación académica.

| Requisito | Puntos | Estado real | Archivo | Endpoint | Prueba | Evidencia | Pendientes | Responsable |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- |
| Primera entrega · CRUD de cuatro maestros | 10 | Verificado localmente | `personas/views.py`, `propiedades/views.py` | `/api/personas/`, `/api/terrenos/`, `/api/viviendas/`, `/api/puntos-acceso/` | Suite `personas`, `propiedades` | Regresión SQLite | Ejecución pública | Ambos |
| Primera entrega · Asignación | 10 | Verificado localmente | `propiedades/models.py`, `propiedades/serializers.py` | `/api/asignaciones-viviendas/`, `/api/asignaciones-terrenos/` | Suite `propiedades` | Regresión SQLite | Ejecución pública | Carlos |
| Primera entrega · Token y permisos | 10 | Verificado localmente | `config/urls.py`, `personas/permissions.py`, `propiedades/permissions.py` | `/api/token/`, `/api/token/refresh/` | JWT y accesos dentro y fuera de ámbito | Regresión SQLite | Evidencia pública y alcance QR | Ambos |
| Segunda entrega · Semillas | 5 | Idempotencia local verificada | `seed_demo.py`, `seed_propiedades.py` | Comandos Django | Dos cargas en SQLite independiente | 102 personas, 101 de cada maestro restante y 36 intentos | Datos ficticios autorizados para AWS | Ambos |
| Segunda entrega · Registro de intentos | 5 | Verificado localmente | `accesos/services.py`, `accesos/qr.py` | `/api/accesos/{uid,movil,invitacion}/` | QR concurrente y reversión; UID y móvil | SQLite y PostgreSQL local | Prueba pública | Nicolás |
| Segunda entrega · Historial y permisos | 10 | Verificado localmente | `accesos/views.py`, `accesos/serializers.py` | `/api/intentos-acceso/` | Filtros, alcance y escritura prohibida | Regresión SQLite | Evidencia pública | Nicolás |
| Cierre · DER y modelo físico | 5 | Parcial | `docs/DER_SmartConnect_v3.drawio`, `docs/modelo_fisico.drawio` | — | Contraste con migraciones | PR #10 y `accesos.0005` | Actualizar FK y unificar fuente de autorizaciones | Carlos |
| Cierre · Git y reproducibilidad | 5 | Parcial | `README.md`, `requirements.txt`, `deploy/` | — | Instalación en venv nuevo, migraciones de cero | `33c0e9c`, `a32df93`, `cb23107` | Push/PR de Nicolás y revisión final | Ambos |
| Cierre · Informe y pruebas | 10 | Parcial | `docs/informe/`, `docs/apidog/` | Seis caminos de acceso | Validación local y PostgreSQL | Informe de revisión | Evidencia AWS y portada confirmada | Nicolás |
| Cierre · Demostración y defensa | 10 | Guion preparado | `docs/defensa.md` | API mediante Apidog | Guion local | Colección y casos registrados | Ensayo con ambos integrantes sobre AWS | Ambos |
| Cierre · AWS | 10 | Bloqueado | `deploy/` | `/api/info/` público HTTPS | Pendiente | Guía y plantillas | EC2 y DNS autorizados, TLS, datos de ensayo y evidencias | Nicolás |
| Cierre · Invitaciones QR | 10 | Parcial | `invitaciones/`, `accesos/qr.py` | `/api/invitaciones/crear/`, `/api/accesos/invitacion/` | Canje, expiración, revocación, auditoría, concurrencia | 10 pruebas PostgreSQL local | Alta por nombre, ajuste individual y visibilidad; evidencia pública | Ambos |

Los resultados y bloqueos detallados están en el [registro de integración](integracion-final.md).
