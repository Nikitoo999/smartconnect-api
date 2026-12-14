# Personas, accesos y preparación de producción

Base `main`. Rama propuesta `feature/personas-final`. Commit local de cierre `33c0e9c`. Publicación pendiente de aprobación.

## Cambios

- Validaciones de Persona, vinculación con Usuario, JWT y alcance de consulta.
- Credenciales RFID, autenticación de lector mediante hash, autorización explícita por punto y registro centralizado de UID y móvil.
- Historial de solo lectura con permisos, filtros, paginación y desempate estable.
- Semillas locales reproducibles, configuración PostgreSQL y HTTPS por variables y `GET /api/info/` público.

## Verificación para revisión

- `manage.py test config --noinput` aprobó 4 pruebas en el respaldo de esta rama.
- `manage.py makemigrations --check --dry-run` indicó que las migraciones de la rama están completas.
- El ensayo con la rama de Carlos y su cobertura se registran en el [informe de integración](integracion-final.md). El [PR #10](https://github.com/Nikitoo999/smartconnect-api/pull/10) contiene el desarrollo de propiedades e invitaciones que se revisa conjuntamente.
