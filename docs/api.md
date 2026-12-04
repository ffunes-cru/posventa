# API para los sistemas de los concesionarios

Deja que el sistema de un concesionario haga por HTTP lo que su gente hace en el portal. Todas las rutas empiezan
con `/posventa/api/v1`. Cómo se generan las claves: [Operación](operacion.md#claves-de-la-api). Qué protege cada
cosa: [Seguridad](seguridad.md#api-para-los-sistemas-de-los-concesionarios).

## Reglas generales

- **Clave en cada pedido:** encabezado `Authorization: Bearer <clave>`. Sin clave válida, 401.
- **Cada clave ve solo lo de su concesionario.** Pedir algo de otro responde igual que si no existiera: 404.
- **Identificadores:** la máquina por su **OF** y el reclamo por su **número** (`TK-000123`). Certificados,
  archivos y elementos de catálogo llevan un `id` numérico propio de la API.
- **Fechas** en ISO 8601: `2026-12-04` y, con hora, `2026-12-04T14:30:00Z` (UTC).
- **Listas:** parámetros `limite` (1 a 200, por defecto 50) y `desde` (por defecto 0). La respuesta trae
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
| `/maquinas` | Máquinas del concesionario y las que le proponen trasladar. | `estado`, `buscar` (OF o cliente) |
| `/maquinas/<OF>` | La máquina con su próximo certificado a cargar, sus certificados, sus reclamos y qué se puede hacer con ella (`puede`). | — |
| `/certificados` | Certificados que cargó el concesionario y los de sus máquinas. | `tipo`, `estado`, `of` |
| `/certificados/<id>` | Un certificado. | — |
| `/certificados/<id>/archivo` | El archivo del certificado (descarga). | — |
| `/reclamos` | Reclamos del concesionario. | `estado`, `tipo`, `of`, `buscar` (número o descripción) |
| `/reclamos/<número>` | El reclamo con su clasificación, medidas de seguimiento, archivos y mensajes con el Staff. | — |
| `/reclamos/<número>/archivos/<id>` | Un archivo del reclamo (descarga). Los archivos pesados traen su enlace de Drive en `archivos_pesados`. | — |
| `/catalogos` | Sistemas → subsistemas → problemas y campos adicionales, tipos de desvío, y los valores posibles de estados y tipos. | — |

Se publica lo mismo que el concesionario ve en el portal. No salen los datos internos del Staff (números de SAP,
prioridad, notas internas, comentarios de las medidas) ni, del cliente final, más que el nombre.

## Escritura

Los pedidos de escritura son `POST` con cuerpo JSON (`Content-Type: application/json`) y responden **201** con el
registro creado. Las reglas de negocio son las del portal y las aplica el mismo código: si una no se cumple, la
respuesta es 422 con el mismo mensaje que vería la persona en pantalla, y no queda nada cargado.

Los archivos van dentro del JSON, en base64: `{"nombre": "fru.pdf", "contenido": "<base64>"}`, hasta 20 MB.

| Ruta (`POST`) | Qué hace | Cuerpo |
|---|---|---|
| `/maquinas/<OF>/certificados` | Carga un certificado de la máquina. Orden FRU → FEU → CPM, uno de cada tipo; el FRU pasa la máquina a STOCK y el CPM a VENDIDA. | `tipo` (`fru`, `feu`, `cpm`…), `archivo` (PDF, JPG o PNG), `fecha` (opcional, hoy por defecto), `observaciones` (opcional) |

```bash
curl -X POST https://<servidor>/posventa/api/v1/maquinas/OF-1234/certificados \
  -H "Authorization: Bearer <clave>" -H "Content-Type: application/json" \
  -d '{"tipo": "fru", "fecha": "2026-12-04", "archivo": {"nombre": "fru.pdf", "contenido": "JVBERi0xLjQ..."}}'
```

## Para quien mantiene la API

- Rutas en `controllers/api.py`; qué campos se publican y con qué nombre, en `controllers/api_formato.py`.
- **Los nombres del JSON son un contrato**: no se renombran ni se quitan. Se puede agregar. Un cambio incompatible
  va en `/posventa/api/v2`.
- Todo se busca como el usuario de la clave (`_buscar`, `_lista`): no usar `sudo()` ni `browse()` con un id que
  vino del pedido.
- Cada ruta nueva lleva su test de aislamiento entre dos concesionarios (`tests/test_api_*.py`) y su test de que
  pide clave.
- En las rutas de escritura el controlador valida solo la forma del pedido (tipos, fechas, base64); las reglas de
  negocio quedan en el modelo. Un pedido rechazado no deja nada cargado (`_error` hace rollback).
