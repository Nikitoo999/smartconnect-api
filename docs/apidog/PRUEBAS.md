# Guía manual del segundo avance

Usar la SQLite independiente y los datos ficticios del README. Importar cada JSON de esta carpeta en un proyecto de prueba separado para conservar las solicitudes de ambos integrantes. Definir `username` y `password` en el entorno privado de Apidog para la cuenta de cada caso. La colección Api utiliza `token` para el access JWT y la colección SmartConnect API utiliza `access`. Guardar también `refresh` en el entorno privado. Usar el host local y conservar los valores de las variables únicamente en la sesión de pruebas.

| Cuenta | Solicitud | Comprobación esperada |
| --- | --- | --- |
| Carlos | POST `/api/token/` con usuario y contraseña locales | 200, guardar access y refresh |
| Carlos | POST `/api/token/refresh/` con `{"refresh":"{{refresh}}"}` | 200, usar el nuevo access |
| Anónima | GET `/api/viviendas/` primero sin encabezado y luego con `Bearer invalido` | 401 en ambas |
| Carlos | GET `/api/personas/{carlos}/` y GET `/api/personas/{maria}/` | 200 y 403 respectivamente |
| Carlos | GET `/api/viviendas/?terreno={sur}` y GET `/api/viviendas/{depto301}/` | 200 con lista vacía y 403 en detalle |
| Carlos | GET `/api/puntos-acceso/?terreno={norte}&activo=true` | 200, portón del Norte |
| Carlos | POST `/api/asignaciones-viviendas/` con Martin, Casa 12 y tipo `residente` | 201, guardar ID y repetir para obtener 400 |
| Carlos | PATCH a esa asignación con fin anterior al inicio | 400 |
| Carlos | PATCH a esa asignación con `vivienda` de Sur o con tipo `propietario_admin` | 403 en ambos |
| Carlos | POST de residente para Sofia en Depto 301 | 403 |
| Maria | POST de vivienda en Norte con `tipo=casa` e identificador nuevo | 201 |
| Maria | DELETE de Casa 12 y después DELETE de la vivienda nueva | 409 y 204 respectivamente |
| Superusuario | Crear cuenta sin Persona, otra con Persona inactiva y una tercera con una única asignación vencida | Las dos primeras reciben 403 al listar viviendas. La tercera recibe 403 al consultar el detalle de la vivienda anterior |
| Superusuario | GET de vivienda por un ID inexistente | 404 |

Los valores entre llaves identifican registros del entorno. Para cada escritura rechazada, consultar previamente el registro como superusuario, repetir el GET después y comparar campos, identificadores y cantidad de filas. Guardar evidencia de método, ruta, estado y resultado con datos ficticios. Excluir cabeceras de autorización, credenciales, respuestas del login y valores de entorno de la evidencia compartida.

Esta guía describe resultados esperados para ejecución manual. La evidencia automatizada se reproduce con `python manage.py test`.
