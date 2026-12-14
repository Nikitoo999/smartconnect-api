# Matriz de cumplimiento

Los puntos indican el peso de cada criterio en la rúbrica. La calificación corresponde a la evaluación académica.

| Requisito | Puntos | Estado real | Archivo | Endpoint | Prueba | Evidencia | Pendientes | Responsable |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- |
| Primera entrega · CRUD de cuatro maestros | 10 | Verificado localmente | `personas/views.py`, `propiedades/views.py` | `/api/personas/`, `/api/terrenos/`, `/api/viviendas/`, `/api/puntos-acceso/` | Suites de Personas y Propiedades | SQLite y PostgreSQL local | Ejecución pública | Ambos |
| Primera entrega · Asignación | 10 | Verificado localmente | `propiedades/models.py`, `accesos/permissions.py` | `/api/asignaciones-viviendas/`, `/api/asignaciones-terrenos/` | Alcance y trabajador sin vivienda | SQLite y PostgreSQL local | Ejecución pública | Carlos |
| Primera entrega · Token y permisos | 10 | Verificado localmente | `config/urls.py`, `propiedades/permissions.py`, `invitaciones/permissions.py` | `/api/token/`, `/api/token/refresh/`, `/api/permisos-acceso/` | JWT, roles, CRUD unificado y alcance QR | SQLite y PostgreSQL local | Evidencia pública | Ambos |
| Segunda entrega · Semillas | 5 | Idempotencia verificada localmente | `seed_demo.py`, `seed_propiedades.py` | Comandos Django | Dos cargas en SQLite independiente | 102 personas, 101 de cada maestro restante y 36 intentos | Datos ficticios autorizados en AWS | Ambos |
| Segunda entrega · Registro de intentos | 5 | Verificado localmente | `accesos/services.py`, `accesos/qr.py` | `/api/accesos/{uid,movil,invitacion}/` | Seis escenarios, transacción y concurrencia QR | SQLite y PostgreSQL local | Ejecución pública | Nicolás |
| Segunda entrega · Historial y permisos | 10 | Verificado localmente | `accesos/views.py`, `accesos/serializers.py` | `/api/intentos-acceso/` | Filtros, orden, visibilidad e historial de solo lectura | Regresión SQLite y casos QR en PostgreSQL | Evidencia pública | Nicolás |
| Cierre · DER y modelo físico | 5 | Actualizados | `docs/DER_SmartConnect_final.drawio`, `docs/modelo_fisico.drawio` | — | Contraste con modelos y migraciones | 14 entidades y 26 relaciones | Revisión académica | Carlos |
| Cierre · Git y reproducibilidad | 5 | Verificado localmente | `README.md`, `requirements.txt`, `deploy/`, migraciones nuevas | — | Instalación limpia, actualización de datos legados y doble carga | PR #11 fusionado y PR #12 borrador | Publicar y revisar el cierre con autorización | Ambos |
| Cierre · Informe y pruebas | 10 | Informe de revisión, evidencia local | `docs/informe/`, `docs/apidog/` | Seis vías de acceso | Colección y suites locales | PDF y registros consultados localmente | Portada confirmada y evidencia AWS | Nicolás |
| Cierre · Demostración y defensa | 10 | Guion actualizado | `docs/defensa.md` | API mediante Apidog | Demostración local preparada | Guion y colección importable | Ensayo conjunto sobre AWS | Ambos |
| Cierre · AWS | 10 | Pendiente | `deploy/` | `/api/info/` público HTTPS | Pendiente de infraestructura autorizada | Plantillas de despliegue y PostgreSQL local | EC2, DNS, certificado y evidencias públicas | Nicolás |
| Cierre · Invitaciones QR | 10 | Verificado localmente | `invitaciones/`, `accesos/qr.py` | `/api/invitaciones/`, `/api/invitaciones/{id}/duracion/`, `/api/accesos/invitacion/` | Alta por nombre, ajuste, auditoría, visibilidad, canje, expiración, revocación y concurrencia | SQLite y PostgreSQL local | Validación pública | Ambos |
| **Total de la rúbrica** | **100** | | | | | | | |

El alcance de las pruebas y los pasos pendientes se detallan en el [registro de integración](integracion-final.md).