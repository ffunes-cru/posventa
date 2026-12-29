# API para los sistemas de los concesionarios

Deja que el sistema de un concesionario haga por HTTP lo que su gente hace en el portal. Todas las rutas empiezan
con `/posventa/api/v1`. Cómo se generan las claves: [Generar una clave de la API](administracion/claves_api.md). Qué protege cada
cosa: [Seguridad](seguridad.md#api-para-los-sistemas-de-los-concesionarios).

**La misma información está en el servidor, sin entrar al repositorio:** `https://<servidor>/posventa/api/v1/doc`
es una página pública con todas las rutas, sus campos, sus respuestas y un ejemplo de `curl` de cada una. Es la
dirección para pasarle a quien va a integrar.

La especificación completa, en formato OpenAPI 3, está en [`openapi.json`](openapi.json) y en
`https://<servidor>/posventa/api/v1/openapi.json`: se puede abrir en
[Swagger Editor](https://editor.swagger.io/) o importar en Postman, y sirve para generar un cliente.

## Primeros pasos para integrar

1. **Pedir una clave de prueba** al Administrador de Posventa, para el entorno de **staging**. Junto con
   la clave se recibe la dirección de ese entorno. Staging es un entorno de pruebas aparte: lo que se carga ahí no
   llega a producción. La clave de producción es otra y se pide cuando la integración ya funciona.
2. **Probar la conexión:**

   ```bash
   curl -H "Authorization: Bearer <clave>" https://<dirección de staging>/posventa/api/v1/concesionario
   ```

   Responde el nombre del concesionario y cuándo vence la clave.
3. **Leer** máquinas, certificados y reclamos, y bajar `/catalogos` (cambia poco: alcanza con actualizarlo una vez
   por día).
4. **Escribir**: cargar certificados y crear reclamos, siempre con `Idempotency-Key` al crear un reclamo.

Para tener en cuenta:

- **La clave es un secreto**: va en la configuración del servidor del concesionario, nunca en una app que corre en
  el navegador o en el teléfono del usuario, ni en un repositorio de código.
- **La clave vence** (la fecha está en `/concesionario`). Antes de que venza hay que pedir otra: no se renueva sola.
- **Reintentos:** ante un error de red o un 5xx, reintentar con espera creciente. Ante un 4xx, no reintentar sin
  corregir el pedido: el mensaje dice qué falta. Un **429** significa demasiados pedidos seguidos: esperar unos
  segundos.
- **No depender de campos que no están documentados** ni del orden de los campos. Pueden aparecer campos nuevos.

## Reglas generales

- **Clave en cada pedido:** encabezado `Authorization: Bearer <clave>`. Sin clave válida, 401.
- **Cada clave ve solo lo de su concesionario.** Pedir algo de otro responde igual que si no existiera: 404.
- **Identificadores:** la máquina por su **OF** (si tiene varios módulos, sirve la de cualquiera; la respuesta trae siempre la
  primera en `of` y las otras en `of_modulos`) y el reclamo por su **número** (`TK-000123`). Certificados,
  archivos y elementos de catálogo llevan un `id` numérico propio de la API.
- **Fechas** en ISO 8601: `2026-12-04` y, con hora, `2026-12-04T14:30:00Z` (UTC).
- **Listas:** parámetros `limite` (1 a 200, por defecto 50) y `desde` (0 a 1.000.000.000, por defecto 0). La respuesta trae
  `paginacion` con `total`, `limite` y `desde`.

Respuesta correcta:

```json
{"datos": [...], "paginacion": {"total": 37, "limite": 50, "desde": 0}}
```

Error:

```json
{"error": {"codigo": "no_encontrado", "mensaje": "El recurso no existe."}}
```

| Estado | `codigo` | Cuándo |
|---|---|---|
| 401 | `no_autenticado` | Falta la clave, o es inválida, venció o fue revocada. |
| 403 | `sin_concesionario` | El usuario de la clave ya no pertenece al concesionario para el que se generó. |
| 403 | `sin_permiso` | La clave no puede hacer esa operación. |
| 404 | `no_encontrado` | No existe o es de otro concesionario. |
| 422 | `datos_invalidos` | Un parámetro o un dato no pasa una validación; `mensaje` dice cuál. |

## Lectura

| Ruta (`GET`) | Devuelve | Filtros |
|---|---|---|
| `/concesionario` | El concesionario de la clave y cuándo vence la clave. Sirve para probar la conexión. | — |
| `/maquinas` | Máquinas del concesionario y las que le proponen trasladar. | `estado`, `buscar` (OF, número de máquina o cliente) |
| `/maquinas/<OF>` | La máquina con su próximo certificado a cargar, sus certificados, sus reclamos y qué se puede hacer con ella (`puede`). | — |
| `/certificados` | Certificados que cargó el concesionario y los de sus máquinas. | `tipo`, `estado`, `of` |
| `/certificados/<id>` | Un certificado. | — |
| `/certificados/<id>/archivo` | El archivo del certificado (descarga). | — |
| `/reclamos` | Reclamos del concesionario. | `estado`, `tipo`, `of`, `buscar` (número o descripción) |
| `/reclamos/<número>` | El reclamo con su clasificación, medidas de seguimiento, archivos y mensajes con el Staff. | — |
| `/reclamos/<número>/archivos/<id>` | Un archivo del reclamo (descarga). Los archivos pesados traen su enlace de Drive en `archivos_pesados`. | — |
| `/catalogos` | Sistemas → subsistemas → problemas y campos adicionales, tipos de desvío, y los valores posibles de estados y tipos. | — |
| `/concesionarios` | Concesionarios de la red (para elegir el destino de un traslado); `propio` marca el de la clave. | — |
| `/provincias` | Provincias de Argentina. | — |
| `/limites` | Tamaño máximo de un archivo común, de un fragmento y de un archivo pesado, y dónde se guardan. | — |

Se publica lo mismo que el concesionario ve en el portal, también los números de aviso, orden y pedido de SAP del
reclamo (`sap`). No salen los datos internos del Staff (notas SAP, prioridad, notas internas, comentarios de las
medidas) ni, del cliente final, más que el nombre.

## Escritura

Los pedidos de escritura llevan cuerpo JSON (`Content-Type: application/json`). Crear responde **201** con el
registro creado; modificar y enviar, **200**. Un campo que la ruta no admite (o mal escrito) se rechaza con 422. Las reglas de negocio son las del portal y las aplica el mismo código: si una no se cumple, la
respuesta es 422 con el mismo mensaje que vería la persona en pantalla, y no queda nada cargado.

Los archivos van dentro del JSON, en base64: `{"nombre": "fru.pdf", "contenido": "<base64>"}`, hasta 20 MB cada uno
y 30 MB por pedido. El tipo de archivo sale del nombre.

| Ruta (`POST`) | Qué hace | Cuerpo |
|---|---|---|
| `/maquinas/<OF>/certificados` | Carga un certificado de la máquina. Orden FRU → FEU → CPM, uno de cada tipo; el FRU pasa la máquina a STOCK y el CPM a VENDIDA. | `tipo` (`fru`, `feu`, `cpm`…), `archivo` (PDF, JPG o PNG), `fecha` (opcional, hoy por defecto), `observaciones` (opcional) |
| `/maquinas/<OF>/reclamos` | Crea un reclamo, en borrador o ya enviado. El tipo (Pre o Post-PM) sale de la máquina. | Ver abajo |
| `PATCH /reclamos/<número>` | Modifica un reclamo en borrador: cambian solo los campos que vienen. No cambia el sistema ni el subsistema. | Los de crear, salvo `sistema_id`, `subsistema_id`, `archivos` y `enviar` |
| `/reclamos/<número>/archivos` | Agrega un archivo liviano, también después de enviado (no si está rechazado o cerrado). | `nombre`, `contenido` |
| `/reclamos/<número>/archivos_pesados` | Recibe un fragmento de un archivo pesado. Ver abajo. | Bytes del fragmento |
| `/reclamos/<número>/enviar` | Envía el borrador al Staff. Necesita al menos un archivo o el enlace de multimedia. | — |
| `/reclamos/<número>/mensajes` | Deja un mensaje para el Staff. | `texto` (texto plano) |

### Traslados y liberación

| Ruta (`POST`) | Quién | Qué hace | Cuerpo |
|---|---|---|---|
| `/maquinas/<OF>/traslado` | El dueño | Propone trasladar una máquina en STOCK. Queda PENDIENTE hasta que el destino resuelva. | `concesionario_id` (de `/concesionarios`), `provincia_id` (de `/provincias`), `ciudad` |
| `/maquinas/<OF>/traslado/aceptar` | El destino | La máquina pasa a ser suya, LIBERADA: empieza de nuevo con el FRU. | — |
| `/maquinas/<OF>/traslado/rechazar` | El destino | La máquina vuelve a su dueño. | — |
| `/maquinas/<OF>/traslado/cancelar` | El dueño | Retira la propuesta. | — |
| `/maquinas/<OF>/liberacion` | El dueño | Pide liberar la máquina (canje o reinicio). La aprueba el Administrador de Posventa. | `motivo` |

El `id` de cada concesionario se pide siempre a `/concesionarios`: no conviene guardarlo fijo en el sistema que
integra. Desde la versión 2.0.0 del módulo el concesionario es la empresa de Odoo y esos `id` cambiaron; los
nombres de los campos y las rutas son los mismos.

Responden 200 con la máquina (salvo `rechazar`, porque el destino deja de verla). El concesionario destino ve la
máquina en `/maquinas` mientras el traslado está pendiente, con `traslado_pendiente.soy_destino` en `true`. Si la
acción le corresponde al otro concesionario, 403.

### Crear un reclamo

| Campo | Para | Notas |
|---|---|---|
| `descripcion`, `acciones_realizadas` | Todos | Texto. |
| `enlace_multimedia` | Todos | Dirección web (`https://...`) con fotos o videos. |
| `tipo_desvio_id` | Pre-PM | Id de `tipos_desvio` en `/catalogos`. |
| `sistema_id`, `subsistema_id` | Post-PM, obligatorios | Ids de `/catalogos`. |
| `problema_id` o `problema_no_listado: true` | Post-PM, uno de los dos | |
| `hectareas` | Post-PM, mayor que 0 | |
| `ubicacion_actual` | Post-PM | Texto. |
| `campos_adicionales` | Los que pida el subsistema | Lista de `{"id", "valor"}`; los obligatorios y las opciones están en `/catalogos`. |
| `archivos` | Opcional | Lista de `{"nombre", "contenido"}`. |
| `enviar` | Opcional | `true` para crearlo y enviarlo en el mismo pedido. |

El pedido es **una sola operación**: si algo falla (por ejemplo, `enviar` sin archivos), no queda ni el borrador.

**Reintentos sin duplicados:** mandar el encabezado `Idempotency-Key` con un valor propio de cada reclamo (por
ejemplo, el número del reclamo en el sistema del concesionario). Si el pedido se repite con la misma clave, la API
no crea otro: responde **200** con el reclamo que ya existe.

```bash
curl -X POST https://<servidor>/posventa/api/v1/maquinas/OF-1234/reclamos \
  -H "Authorization: Bearer <clave>" -H "Content-Type: application/json" -H "Idempotency-Key: reclamo-8841" \
  -d '{"descripcion": "Faltan los bulones de la tolva", "tipo_desvio_id": 2, "enviar": true,
       "archivos": [{"nombre": "tolva.jpg", "contenido": "/9j/4AAQ..."}]}'
```

### Subir un archivo pesado (videos)

Lo que supera el tamaño de un archivo común (`archivo_bytes` en `GET /limites`, 20 MB) se sube **por fragmentos**,
con la misma subida que usa el portal: queda en el servidor y pasa a Google Drive en segundo plano.

1. `GET /limites` dice el tamaño de fragmento (`fragmento_bytes`) y el máximo por archivo (`archivo_pesado_bytes`).
2. Partir el archivo en fragmentos de `fragmento_bytes` (el último, lo que quede) y mandarlos **en orden**:

   `POST /reclamos/<número>/archivos_pesados?subida=<id>&nombre=<archivo>&fragmento=<n>&fragmentos=<total>&bytes=<tamaño total>`

   con los bytes del fragmento en el cuerpo (`Content-Type: application/octet-stream`). `subida` es un identificador
   que elige el sistema (por ejemplo un UUID), el mismo para todos los fragmentos del archivo; `fragmento` empieza
   en 0.
3. Cada fragmento responde 200 (`"estado": "fragmento_recibido"`); el último, **201** con `"estado": "completo"` y
   el archivo. Un fragmento que falló se puede reenviar; el último tiene que llegar cuando ya están todos.

El archivo aparece en `archivos_pesados` del reclamo con `estado` `procesando` hasta que está en Drive
(`disponible`, con su `url`). Si el servidor guarda los archivos en Odoo (`"almacenamiento": "odoo"` en `/limites`),
queda como un archivo común del reclamo, en `archivos`.

```bash
curl -X POST "https://<servidor>/posventa/api/v1/reclamos/TK-000123/archivos_pesados?subida=6f1c2a9e4b7d&nombre=falla.mp4&fragmento=0&fragmentos=40&bytes=31457280" \
  -H "Authorization: Bearer <clave>" -H "Content-Type: application/octet-stream" --data-binary @falla.mp4.parte00
```

### Cargar un certificado

```bash
curl -X POST https://<servidor>/posventa/api/v1/maquinas/OF-1234/certificados \
  -H "Authorization: Bearer <clave>" -H "Content-Type: application/json" \
  -d '{"tipo": "fru", "fecha": "2026-12-04", "archivo": {"nombre": "fru.pdf", "contenido": "JVBERi0xLjQ..."}}'
```

## Para quien mantiene la API

- **Una ruta nueva o un campo nuevo se agrega también a `tools/openapi.py`** y se regenera `docs/openapi.json`
  ([Herramientas](herramientas.md#comandos-frecuentes)). `tests/test_api_openapi.py` falla si la especificación no coincide
  con las rutas del código o con los campos de las respuestas.
- La página `/posventa/api/v1/doc` (`controllers/api_doc.py`, `views/api_doc_templates.xml`) se arma sola desde la
  especificación con `tools/openapi_pagina.py`, que no depende de posventa: otro módulo con su propio
  `openapi.py` puede usarlo igual. Para que un pedido tenga un ejemplo que funcione, ponerle `example` al esquema.
- Rutas en `controllers/api.py`; qué campos se publican y con qué nombre, en `controllers/api_formato.py`.
- **Los nombres del JSON son un contrato**: no se renombran ni se quitan. Se puede agregar. Un cambio incompatible
  va en `/posventa/api/v2`.
- Todo se busca como el usuario de la clave (`_buscar`, `_lista`): no usar `sudo()` ni `browse()` con un id que
  vino del pedido.
- Cada ruta nueva lleva su test de aislamiento entre dos concesionarios (`tests/test_api_*.py`) y su test de que
  pide clave.
- Un campo nuevo de un reclamo se suma a `CAMPOS_TEXTO_RECLAMO` o `CAMPOS_CATALOGO_RECLAMO` (`controllers/api.py`)
  y a `api_formato.py`. Los campos del Staff no se aceptan nunca.
- En las rutas de escritura el controlador valida solo la forma del pedido (tipos, fechas, base64); las reglas de
  negocio quedan en el modelo. Un pedido rechazado no deja nada cargado (`_error` hace rollback).
