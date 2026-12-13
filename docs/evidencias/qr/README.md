# Evidencias QR

Las imágenes son ejemplos reproducibles y no contienen credenciales ni códigos reales de producción.

| Caso | Resultado esperado | Evidencia |
| --- | --- | --- |
| Canje exitoso | `200`, estado `usada` | `ejemplo-exitoso.png` |
| Invitación vencida | `410`, permanece sin usar | `ejemplo-vencido.png` |
| Puerta incorrecta | `400`, permanece pendiente | `ejemplo-puerta-incorrecta.png` |
| Reuso | primer canje `200`, segundo `409` | `ejemplo-reuso.png` |

La suite automatizada confirma los resultados mediante `python manage.py test invitaciones`.

```powershell
.\\.venv\\Scripts\\python.exe docs\\evidencias\\qr\\generar_evidencias.py
```
