# SmartConnect · Evidencias de Unidad 3, Clase 4

Se revisó el PDF `U3_Clase4_Semillas_Accesos_Historial_TI3041.pdf`, incluida la tabla de evaluación. Se trabajó en la rama local `feature/accesos-historial`, desde el contenido integrado en `origin/main`. La demostración utilizó una SQLite nueva seleccionada con `SMARTCONNECT_SQLITE_PATH`.

## Verificación de la rúbrica

| Criterio | Implementación | Resultado observado | Estimación |
| --- | --- | --- | --- |
| Semillas y coherencia | `accesos/management/commands/seed_demo.py` | Dos ejecuciones con los mismos recuentos. Integridad referencial comprobada. La prueba compara también los valores de todas las filas y verifica las ocho claves | 5/5 |
| Registro de intentos | `accesos/views.py`, `serializers.py`, `services.py`, `models.py` | JWT real, tres POST por HTTP local y lectura de los registros. Los campos controlados por el servidor se rechazan en la entrada | 5/5 |
| Historial | `HistorialQuerySet.visible_para`, `FiltrosHistorial`, `PaginaHistorial` y `accesos/tests.py` | Aislamiento de terrenos, alcance personal, filtros individuales y combinados, desempate por ID y dos páginas de diez filas | 10/10 |

Estimación técnica de 20/20. La calificación y la demostración presencial corresponden al profesor y al equipo.

## Recuentos de seed_demo

| Tabla | Primera ejecución | Segunda ejecución |
| --- | ---: | ---: |
| Persona | 100 | 100 |
| Terreno | 100 | 100 |
| Vivienda | 100 | 100 |
| PuntoAcceso | 100 | 100 |
| AsignacionVivienda | 3 | 3 |
| AutorizacionAcceso | 4 | 4 |
| IntentoAcceso | 25 | 25 |
| User | 8 | 8 |

Las entradas 001 y 003 pertenecen a la parcela A. La 002 pertenece a B. Los dos administradores activos se reparten las cien parcelas. Las 25 filas iniciales comprenden 24 intentos en A y uno en B. La prueba del trabajador verifica explícitamente la ausencia de asignaciones de vivienda.

El comando usa identificadores estables y un grupo Django de demostración sin permisos para marcar el lote. La marca, las cuentas y los datos se confirman en la misma transacción. La segunda ejecución reconoce el lote y conserva incluso las claves y las fechas originales. Una colisión previa de nombres reservados cancela la primera carga y la transacción revierte las escrituras.

## Respuestas HTTP observadas

Se levantó un servidor WSGI local en 127.0.0.1 con la aplicación Django y la SQLite independiente. Se obtuvieron los access JWT con `POST /api/token/`. Estas son las respuestas a tres peticiones sucesivas a `POST /api/intentos-acceso/`, todas con HTTP 201.

```json
{"id":26,"persona":3,"acceso":1,"terreno":1,"fecha":"2026-12-03T01:20:22.455004Z","resultado":"permitido","motivo":"Autorización vigente"}
```

```json
{"id":27,"persona":3,"acceso":3,"terreno":1,"fecha":"2026-12-03T01:20:22.964423Z","resultado":"denegado","motivo":"No existe una autorización vigente"}
```

```json
{"id":28,"persona":5,"acceso":1,"terreno":1,"fecha":"2026-12-03T01:20:23.495465Z","resultado":"permitido","motivo":"Autorización vigente"}
```

El intento sin token devolvió 401. Con el JWT de `sc4_admin_a`, el GET filtrado por `acceso=1` devolvió 200 y `count=26`. La página 1 devolvió los IDs `28,26,24,23,22,21,20,19,18,17`. La página 2 devolvió `16,15,14,13,12,11,10,9,8,7`. Con `acceso=2`, el mismo administrador recibió 200 y esta colección vacía.

```json
{"count":0,"next":null,"previous":null,"results":[]}
```

## Pruebas y artefactos

- Línea base de la rama de partida: 16 pruebas aprobadas. Suite integrada: 28 pruebas aprobadas, incluidas las 16 anteriores. Se ejercitaron los permisos de los CRUD previos y la operación de asignación.
- `python manage.py check` devolvió cero incidencias. `python manage.py migrate` aplicó todas las migraciones sobre una base vacía. `python manage.py makemigrations --check --dry-run` devolvió `No changes detected`.
- La suite cubre vigencia inclusiva, permisos futuros, vencidos e inactivos, punto deshabilitado, entradas manipuladas, JWT ausente e inválido, Persona inactiva o ausente, permisos de superusuario, consultas fuera de alcance, paginación y métodos de escritura. Comprueba además las restricciones de base de datos y la protección de las relaciones históricas.
- Se interpretaron las 18 solicitudes del JSON importable con el cliente de pruebas de Django, sustituyendo las variables por valores locales. Sus códigos de estado coincidieron con los esperados. Las tres decisiones y la paginación también se verificaron por HTTP local. Queda pendiente la importación y ejecución interactiva en Apidog.
- Se leyó el XML de Draw.io v4 y se compararon sus relaciones con los modelos Django. Contiene nueve entidades y trece claves foráneas, incluida la relación uno a uno de la cuenta. La edición y el diseño del diagrama original v3 quedan disponibles.
- La migración es `accesos/migrations/0001_initial.py`. Las rutas están en `accesos/urls.py` y el panel de gestión en `accesos/admin.py`. Se reutiliza `obtener_persona` de Propiedades. El terreno que figura en cada intento queda fijado al registrarlo, incluso si después se mueve el punto.

## Repetir y defender la demostración

1. Completar la instalación de PowerShell, seleccionar una SQLite nueva, aplicar migraciones y ejecutar dos veces las semillas como indica el [README](../README.md).
2. Ejecutar `python manage.py test` y `python manage.py runserver`. Importar la [colección de Clase 4](apidog/Clase4.postman_collection.json) y seguir la [guía por cuenta](apidog/PRUEBAS.md).
3. Explicar la identidad con los dos primeros POST. Simple JWT comprueba el token y Django expone la cuenta como `request.user`. Su relación uno a uno identifica a la persona. Cambiar el punto en el JSON conserva la identidad y puede cambiar el resultado.
4. Mostrar la autorización del trabajador. La vigencia, la persona, el punto y su estado deciden el permiso. El servicio guarda un intento con la decisión y el motivo en la misma transacción de la operación. HTTP 201 confirma esa escritura para ambas decisiones.
5. Cambiar al administrador A y pedir B. El servidor construye primero el conjunto visible según la administración de terrenos o la identidad personal. Después aplica cada filtro al conjunto ya restringido. Ordena por fecha e ID descendentes y DRF entrega diez filas por página.
6. Mostrar dos recuentos consecutivos de semillas y contrastarlos con los POST. El comando reconoce su lote previo. En cambio, cada POST válido representa un intento nuevo y genera su propia fila.

La apertura es simulada. La base histórica mantiene la incompatibilidad de migraciones documentada en el README. Para entregar después de la revisión local, obtener el hash con `git rev-parse HEAD` en la rama indicada. [Repositorio del equipo](https://github.com/Nikitoo999/smartconnect-api).
