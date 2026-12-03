# Pruebas manuales de SmartConnect

## Clase 4

1. En PowerShell, seguir «Demostración de Clase 4» del README hasta dejar `runserver` atendiendo. Anotar los IDs impresos por `seed_demo`. Usar una base de demostración recién cargada para reproducir los recuentos.
2. En Apidog, importar el archivo `Clase4.postman_collection.json` mediante la opción de importar una colección Postman. Seleccionar un entorno local. Las colecciones del segundo avance se conservan en sus archivos originales.
3. Configurar `base_url` como `http://127.0.0.1:8000` (sin barra final), `acceso_a` con el ID de Entrada SC4-001, `acceso_b` con el de 002, `acceso_lateral` con el de 003 y `persona` con el ID del residente informado por el comando. Definir `fecha_desde` como el día UTC de la carga y `fecha_hasta` como el día UTC de la prueba, ambos con formato AAAA-MM-DD.
4. Configurar `username=sc4_residente` y `password` con la clave ficticia elegida localmente. Ejecutar **Obtener JWT**. Copiar únicamente el valor de `access` al valor local privado de `token`. Repetir este paso cada vez que cambie la cuenta o venza el JWT. Los nombres de las solicitudes describen escenarios. La identidad efectiva siempre es la del token.
5. Ejecutar las solicitudes en el orden de la tabla. Usar las variables de entorno locales y mantener sus valores privados fuera de las exportaciones.

| Cuenta | Solicitudes de la colección | Comprobación |
| --- | --- | --- |
| Residente | Residente · entrada principal, Residente · entrada lateral | Ambas 201. Primero permitido y luego denegado. Guardar los IDs de respuesta |
| Trabajador | Obtener JWT con `sc4_trabajador`, Trabajador · sin vivienda | 201 permitido en A. La cuenta carece de asignación en las semillas |
| Cualquiera | Intento sin token | 401. Esta solicitud omite la cabecera |
| Residente | Renovar la identidad con Obtener JWT, Historial personal | 200. Solo filas de la persona residente, incluidos sus dos intentos recién creados |
| Administrador A | Obtener JWT con `sc4_admin_a`, Historial administrativo | 200. Solo intentos de sus terrenos |
| Administrador A | Filtrar persona, Filtrar acceso, Filtrar resultado y Filtrar fechas | Cada fila satisface el filtro enviado |
| Administrador A | Combinar filtros | Todas las filas son permitidas de la persona y el punto elegidos, dentro del rango UTC |
| Administrador A | Página 1 y Página 2 | 10 filas en cada página, sin IDs repetidos entre páginas. En esta secuencia `count=26` con el filtro de la entrada principal |
| Administrador A | Terreno B fuera del alcance de A | 200, `count=0`, `results=[]` |
| Administrador A | Historial protegido · PUT, PATCH y DELETE | 405 en la colección. Consultar otra vez el historial para comprobar sus registros |

Para contrastar permisos, repetir **Historial administrativo** con `sc4_admin_b` (solo terrenos pares) y con `sc4_propietario` (solo sus propios intentos, inicialmente cero). Probar **Historial personal** con `sc4_sin_persona` para obtener 403. Para comprobar persistencia desde una segunda consola con la misma ruta SQLite, ejecutar:

```powershell
python manage.py shell -c "from accesos.models import IntentoAcceso; print(list(IntentoAcceso.objects.values('id','persona_id','acceso_id','fecha','resultado','motivo')[:3]))"
```

## Segundo avance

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
