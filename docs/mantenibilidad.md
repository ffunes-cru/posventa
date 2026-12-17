# Mantenibilidad

Estado del código medido con **complejidad ciclomática** función por función, cruzada con la cobertura de
los tests, con los puntos críticos analizados y una lista priorizada de mejoras. La primera parte se
escribe a mano; desde *Resumen por área* el documento lo genera `tools/complejidad.py`.

## Qué se mide

### Complejidad ciclomática (CCN)

Es la cantidad de **caminos independientes** que tiene una función: 1 más uno por cada punto en que el
código se bifurca. Se usa porque se relaciona directamente con dos costos:

- **Entender**: cada bifurcación es un caso más que hay que tener en la cabeza al leer o cambiar la
  función.
- **Probar**: es la cantidad mínima de tests para recorrer todos los caminos. Una función con CCN 40
  necesita 40 casos para cubrirse entera; en la práctica, nadie los escribe.

La mide [lizard](https://github.com/terryyin/lizard) 1.25, igual para Python y JavaScript. Suma 1 por:

| Python | JavaScript |
|---|---|
| `if`, `elif`, `for`, `while`, `except`, `finally` | `if`, `for`, `while`, `catch`, `case` |
| `and`, `or` (también dentro de f-strings) | `&&`, `\|\|`, `??` (también dentro de `` `${…}` ``) |
| `if` y `for` de una comprensión; `x if c else y` | el ternario `c ? x : y` |

No suman: `else`, `with`, `return`, ni el encadenamiento opcional `?.` de JavaScript.

### Escala

| Rango | CCN | Lectura |
|:-:|--:|---|
| **A** | 1–5 | Simple. Se entiende de una lectura. |
| **B** | 6–10 | Bien estructurada. Es el techo para código nuevo. |
| **C** | 11–20 | Compleja. Aceptable si la complejidad es del problema (muchas validaciones), no de la forma. |
| **D** | 21–30 | Muy compleja. Cuesta cambiarla sin romper un caso; conviene dividirla. |
| **E** | 31–40 | Alarmante. |
| **F** | 41+ | Inmantenible en la práctica: nadie puede tener todos los caminos en la cabeza ni probarlos. |

Es la escala de McCabe que usan radon y SonarQube. Además se mide:

- **Líneas de código** (NLOC): líneas con código, sin comentarios ni líneas en blanco. Más de ~60 en una
  función suele indicar que hace varias cosas.
- **Parámetros**: más de 5 suele indicar que falta agrupar datos (un dict o un registro).

### Lo que la cifra no dice

- **Inflación por valores por defecto.** `x or ''` suma 1 aunque no sea una decisión de negocio. Por
  ejemplo, `pv.maquina.get_portal_detail_data` da 21, pero casi todo son `or ''` y condiciones de una
  línea al armar un diccionario (ver *Puntos críticos*).
- **Funciones largas pero lineales.** Una función que arma HTML puede tener CCN bajo y 150 líneas: hay
  que mirar también las líneas de código.
- **Funciones anónimas.** En JavaScript cada callback (`forEach(x => …)`) se mide aparte de la función
  que lo contiene. La función que lo contiene "parece" más simple de lo que es.
- **No mide anidamiento ni nombres.** Dos funciones con el mismo CCN pueden leerse muy distinto.

## Estado general

**Sano.** De 335 funciones (servidor y navegador, sin tests), el 95 % está en A o B y la mediana es 2. No
hay ninguna en E ni F; hay 2 en D y 13 en C, casi todas validaciones con muchas reglas de negocio.

El **núcleo** (estados del reclamo, quién puede escribir qué, pertenencia al concesionario, vigencia y
secuencia de certificados) está en A–C y los tests lo recorren casi entero:

| Función | Qué hace | CCN | Cobertura |
|---|---|--:|--:|
| `pv.ticket._write_estado` y `action_tomar/aceptar/rechazar/cerrar_ticket` | Cambios de estado del reclamo | 1–3 | 100 % |
| `pv.ticket.action_enviar_ticket` | El concesionario envía el reclamo | 7 | 85 % |
| `pv.ticket._check_write_permitido` | Qué campo puede cambiar quién y en qué estado | 12 | 93 % |
| `pv.ticket.create` | Alta del reclamo (concesionario, certificado, tipo) | 9 | 100 % |
| `res.partner._pv_opera`, `_pv_concesionario_del_usuario` | Concesionario con el que opera el usuario | 1–2 | 100 % |
| `pv.certificado._es_vigente_para_reclamos` | Si un certificado habilita reclamos | 4 | 100 % |
| `pv.certificado._check_secuencia` | FRU → FEU → CPM | 15 | 84 % |
| `pv.ticket._check_clasificacion` | Sistema, subsistema, problema y hectáreas | 15 | 89 % |

*Cobertura*: porcentaje de las líneas de la función que ejecutan los tests del módulo (`coverage.py`,
noviembre de 2026). En total, los tests recorren el **88 %** de las líneas de Python. Los archivos por
debajo del 80 % son el tablero (66 %), el controlador de subida (71 %), las medidas de seguimiento (74 %),
los asistentes de liberar y trasladar (75 %), el de cierre (79 %) y `tools/drive.py` (79 %). El
JavaScript no se mide; lo prueban los tours del portal.

### El riesgo real: complejo y sin tests

| Función | CCN | Cobertura | Qué falta probar |
|---|--:|--:|---|
| `upload_chunk` (`controllers/multimedia.py`) | 29 | 72 % | **Todos los caminos de error**, incluidos los dos de permisos: ticket inexistente o sin acceso (404) y ticket de otro concesionario (403). También parámetros inválidos, cantidad de fragmentos que no coincide, fragmento más grande que lo configurado, fragmentos faltantes, archivo final de otro tamaño y modo *Odoo* (adjunto). |
| `pv.cerrar.ticket.wizard.default_get` | 13 | 33 % | Que el asistente de cierre traiga los datos que ya tenía el reclamo. |
| `upload_status` (`controllers/multimedia.py`) | 4 | 20 % | La consulta de estado de una subida. |

El primero es el único que importa: es la puerta de entrada de archivos desde el portal. El código tiene
los controles (`has_access('write')` sobre el ticket y pertenencia al concesionario), pero **ningún test
avisaría si un cambio los rompe**.

## Puntos críticos

Las 2 funciones en rango D y las C que conviene mirar.

### D · `upload_chunk` — CCN 29, 91 líneas

Recibe un fragmento de un archivo pesado y, con el último, arma el archivo y lo deja para Drive (o lo
guarda como adjunto en modo *Odoo*). Hace cuatro cosas en secuencia: **validar** (parámetros, acceso al
ticket, pertenencia, límites de tamaño), **guardar el fragmento**, **ensamblar** cuando llega el último y
**entregar** el archivo según el modo de almacenamiento. Cada validación es un `if … return _error(…)`:
de ahí sale casi toda la complejidad.

- **Riesgo**: medio. Es código de seguridad (lo llama cualquier usuario logueado, con `csrf=False`) y sus
  caminos de error no tienen tests.
- **Cómo bajarla**: una función por etapa (`_validar_subida`, `_guardar_fragmento`, `_ensamblar`) y el
  controlador solo las encadena. Cada una queda en A–B y se puede probar por separado. Antes, escribir los
  tests de los errores (mejora 1) para dividirla con red.

### D · `pv.maquina.get_portal_detail_data` — CCN 21, 39 líneas

Arma el diccionario con los datos de la máquina para el portal y los asistentes. **No es compleja**: la
cifra sale de nueve `x or ''` y de condiciones de una línea en los permisos (`puede_crear_ticket`,
`puede_transferir`…). No tiene caminos que se crucen y los tests la recorren entera (100 %). No hace falta
tocarla.

### C · `pv.cerrar.ticket.wizard.action_confirmar` — CCN 15, 57 líneas

Valida el cierre, cierra el reclamo, adjunta el comprobante y escribe el resumen en el chatter. Las tres
primeras partes son cortas; el largo sale del resumen, armado como HTML en un string con siete
`escape(…)`. Separar el resumen en `_mensaje_cierre()` (o una plantilla QWeb) la deja en ~8.

### C · `pv.cerrar.ticket.wizard.default_get` — CCN 13, 15 líneas

Copia cuatro campos del reclamo al asistente, cada uno con su `if`. Un bucle sobre una lista de campos la
deja en ~4. Es la de menor cobertura (33 %).

### C · Validaciones (`_check_secuencia`, `_check_clasificacion`, `_check_write_permitido`, `stepError`, `validateStep`)

Una regla por `if`, cada una con su mensaje. La complejidad es la del problema, no la de la forma: se
leen de arriba abajo y están cubiertas (84–93 %). Partirlas no las haría más claras.

### C · Lectura del Excel de máquinas (`_leer_excel`, `_validar_filas`)

Leer y validar una planilla: un caso por columna y por error posible. Cubiertas al 82 y 100 %.

### C · `uploadFileInChunks` (`static/src/shared/chunk_upload.js`) — CCN 16

Envía los fragmentos con reintentos. Mezcla el bucle de fragmentos con el de reintentos y el armado del
mensaje de error; sacar el envío de un fragmento con reintentos a su propia función la deja en ~6.

## Mejoras priorizadas

| # | Qué | Por qué | Esfuerzo | CCN hoy → esperado |
|---|---|---|---|---|
| 1 | Tests de los errores de `upload_chunk` (permisos, parámetros, tamaños, fragmentos, modo *Odoo*) | Es la entrada de archivos desde el portal y sus controles de acceso no tienen tests | Bajo | — |
| 2 | Dividir `upload_chunk` en validar, guardar, ensamblar | Con la 1 hecha, cada parte queda probada por separado | Medio | 29 → ninguna parte > 10 |
| 3 | `default_get` del cierre con una lista de campos, y su test | Simple y casi sin cobertura | Bajo | 13 → ~4 |
| 4 | Resumen del cierre en `_mensaje_cierre()` | HTML en un string largo | Bajo | 15 → ~8 |
| 5 | Envío de un fragmento con reintentos aparte en `chunk_upload.js` | Dos bucles mezclados | Bajo | 16 → ~6 |

## Reglas para el código nuevo

1. **CCN ≤ 10** (rango B) en toda función nueva. Si el problema pide más (una validación larga), dejar
   escrito por qué en el docstring.
2. **No hacer crecer una función C o peor**: lo nuevo, en una función aparte que se llame desde ahí.
3. **Una función, una tarea**: si el docstring necesita "y después…", son dos funciones.
4. **Todo control de acceso con su test**, también el camino que deniega.
5. **HTML en plantillas** (QWeb), no armado en strings: escapan solas y no suman caminos.
6. Al cambiar código, **regenerar este documento** y commitearlo junto.

Estilos: ver [Arquitectura › Decisiones de diseño](arquitectura.md#decisiones-de-diseño-que-conviene-conocer).

## Regenerar

Desde la carpeta del módulo (no necesita Odoo ni una base):

```bash
uv run --no-project --with lizard==1.25.0 python tools/complejidad.py
```

Reescribe solo lo que está entre los marcadores `complejidad:inicio` y `complejidad:fin`; el análisis de
arriba se actualiza a mano. Si una función de *Puntos críticos* cambia de rango, corregir su texto. Las
cifras de *Estado general* son de noviembre de 2026.

La cobertura de tests se mide aparte, en una base de prueba (`coverage` no es dependencia del módulo):

```bash
python -m coverage run --source=addons/posventa --omit='*/tests/*,*/migrations/*' \
    odoo-bin -d <base_de_prueba> -i posventa --test-tags /posventa --stop-after-init --http-port 8299
python -m coverage report --show-missing
```

<!-- complejidad:inicio (generado por tools/complejidad.py, no editar a mano) -->

## Resumen por área

| Área | Funciones | Líneas de código | CCN promedio | CCN máxima | CCN > 10 | A | B | C | D | E | F |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Servidor | 378 | 3355 | 3.6 | 21 | 16 | 310 | 52 | 15 | 1 | 0 | 0 |
| Navegador | 103 | 816 | 2.5 | 17 | 4 | 94 | 5 | 4 | 0 | 0 | 0 |
| Tests | 364 | 4273 | 1.7 | 15 | 2 | 355 | 7 | 2 | 0 | 0 | 0 |
| **Total** | 845 | 8444 | 2.6 | 21 | 22 | 759 | 64 | 21 | 1 | 0 | 0 |

## Funciones que requieren atención (CCN > 10)

Ordenadas de mayor a menor complejidad.

| CCN | Rango | Función | Ubicación | Líneas de código | Parámetros |
|--:|:-:|---|---|--:|--:|
| 21 | D | `recibir_fragmento` | [controllers/multimedia.py:35](../controllers/multimedia.py#L35) | 67 | 7 |
| 20 | C | `get_portal_detail_data` | [models/pv_maquina.py:197](../models/pv_maquina.py#L197) | 39 | 1 |
| 18 | C | `_campos_adicionales` | [controllers/api.py:342](../controllers/api.py#L342) | 26 | 4 |
| 17 | C | `_check_secuencia` | [models/pv_certificado.py:154](../models/pv_certificado.py#L154) | 23 | 1 |
| 17 | C | `stepError` | [static/src/frontend/wizards/ticket_wizard.js:231](../static/src/frontend/wizards/ticket_wizard.js#L231) | 33 | 1 |
| 16 | C | `uploadFileInChunks` | [static/src/shared/chunk_upload.js:40](../static/src/shared/chunk_upload.js#L40) | 47 | 1 |
| 16 | C | `describir` | [tools/openapi_pagina.py:31](../tools/openapi_pagina.py#L31) | 22 | 1 |
| 16 | C | `_leer_excel` | [wizard/pv_import_maquinas.py:89](../wizard/pv_import_maquinas.py#L89) | 22 | 1 |
| 16 | C | `_validar_filas` | [wizard/pv_import_maquinas.py:137](../wizard/pv_import_maquinas.py#L137) | 54 | 1 |
| 15 | C | `_check_clasificacion` | [models/pv_ticket.py:321](../models/pv_ticket.py#L321) | 18 | 1 |
| 15 | C | `_maquina_de_estados.avanzar` | [tests/test_propiedades.py:250](../tests/test_propiedades.py#L250) | 30 | 4 |
| 15 | C | `action_confirmar` | [wizard/pv_cerrar_ticket_wizard.py:65](../wizard/pv_cerrar_ticket_wizard.py#L65) | 57 | 1 |
| 14 | C | `reclamo_fragmento` | [controllers/api.py:511](../controllers/api.py#L511) | 33 | 3 |
| 14 | C | `_check_write_permitido` | [models/pv_ticket.py:430](../models/pv_ticket.py#L430) | 17 | 2 |
| 14 | C | `_llamadores` | [tools/documentacion.py:140](../tools/documentacion.py#L140) | 19 | 1 |
| 13 | C | `_presentar` | [models/pv_sap.py:170](../models/pv_sap.py#L170) | 18 | 2 |
| 13 | C | `get certificateTypes` | [static/src/frontend/wizards/certificado_wizard.js:74](../static/src/frontend/wizards/certificado_wizard.js#L74) | 43 | 0 |
| 13 | C | `default_get` | [wizard/pv_cerrar_ticket_wizard.py:49](../wizard/pv_cerrar_ticket_wizard.py#L49) | 15 | 2 |
| 12 | C | `reclamo_crear` | [controllers/api.py:391](../controllers/api.py#L391) | 27 | 3 |
| 12 | C | `validateStep` | [static/src/frontend/wizards/certificado_wizard.js:154](../static/src/frontend/wizards/certificado_wizard.js#L154) | 34 | 1 |
| 12 | C | `_maquina_de_estados.datos_que_exige_cada_estado` | [tests/test_propiedades.py:321](../tests/test_propiedades.py#L321) | 13 | 1 |
| 11 | C | `create` | [models/pv_certificado.py:195](../models/pv_certificado.py#L195) | 21 | 2 |

## Por archivo

| Archivo | Funciones | Líneas de código | CCN promedio | CCN máxima | Peor rango | CCN > 10 |
|---|--:|--:|--:|--:|:-:|--:|
| [controllers/api.py](../controllers/api.py) | 49 | 389 | 3.3 | 18 | C | 3 |
| [controllers/api_doc.py](../controllers/api_doc.py) | 2 | 6 | 1.0 | 1 | A | 0 |
| [controllers/api_formato.py](../controllers/api_formato.py) | 14 | 143 | 2.7 | 9 | B | 0 |
| [controllers/multimedia.py](../controllers/multimedia.py) | 8 | 148 | 5.1 | 21 | D | 1 |
| [controllers/portal.py](../controllers/portal.py) | 26 | 265 | 2.7 | 6 | B | 0 |
| [models/pv_api_clave.py](../models/pv_api_clave.py) | 8 | 64 | 3.2 | 7 | B | 0 |
| [models/pv_certificado.py](../models/pv_certificado.py) | 22 | 214 | 4.5 | 17 | C | 2 |
| [models/pv_dashboard.py](../models/pv_dashboard.py) | 5 | 36 | 1.6 | 3 | A | 0 |
| [models/pv_maquina.py](../models/pv_maquina.py) | 36 | 327 | 3.0 | 20 | C | 1 |
| [models/pv_sap.py](../models/pv_sap.py) | 12 | 81 | 4.2 | 13 | C | 1 |
| [models/pv_ticket.py](../models/pv_ticket.py) | 61 | 435 | 3.5 | 15 | C | 2 |
| [models/pv_ticket_campo_valor.py](../models/pv_ticket_campo_valor.py) | 4 | 22 | 4.5 | 8 | B | 0 |
| [models/pv_ticket_medida.py](../models/pv_ticket_medida.py) | 3 | 19 | 2.3 | 3 | A | 0 |
| [models/pv_ticket_multimedia.py](../models/pv_ticket_multimedia.py) | 21 | 187 | 3.6 | 8 | B | 0 |
| [models/res_config_settings.py](../models/res_config_settings.py) | 4 | 27 | 2.2 | 4 | A | 0 |
| [models/res_partner.py](../models/res_partner.py) | 10 | 97 | 2.1 | 9 | B | 0 |
| [static/src/backend/multimedia_chunk_uploader.js](../static/src/backend/multimedia_chunk_uploader.js) | 8 | 67 | 1.4 | 3 | A | 0 |
| [static/src/frontend/portal_posventa.js](../static/src/frontend/portal_posventa.js) | 19 | 104 | 1.7 | 8 | B | 0 |
| [static/src/frontend/wizards/certificado_wizard.js](../static/src/frontend/wizards/certificado_wizard.js) | 21 | 197 | 3.7 | 13 | C | 2 |
| [static/src/frontend/wizards/ticket_wizard.js](../static/src/frontend/wizards/ticket_wizard.js) | 46 | 370 | 2.5 | 17 | C | 1 |
| [static/src/shared/chunk_upload.js](../static/src/shared/chunk_upload.js) | 9 | 78 | 3.2 | 16 | C | 1 |
| [static/tests/tours/portal_posventa_tour.js](../static/tests/tours/portal_posventa_tour.js) | 11 | 176 | 1.0 | 1 | A | 0 |
| [tests/common.py](../tests/common.py) | 4 | 56 | 1.2 | 2 | A | 0 |
| [tests/test_api.py](../tests/test_api.py) | 19 | 108 | 1.3 | 2 | A | 0 |
| [tests/test_api_archivos_pesados.py](../tests/test_api_archivos_pesados.py) | 10 | 87 | 1.8 | 5 | A | 0 |
| [tests/test_api_certificados.py](../tests/test_api_certificados.py) | 9 | 65 | 1.6 | 3 | A | 0 |
| [tests/test_api_doc.py](../tests/test_api_doc.py) | 6 | 55 | 3.3 | 10 | B | 0 |
| [tests/test_api_lectura.py](../tests/test_api_lectura.py) | 22 | 183 | 2.0 | 5 | A | 0 |
| [tests/test_api_openapi.py](../tests/test_api_openapi.py) | 5 | 43 | 2.6 | 6 | B | 0 |
| [tests/test_api_reclamos.py](../tests/test_api_reclamos.py) | 20 | 167 | 1.6 | 3 | A | 0 |
| [tests/test_api_traslados.py](../tests/test_api_traslados.py) | 11 | 84 | 1.7 | 3 | A | 0 |
| [tests/test_documentacion.py](../tests/test_documentacion.py) | 1 | 4 | 1.0 | 1 | A | 0 |
| [tests/test_drive.py](../tests/test_drive.py) | 6 | 42 | 1.0 | 1 | A | 0 |
| [tests/test_import_maquinas.py](../tests/test_import_maquinas.py) | 6 | 89 | 1.7 | 2 | A | 0 |
| [tests/test_maquina_certificados.py](../tests/test_maquina_certificados.py) | 15 | 538 | 1.5 | 3 | A | 0 |
| [tests/test_multimedia_upload.py](../tests/test_multimedia_upload.py) | 14 | 280 | 1.2 | 3 | A | 0 |
| [tests/test_pertenencia.py](../tests/test_pertenencia.py) | 21 | 244 | 1.5 | 4 | A | 0 |
| [tests/test_portal.py](../tests/test_portal.py) | 13 | 140 | 1.1 | 2 | A | 0 |
| [tests/test_prop_api.py](../tests/test_prop_api.py) | 23 | 195 | 2.4 | 9 | B | 0 |
| [tests/test_propiedades.py](../tests/test_propiedades.py) | 26 | 291 | 3.9 | 15 | C | 2 |
| [tests/test_revision_seguridad.py](../tests/test_revision_seguridad.py) | 9 | 78 | 1.3 | 2 | A | 0 |
| [tests/test_sap.py](../tests/test_sap.py) | 14 | 125 | 1.4 | 3 | A | 0 |
| [tests/test_sap_pantallas.py](../tests/test_sap_pantallas.py) | 14 | 212 | 1.2 | 3 | A | 0 |
| [tests/test_security_access.py](../tests/test_security_access.py) | 9 | 133 | 1.3 | 2 | A | 0 |
| [tests/test_security_hardening.py](../tests/test_security_hardening.py) | 18 | 200 | 1.1 | 2 | A | 0 |
| [tests/test_subida_fragmentos.py](../tests/test_subida_fragmentos.py) | 26 | 161 | 1.2 | 4 | A | 0 |
| [tests/test_ticket_workflow.py](../tests/test_ticket_workflow.py) | 10 | 256 | 1.0 | 1 | A | 0 |
| [tests/test_transferencia.py](../tests/test_transferencia.py) | 10 | 131 | 1.6 | 3 | A | 0 |
| [tests/test_usuario_interno.py](../tests/test_usuario_interno.py) | 12 | 130 | 1.2 | 3 | A | 0 |
| [tools/complejidad.py](../tools/complejidad.py) | 11 | 100 | 4.0 | 8 | B | 0 |
| [tools/documentacion.py](../tools/documentacion.py) | 18 | 137 | 4.6 | 14 | C | 1 |
| [tools/drive.py](../tools/drive.py) | 12 | 72 | 2.8 | 5 | A | 0 |
| [tools/openapi.py](../tools/openapi.py) | 18 | 88 | 2.2 | 8 | B | 0 |
| [tools/openapi_pagina.py](../tools/openapi_pagina.py) | 8 | 123 | 7.8 | 16 | C | 1 |
| [wizard/portal_wizard.py](../wizard/portal_wizard.py) | 4 | 34 | 3.2 | 5 | A | 0 |
| [wizard/pv_adjuntar_multimedia_wizard.py](../wizard/pv_adjuntar_multimedia_wizard.py) | 3 | 43 | 4.7 | 6 | B | 0 |
| [wizard/pv_api_clave_wizard.py](../wizard/pv_api_clave_wizard.py) | 1 | 11 | 1.0 | 1 | A | 0 |
| [wizard/pv_cerrar_ticket_wizard.py](../wizard/pv_cerrar_ticket_wizard.py) | 2 | 72 | 14.0 | 15 | C | 2 |
| [wizard/pv_concesionario_usuario_wizard.py](../wizard/pv_concesionario_usuario_wizard.py) | 1 | 4 | 1.0 | 1 | A | 0 |
| [wizard/pv_import_maquinas.py](../wizard/pv_import_maquinas.py) | 11 | 168 | 6.0 | 16 | C | 2 |
| [wizard/pv_liberar_maquina_wizard.py](../wizard/pv_liberar_maquina_wizard.py) | 1 | 4 | 1.0 | 1 | A | 0 |
| [wizard/pv_sap_aviso_wizard.py](../wizard/pv_sap_aviso_wizard.py) | 2 | 34 | 3.0 | 4 | A | 0 |
| [wizard/pv_transferir_maquina_wizard.py](../wizard/pv_transferir_maquina_wizard.py) | 1 | 5 | 1.0 | 1 | A | 0 |

## Todas las funciones

Por archivo y en orden de aparición. Las funciones anónimas de JavaScript (callbacks) se miden aparte de la función que las contiene.

<details><summary><code>controllers/api.py</code> — 49 funciones, CCN máxima 18</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [63](../controllers/api.py#L63) | `paginacion` | 4 | A | 10 | 2 |
| [76](../controllers/api.py#L76) | `cuerpo` | 5 | A | 10 | 0 |
| [90](../controllers/api.py#L90) | `campo_texto` | 7 | B | 8 | 3 |
| [100](../controllers/api.py#L100) | `campo_fecha` | 4 | A | 10 | 2 |
| [113](../controllers/api.py#L113) | `campo_archivo` | 7 | B | 17 | 2 |
| [133](../controllers/api.py#L133) | `solo_campos` | 2 | A | 5 | 2 |
| [141](../controllers/api.py#L141) | `campo_entero` | 4 | A | 7 | 2 |
| [151](../controllers/api.py#L151) | `campo_numero` | 4 | A | 7 | 2 |
| [160](../controllers/api.py#L160) | `campo_si_no` | 2 | A | 5 | 2 |
| [167](../controllers/api.py#L167) | `parametro_entero` | 3 | A | 8 | 2 |
| [178](../controllers/api.py#L178) | `respuesta` | 1 | A | 2 | 3 |
| [182](../controllers/api.py#L182) | `respuesta_lista` | 1 | A | 2 | 4 |
| [186](../controllers/api.py#L186) | `endpoint` | 1 | A | 4 | 1 |
| [192](../controllers/api.py#L192) | `endpoint.envoltura` | 5 | A | 13 | 3 |
| [210](../controllers/api.py#L210) | `_concesionario` | 1 | A | 2 | 1 |
| [214](../controllers/api.py#L214) | `_error` | 1 | A | 3 | 4 |
| [220](../controllers/api.py#L220) | `concesionario` | 3 | A | 9 | 2 |
| [232](../controllers/api.py#L232) | `_buscar` | 2 | A | 5 | 3 |
| [238](../controllers/api.py#L238) | `_maquina` | 1 | A | 2 | 2 |
| [241](../controllers/api.py#L241) | `_reclamo` | 1 | A | 2 | 2 |
| [244](../controllers/api.py#L244) | `_lista` | 2 | A | 5 | 6 |
| [250](../controllers/api.py#L250) | `_filtro` | 3 | A | 8 | 5 |
| [262](../controllers/api.py#L262) | `maquinas` | 2 | A | 5 | 2 |
| [271](../controllers/api.py#L271) | `maquina` | 1 | A | 2 | 3 |
| [276](../controllers/api.py#L276) | `certificado_cargar` | 3 | A | 17 | 3 |
| [298](../controllers/api.py#L298) | `certificados` | 2 | A | 7 | 2 |
| [309](../controllers/api.py#L309) | `certificado` | 1 | A | 2 | 3 |
| [314](../controllers/api.py#L314) | `certificado_archivo` | 1 | A | 4 | 3 |
| [320](../controllers/api.py#L320) | `_catalogo` | 3 | A | 5 | 4 |
| [327](../controllers/api.py#L327) | `_valores_reclamo` | 7 | B | 13 | 2 |
| [342](../controllers/api.py#L342) | `_campos_adicionales` | 18 | C | 26 | 4 |
| [371](../controllers/api.py#L371) | `_adjuntar` | 2 | A | 6 | 3 |
| [379](../controllers/api.py#L379) | `_idempotencia` | 5 | A | 7 | 1 |
| [391](../controllers/api.py#L391) | `reclamo_crear` | 12 | C | 27 | 3 |
| [424](../controllers/api.py#L424) | `reclamo_modificar` | 3 | A | 10 | 3 |
| [438](../controllers/api.py#L438) | `reclamo_adjuntar` | 1 | A | 3 | 3 |
| [446](../controllers/api.py#L446) | `concesionarios` | 2 | A | 4 | 2 |
| [455](../controllers/api.py#L455) | `provincias` | 2 | A | 3 | 2 |
| [461](../controllers/api.py#L461) | `traslado_proponer` | 4 | A | 9 | 3 |
| [474](../controllers/api.py#L474) | `traslado_resolver` | 3 | A | 10 | 4 |
| [488](../controllers/api.py#L488) | `liberacion_solicitar` | 2 | A | 6 | 3 |
| [499](../controllers/api.py#L499) | `limites` | 1 | A | 8 | 2 |
| [511](../controllers/api.py#L511) | `reclamo_fragmento` | 14 | C | 33 | 3 |
| [550](../controllers/api.py#L550) | `reclamo_enviar` | 1 | A | 4 | 3 |
| [558](../controllers/api.py#L558) | `reclamo_mensaje` | 1 | A | 7 | 3 |
| [569](../controllers/api.py#L569) | `reclamos` | 3 | A | 7 | 2 |
| [580](../controllers/api.py#L580) | `reclamo` | 1 | A | 2 | 3 |
| [585](../controllers/api.py#L585) | `reclamo_archivo` | 2 | A | 6 | 4 |
| [595](../controllers/api.py#L595) | `catalogos` | 3 | A | 12 | 2 |

</details>

<details><summary><code>controllers/api_doc.py</code> — 2 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [20](../controllers/api_doc.py#L20) | `doc` | 1 | A | 4 | 2 |
| [26](../controllers/api_doc.py#L26) | `especificacion` | 1 | A | 2 | 2 |

</details>

<details><summary><code>controllers/api_formato.py</code> — 14 funciones, CCN máxima 9</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [19](../controllers/api_formato.py#L19) | `fecha` | 2 | A | 2 | 1 |
| [24](../controllers/api_formato.py#L24) | `fecha_hora` | 2 | A | 2 | 1 |
| [29](../controllers/api_formato.py#L29) | `texto` | 2 | A | 2 | 1 |
| [33](../controllers/api_formato.py#L33) | `codigo_nombre` | 2 | A | 2 | 1 |
| [39](../controllers/api_formato.py#L39) | `maquina` | 2 | A | 24 | 1 |
| [65](../controllers/api_formato.py#L65) | `maquina_detalle` | 6 | B | 21 | 1 |
| [89](../controllers/api_formato.py#L89) | `certificado` | 1 | A | 14 | 1 |
| [107](../controllers/api_formato.py#L107) | `reclamo` | 1 | A | 10 | 1 |
| [119](../controllers/api_formato.py#L119) | `reclamo_detalle` | 9 | B | 36 | 1 |
| [157](../controllers/api_formato.py#L157) | `archivo_reclamo` | 1 | A | 3 | 2 |
| [162](../controllers/api_formato.py#L162) | `archivo_pesado` | 1 | A | 3 | 1 |
| [168](../controllers/api_formato.py#L168) | `medida` | 1 | A | 9 | 1 |
| [180](../controllers/api_formato.py#L180) | `campo_adicional` | 4 | A | 8 | 1 |
| [190](../controllers/api_formato.py#L190) | `sistema` | 4 | A | 7 | 1 |

</details>

<details><summary><code>controllers/multimedia.py</code> — 8 funciones, CCN máxima 21</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [15](../controllers/multimedia.py#L15) | `_sanitize_filename` | 2 | A | 4 | 1 |
| [22](../controllers/multimedia.py#L22) | `_error` | 1 | A | 2 | 2 |
| [29](../controllers/multimedia.py#L29) | `__init__` | 1 | A | 4 | 3 |
| [35](../controllers/multimedia.py#L35) | `recibir_fragmento` | 21 | D | 67 | 7 |
| [136](../controllers/multimedia.py#L136) | `_guardar_como_adjunto` | 1 | A | 26 | 5 |
| [172](../controllers/multimedia.py#L172) | `upload_chunk` | 5 | A | 24 | 2 |
| [188](../controllers/multimedia.py#L188) | `upload_chunk.guardar` | 6 | B | 8 | 1 |
| [209](../controllers/multimedia.py#L209) | `upload_status` | 4 | A | 13 | 2 |

</details>

<details><summary><code>controllers/portal.py</code> — 26 funciones, CCN máxima 6</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [29](../controllers/portal.py#L29) | `_pv_concesionario` | 1 | A | 2 | 1 |
| [32](../controllers/portal.py#L32) | `_pv_flash` | 1 | A | 2 | 3 |
| [35](../controllers/portal.py#L35) | `_pv_render` | 2 | A | 10 | 3 |
| [46](../controllers/portal.py#L46) | `_pv_get` | 2 | A | 6 | 3 |
| [54](../controllers/portal.py#L54) | `_pv_accion` | 3 | A | 8 | 4 |
| [65](../controllers/portal.py#L65) | `_prepare_home_portal_values` | 4 | A | 9 | 2 |
| [77](../controllers/portal.py#L77) | `portal_posventa_home` | 4 | A | 20 | 2 |
| [101](../controllers/portal.py#L101) | `portal_posventa_maquinas` | 5 | A | 25 | 5 |
| [128](../controllers/portal.py#L128) | `portal_posventa_maquina` | 4 | A | 14 | 3 |
| [145](../controllers/portal.py#L145) | `portal_posventa_solicitar_liberacion` | 1 | A | 5 | 4 |
| [153](../controllers/portal.py#L153) | `portal_posventa_trasladar` | 1 | A | 6 | 6 |
| [157](../controllers/portal.py#L157) | `portal_posventa_trasladar.iniciar` | 2 | A | 6 | 0 |
| [168](../controllers/portal.py#L168) | `portal_posventa_transferencia` | 3 | A | 12 | 4 |
| [183](../controllers/portal.py#L183) | `portal_posventa_ticket_nuevo` | 2 | A | 9 | 3 |
| [194](../controllers/portal.py#L194) | `portal_posventa_certificado_nuevo` | 2 | A | 9 | 3 |
| [207](../controllers/portal.py#L207) | `portal_posventa_certificados` | 2 | A | 17 | 6 |
| [228](../controllers/portal.py#L228) | `portal_posventa_tickets` | 4 | A | 21 | 5 |
| [251](../controllers/portal.py#L251) | `portal_posventa_ticket` | 2 | A | 15 | 3 |
| [269](../controllers/portal.py#L269) | `portal_posventa_ticket_enviar` | 1 | A | 4 | 3 |
| [276](../controllers/portal.py#L276) | `_pv_fecha` | 3 | A | 5 | 2 |
| [283](../controllers/portal.py#L283) | `portal_posventa_pedidos` | 6 | B | 19 | 5 |
| [303](../controllers/portal.py#L303) | `_pv_documento_sap` | 5 | A | 13 | 5 |
| [319](../controllers/portal.py#L319) | `portal_posventa_pedido` | 1 | A | 4 | 3 |
| [320](../controllers/portal.py#L320) | `portal_posventa_pedido.valores` | 3 | A | 5 | 1 |
| [329](../controllers/portal.py#L329) | `portal_posventa_remito` | 1 | A | 4 | 3 |
| [335](../controllers/portal.py#L335) | `portal_posventa_orden` | 6 | B | 15 | 3 |

</details>

<details><summary><code>models/pv_api_clave.py</code> — 8 funciones, CCN máxima 7</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [27](../models/pv_api_clave.py#L27) | `error_api` | 1 | A | 2 | 3 |
| [48](../models/pv_api_clave.py#L48) | `_compute_vencida` | 3 | A | 4 | 1 |
| [53](../models/pv_api_clave.py#L53) | `_check_pv_admin` | 3 | A | 3 | 1 |
| [58](../models/pv_api_clave.py#L58) | `_generar` | 7 | B | 22 | 5 |
| [82](../models/pv_api_clave.py#L82) | `action_revocar` | 1 | A | 3 | 1 |
| [86](../models/pv_api_clave.py#L86) | `unlink` | 3 | A | 8 | 1 |
| [97](../models/pv_api_clave.py#L97) | `_autenticar` | 4 | A | 9 | 2 |
| [114](../models/pv_api_clave.py#L114) | `_auth_method_posventa_api` | 4 | A | 13 | 1 |

</details>

<details><summary><code>models/pv_certificado.py</code> — 22 funciones, CCN máxima 17</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [85](../models/pv_certificado.py#L85) | `_get_param_dias` | 2 | A | 6 | 2 |
| [93](../models/pv_certificado.py#L93) | `_get_plazo_nominal_carga` | 5 | A | 5 | 3 |
| [100](../models/pv_certificado.py#L100) | `_get_vencimiento_reclamos` | 3 | A | 4 | 1 |
| [105](../models/pv_certificado.py#L105) | `_get_fecha_carga` | 2 | A | 2 | 1 |
| [110](../models/pv_certificado.py#L110) | `_compute_fechas` | 3 | A | 6 | 1 |
| [118](../models/pv_certificado.py#L118) | `_compute_dias_para_vencer` | 3 | A | 4 | 1 |
| [124](../models/pv_certificado.py#L124) | `_compute_ticket_count` | 2 | A | 3 | 1 |
| [129](../models/pv_certificado.py#L129) | `_compute_name` | 3 | A | 3 | 1 |
| [133](../models/pv_certificado.py#L133) | `_respalda_reclamos` | 2 | A | 3 | 1 |
| [138](../models/pv_certificado.py#L138) | `_es_vigente_para_reclamos` | 4 | A | 4 | 1 |
| [144](../models/pv_certificado.py#L144) | `_otros_de_la_maquina` | 1 | A | 8 | 3 |
| [154](../models/pv_certificado.py#L154) | `_check_secuencia` | 17 | C | 23 | 1 |
| [181](../models/pv_certificado.py#L181) | `_check_fecha_no_futura` | 3 | A | 3 | 1 |
| [186](../models/pv_certificado.py#L186) | `_check_archivo` | 5 | A | 6 | 1 |
| [195](../models/pv_certificado.py#L195) | `create` | 11 | C | 21 | 2 |
| [218](../models/pv_certificado.py#L218) | `write` | 6 | B | 8 | 2 |
| [227](../models/pv_certificado.py#L227) | `_actualizar_estado_maquina` | 5 | A | 11 | 1 |
| [242](../models/pv_certificado.py#L242) | `_archive_expired_certificates` | 2 | A | 12 | 1 |
| [257](../models/pv_certificado.py#L257) | `_notify_upcoming_certificate_expiration` | 3 | A | 27 | 1 |
| [287](../models/pv_certificado.py#L287) | `_get_portal_values` | 9 | B | 27 | 1 |
| [317](../models/pv_certificado.py#L317) | `get_portal_list_data` | 7 | B | 18 | 4 |
| [337](../models/pv_certificado.py#L337) | `action_view_tickets` | 1 | A | 10 | 1 |

</details>

<details><summary><code>models/pv_dashboard.py</code> — 5 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [24](../models/pv_dashboard.py#L24) | `_compute_counts` | 3 | A | 5 | 1 |
| [30](../models/pv_dashboard.py#L30) | `_compute_averages` | 2 | A | 4 | 1 |
| [35](../models/pv_dashboard.py#L35) | `action_view_tickets` | 1 | A | 10 | 1 |
| [47](../models/pv_dashboard.py#L47) | `action_view_metrics` | 1 | A | 8 | 1 |
| [57](../models/pv_dashboard.py#L57) | `action_open_dashboard` | 1 | A | 9 | 1 |

</details>

<details><summary><code>models/pv_maquina.py</code> — 36 funciones, CCN máxima 20</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [103](../models/pv_maquina.py#L103) | `_compute_garantia_vence` | 4 | A | 4 | 1 |
| [109](../models/pv_maquina.py#L109) | `_compute_name` | 3 | A | 3 | 1 |
| [114](../models/pv_maquina.py#L114) | `_compute_tiene_certificados` | 2 | A | 9 | 1 |
| [125](../models/pv_maquina.py#L125) | `_compute_certificado_count` | 2 | A | 3 | 1 |
| [130](../models/pv_maquina.py#L130) | `_compute_ticket_count` | 2 | A | 3 | 1 |
| [134](../models/pv_maquina.py#L134) | `_compute_es_concesionario_destino` | 3 | A | 4 | 1 |
| [139](../models/pv_maquina.py#L139) | `_compute_is_pv_admin` | 1 | A | 2 | 1 |
| [142](../models/pv_maquina.py#L142) | `write` | 4 | A | 6 | 2 |
| [150](../models/pv_maquina.py#L150) | `_is_pv_admin_user` | 2 | A | 2 | 1 |
| [153](../models/pv_maquina.py#L153) | `_check_pv_admin` | 2 | A | 3 | 1 |
| [157](../models/pv_maquina.py#L157) | `_check_es_del_concesionario` | 4 | A | 5 | 3 |
| [165](../models/pv_maquina.py#L165) | `_get_certificados_vigentes` | 2 | A | 2 | 1 |
| [168](../models/pv_maquina.py#L168) | `_get_certificados_para_reclamo` | 1 | A | 2 | 1 |
| [172](../models/pv_maquina.py#L172) | `_get_proximo_certificado_info` | 8 | B | 23 | 1 |
| [197](../models/pv_maquina.py#L197) | `get_portal_detail_data` | 20 | C | 39 | 1 |
| [238](../models/pv_maquina.py#L238) | `action_view_certificados` | 1 | A | 10 | 1 |
| [249](../models/pv_maquina.py#L249) | `action_view_tickets` | 1 | A | 10 | 1 |
| [261](../models/pv_maquina.py#L261) | `action_solicitar_liberacion` | 5 | A | 26 | 2 |
| [290](../models/pv_maquina.py#L290) | `action_aprobar_liberacion` | 2 | A | 6 | 1 |
| [297](../models/pv_maquina.py#L297) | `action_rechazar_liberacion` | 2 | A | 7 | 1 |
| [305](../models/pv_maquina.py#L305) | `action_liberar_maquina` | 4 | A | 8 | 2 |
| [315](../models/pv_maquina.py#L315) | `action_abrir_wizard_liberacion` | 2 | A | 11 | 1 |
| [327](../models/pv_maquina.py#L327) | `_check_liberacion_solicitada` | 2 | A | 3 | 1 |
| [331](../models/pv_maquina.py#L331) | `_limpiar_solicitud_liberacion` | 1 | A | 7 | 1 |
| [339](../models/pv_maquina.py#L339) | `_descartar_borradores` | 2 | A | 10 | 1 |
| [355](../models/pv_maquina.py#L355) | `_liberar` | 3 | A | 18 | 2 |
| [377](../models/pv_maquina.py#L377) | `get_transfer_catalog_data` | 1 | A | 6 | 1 |
| [386](../models/pv_maquina.py#L386) | `action_abrir_wizard_transferencia` | 1 | A | 12 | 1 |
| [399](../models/pv_maquina.py#L399) | `action_iniciar_transferencia_portal` | 3 | A | 7 | 4 |
| [407](../models/pv_maquina.py#L407) | `_iniciar_transferencia` | 9 | B | 25 | 4 |
| [435](../models/pv_maquina.py#L435) | `action_aceptar_transferencia` | 1 | A | 21 | 1 |
| [458](../models/pv_maquina.py#L458) | `action_rechazar_transferencia` | 1 | A | 8 | 1 |
| [467](../models/pv_maquina.py#L467) | `action_cancelar_transferencia` | 2 | A | 10 | 1 |
| [479](../models/pv_maquina.py#L479) | `_check_transferencia_pendiente` | 2 | A | 4 | 2 |
| [484](../models/pv_maquina.py#L484) | `_revertir_transferencia` | 3 | A | 6 | 1 |
| [492](../models/pv_maquina.py#L492) | `_limpiar_transferencia` | 1 | A | 2 | 1 |

</details>

<details><summary><code>models/pv_sap.py</code> — 12 funciones, CCN máxima 13</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [38](../models/pv_sap.py#L38) | `_pruebas_de_conexion` | 1 | A | 2 | 1 |
| [57](../models/pv_sap.py#L57) | `_concesionario_de_la_consulta` | 8 | B | 13 | 2 |
| [77](../models/pv_sap.py#L77) | `_consultar` | 3 | A | 7 | 5 |
| [91](../models/pv_sap.py#L91) | `_numero` | 4 | A | 5 | 3 |
| [99](../models/pv_sap.py#L99) | `_rango` | 5 | A | 8 | 3 |
| [111](../models/pv_sap.py#L111) | `_buscar_pedidos` | 2 | A | 3 | 5 |
| [117](../models/pv_sap.py#L117) | `_leer_pedido` | 2 | A | 4 | 3 |
| [127](../models/pv_sap.py#L127) | `_leer_remito` | 2 | A | 4 | 3 |
| [134](../models/pv_sap.py#L134) | `_buscar_avisos` | 9 | B | 11 | 5 |
| [154](../models/pv_sap.py#L154) | `_leer_componentes` | 1 | A | 2 | 3 |
| [159](../models/pv_sap.py#L159) | `_leer_piezas_a_devolver` | 1 | A | 4 | 3 |
| [170](../models/pv_sap.py#L170) | `_presentar` | 13 | C | 18 | 2 |

</details>

<details><summary><code>models/pv_ticket.py</code> — 61 funciones, CCN máxima 15</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [67](../models/pv_ticket.py#L67) | `_campos_cargados` | 3 | A | 3 | 2 |
| [69](../models/pv_ticket.py#L69) | `_campos_cargados.cargado` | 7 | B | 7 | 1 |
| [79](../models/pv_ticket.py#L79) | `_horas_entre` | 3 | A | 2 | 2 |
| [234](../models/pv_ticket.py#L234) | `_compute_access_url` | 2 | A | 4 | 1 |
| [239](../models/pv_ticket.py#L239) | `_compute_storage_mode` | 1 | A | 2 | 1 |
| [243](../models/pv_ticket.py#L243) | `_group_expand_estados` | 2 | A | 2 | 3 |
| [248](../models/pv_ticket.py#L248) | `_compute_multimedia_count` | 2 | A | 3 | 1 |
| [253](../models/pv_ticket.py#L253) | `_compute_medida_count` | 2 | A | 4 | 1 |
| [259](../models/pv_ticket.py#L259) | `_compute_kpis` | 2 | A | 5 | 1 |
| [266](../models/pv_ticket.py#L266) | `_get_kpis_promedio` | 1 | A | 7 | 2 |
| [268](../models/pv_ticket.py#L268) | `_get_kpis_promedio.promedio` | 2 | A | 4 | 3 |
| [280](../models/pv_ticket.py#L280) | `_compute_garantia_vigente` | 4 | A | 5 | 1 |
| [287](../models/pv_ticket.py#L287) | `_compute_tipo_ticket` | 3 | A | 3 | 1 |
| [293](../models/pv_ticket.py#L293) | `_compute_certificado_id` | 7 | B | 7 | 1 |
| [304](../models/pv_ticket.py#L304) | `_check_certificado_de_la_maquina` | 4 | A | 7 | 1 |
| [313](../models/pv_ticket.py#L313) | `_check_rechazo_tags_aplica_a` | 6 | B | 6 | 1 |
| [321](../models/pv_ticket.py#L321) | `_check_clasificacion` | 15 | C | 18 | 1 |
| [341](../models/pv_ticket.py#L341) | `_check_multimedia_url` | 4 | A | 4 | 1 |
| [348](../models/pv_ticket.py#L348) | `_check_campos_extra_obligatorios` | 4 | A | 4 | 1 |
| [354](../models/pv_ticket.py#L354) | `_check_maquina_admite_tickets` | 4 | A | 6 | 1 |
| [363](../models/pv_ticket.py#L363) | `_check_responsable_coherence` | 4 | A | 4 | 1 |
| [368](../models/pv_ticket.py#L368) | `_check_certificado_vigente` | 5 | A | 5 | 1 |
| [379](../models/pv_ticket.py#L379) | `_atraso_de_carga` | 2 | A | 5 | 1 |
| [388](../models/pv_ticket.py#L388) | `create` | 10 | B | 16 | 2 |
| [405](../models/pv_ticket.py#L405) | `write` | 5 | A | 7 | 2 |
| [415](../models/pv_ticket.py#L415) | `_check_valores_concesionario` | 4 | A | 7 | 2 |
| [430](../models/pv_ticket.py#L430) | `_check_write_permitido` | 14 | C | 17 | 2 |
| [451](../models/pv_ticket.py#L451) | `_onchange_sistema_id` | 1 | A | 3 | 1 |
| [456](../models/pv_ticket.py#L456) | `_onchange_problema_id` | 2 | A | 3 | 1 |
| [461](../models/pv_ticket.py#L461) | `_onchange_problema_no_listado` | 2 | A | 3 | 1 |
| [466](../models/pv_ticket.py#L466) | `_onchange_subsistema_id` | 2 | A | 5 | 1 |
| [474](../models/pv_ticket.py#L474) | `_check_pv_group` | 3 | A | 3 | 3 |
| [478](../models/pv_ticket.py#L478) | `_check_staff` | 1 | A | 2 | 1 |
| [481](../models/pv_ticket.py#L481) | `_check_admin` | 1 | A | 2 | 1 |
| [484](../models/pv_ticket.py#L484) | `_check_estado` | 3 | A | 3 | 3 |
| [489](../models/pv_ticket.py#L489) | `_write_estado` | 1 | A | 2 | 2 |
| [493](../models/pv_ticket.py#L493) | `_tiene_multimedia` | 3 | A | 4 | 1 |
| [498](../models/pv_ticket.py#L498) | `action_enviar_ticket` | 8 | B | 19 | 1 |
| [519](../models/pv_ticket.py#L519) | `action_tomar_ticket` | 3 | A | 10 | 1 |
| [531](../models/pv_ticket.py#L531) | `action_aceptar_ticket` | 3 | A | 9 | 1 |
| [542](../models/pv_ticket.py#L542) | `action_buscar_aviso_sap` | 1 | A | 12 | 1 |
| [556](../models/pv_ticket.py#L556) | `action_enviar_datos_sap` | 3 | A | 10 | 1 |
| [568](../models/pv_ticket.py#L568) | `_piezas_a_devolver` | 4 | A | 8 | 1 |
| [582](../models/pv_ticket.py#L582) | `_tiene_datos_sap` | 3 | A | 3 | 1 |
| [586](../models/pv_ticket.py#L586) | `action_rechazar_ticket` | 3 | A | 25 | 1 |
| [614](../models/pv_ticket.py#L614) | `action_cerrar_ticket` | 3 | A | 16 | 1 |
| [632](../models/pv_ticket.py#L632) | `_cerrar` | 1 | A | 4 | 2 |
| [638](../models/pv_ticket.py#L638) | `_cerrar_por_liberacion` | 2 | A | 13 | 2 |
| [660](../models/pv_ticket.py#L660) | `_retroceder` | 4 | A | 8 | 4 |
| [669](../models/pv_ticket.py#L669) | `action_back_to_borrador` | 1 | A | 3 | 1 |
| [673](../models/pv_ticket.py#L673) | `action_back_to_abierto` | 1 | A | 4 | 1 |
| [678](../models/pv_ticket.py#L678) | `action_back_to_en_proceso` | 1 | A | 4 | 1 |
| [683](../models/pv_ticket.py#L683) | `action_back_to_aceptado` | 1 | A | 4 | 1 |
| [689](../models/pv_ticket.py#L689) | `_send_notification_to_staff` | 2 | A | 6 | 1 |
| [696](../models/pv_ticket.py#L696) | `_message_get_default_recipients` | 3 | A | 6 | 3 |
| [704](../models/pv_ticket.py#L704) | `_adjuntos_del_concesionario` | 2 | A | 11 | 1 |
| [725](../models/pv_ticket.py#L725) | `portal_adjuntar_archivo` | 5 | A | 14 | 4 |
| [742](../models/pv_ticket.py#L742) | `get_wizard_catalog_data` | 8 | B | 20 | 3 |
| [765](../models/pv_ticket.py#L765) | `action_view_medidas` | 1 | A | 10 | 1 |
| [776](../models/pv_ticket.py#L776) | `action_abrir_carpeta_drive` | 9 | B | 12 | 1 |
| [790](../models/pv_ticket.py#L790) | `action_adjuntar_multimedia` | 1 | A | 10 | 1 |

</details>

<details><summary><code>models/pv_ticket_campo_valor.py</code> — 4 funciones, CCN máxima 8</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [46](../models/pv_ticket_campo_valor.py#L46) | `_check_valor_es_una_opcion` | 8 | B | 8 | 1 |
| [57](../models/pv_ticket_campo_valor.py#L57) | `create` | 3 | A | 4 | 2 |
| [67](../models/pv_ticket_campo_valor.py#L67) | `write` | 2 | A | 4 | 2 |
| [77](../models/pv_ticket_campo_valor.py#L77) | `_check_ticket_editable` | 5 | A | 6 | 2 |

</details>

<details><summary><code>models/pv_ticket_medida.py</code> — 3 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [94](../models/pv_ticket_medida.py#L94) | `action_completar` | 2 | A | 6 | 1 |
| [101](../models/pv_ticket_medida.py#L101) | `action_en_curso` | 2 | A | 3 | 1 |
| [106](../models/pv_ticket_medida.py#L106) | `_cron_check_vencimientos` | 3 | A | 10 | 1 |

</details>

<details><summary><code>models/pv_ticket_multimedia.py</code> — 21 funciones, CCN máxima 8</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [48](../models/pv_ticket_multimedia.py#L48) | `get_staging_root` | 1 | A | 4 | 0 |
| [76](../models/pv_ticket_multimedia.py#L76) | `_compute_file_size_display` | 4 | A | 6 | 1 |
| [84](../models/pv_ticket_multimedia.py#L84) | `_compute_is_video` | 5 | A | 3 | 1 |
| [90](../models/pv_ticket_multimedia.py#L90) | `_get_param` | 1 | A | 2 | 3 |
| [94](../models/pv_ticket_multimedia.py#L94) | `_get_storage_mode` | 2 | A | 3 | 1 |
| [99](../models/pv_ticket_multimedia.py#L99) | `get_upload_config` | 1 | A | 7 | 1 |
| [109](../models/pv_ticket_multimedia.py#L109) | `_get_chunk_size_bytes` | 1 | A | 2 | 1 |
| [113](../models/pv_ticket_multimedia.py#L113) | `_get_max_upload_bytes` | 2 | A | 5 | 1 |
| [120](../models/pv_ticket_multimedia.py#L120) | `action_abrir_drive` | 3 | A | 6 | 1 |
| [127](../models/pv_ticket_multimedia.py#L127) | `action_reintentar_sync` | 5 | A | 11 | 1 |
| [141](../models/pv_ticket_multimedia.py#L141) | `_encolar_sync` | 1 | A | 8 | 1 |
| [152](../models/pv_ticket_multimedia.py#L152) | `_cron_sync_pending` | 6 | B | 29 | 1 |
| [185](../models/pv_ticket_multimedia.py#L185) | `_carpeta_drive` | 3 | A | 4 | 1 |
| [191](../models/pv_ticket_multimedia.py#L191) | `_staging_existe` | 2 | A | 2 | 1 |
| [194](../models/pv_ticket_multimedia.py#L194) | `_esta_en_drive` | 1 | A | 2 | 2 |
| [198](../models/pv_ticket_multimedia.py#L198) | `_get_mimetype` | 7 | B | 5 | 1 |
| [204](../models/pv_ticket_multimedia.py#L204) | `_sync_to_drive` | 6 | B | 29 | 2 |
| [240](../models/pv_ticket_multimedia.py#L240) | `_publicar_en_ticket` | 8 | B | 23 | 3 |
| [266](../models/pv_ticket_multimedia.py#L266) | `_borrar_staging` | 5 | A | 10 | 1 |
| [277](../models/pv_ticket_multimedia.py#L277) | `_registrar_error_sync` | 6 | B | 18 | 2 |
| [298](../models/pv_ticket_multimedia.py#L298) | `_cleanup_staging` | 6 | B | 8 | 1 |

</details>

<details><summary><code>models/res_config_settings.py</code> — 4 funciones, CCN máxima 4</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [74](../models/res_config_settings.py#L74) | `_compute_pv_drive_cuenta` | 2 | A | 3 | 1 |
| [78](../models/res_config_settings.py#L78) | `_compute_pv_drive_en_espera` | 1 | A | 3 | 1 |
| [82](../models/res_config_settings.py#L82) | `set_values` | 4 | A | 7 | 1 |
| [90](../models/res_config_settings.py#L90) | `action_pv_probar_drive` | 2 | A | 14 | 1 |

</details>

<details><summary><code>models/res_partner.py</code> — 10 funciones, CCN máxima 9</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [29](../models/res_partner.py#L29) | `_pv_concesionario_del_usuario` | 3 | A | 5 | 2 |
| [43](../models/res_partner.py#L43) | `_pv_opera` | 1 | A | 3 | 2 |
| [50](../models/res_partner.py#L50) | `_compute_pv_counts` | 2 | A | 8 | 1 |
| [60](../models/res_partner.py#L60) | `_get_portal_resumen` | 1 | A | 13 | 1 |
| [75](../models/res_partner.py#L75) | `action_pv_gestionar_acceso_portal` | 1 | A | 4 | 1 |
| [81](../models/res_partner.py#L81) | `action_pv_sumar_usuario_interno` | 1 | A | 10 | 1 |
| [93](../models/res_partner.py#L93) | `_pv_agregar_usuario_interno` | 9 | B | 25 | 2 |
| [131](../models/res_partner.py#L131) | `action_pv_generar_clave_api` | 1 | A | 10 | 1 |
| [143](../models/res_partner.py#L143) | `action_pv_view_maquinas` | 1 | A | 10 | 1 |
| [155](../models/res_partner.py#L155) | `action_pv_view_tickets` | 1 | A | 9 | 1 |

</details>

<details><summary><code>static/src/backend/multimedia_chunk_uploader.js</code> — 8 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [14](../static/src/backend/multimedia_chunk_uploader.js#L14) | `setup` | 1 | A | 15 | 0 |
| [27](../static/src/backend/multimedia_chunk_uploader.js#L27) | `(anónima)` | 1 | A | 3 | 0 |
| [32](../static/src/backend/multimedia_chunk_uploader.js#L32) | `get ticketId` | 1 | A | 3 | 0 |
| [36](../static/src/backend/multimedia_chunk_uploader.js#L36) | `triggerFileSelect` | 1 | A | 3 | 0 |
| [40](../static/src/backend/multimedia_chunk_uploader.js#L40) | `onFileSelected` | 3 | A | 17 | 1 |
| [58](../static/src/backend/multimedia_chunk_uploader.js#L58) | `startUpload` | 2 | A | 21 | 0 |
| [68](../static/src/backend/multimedia_chunk_uploader.js#L68) | `onProgress` | 1 | A | 1 | 2 |
| [80](../static/src/backend/multimedia_chunk_uploader.js#L80) | `onFinish` | 1 | A | 4 | 0 |

</details>

<details><summary><code>static/src/frontend/portal_posventa.js</code> — 19 funciones, CCN máxima 8</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [14](../static/src/frontend/portal_posventa.js#L14) | `useMaquinaDetail` | 1 | A | 6 | 1 |
| [17](../static/src/frontend/portal_posventa.js#L17) | `(anónima)` | 4 | A | 7 | 0 |
| [32](../static/src/frontend/portal_posventa.js#L32) | `setup` | 1 | A | 3 | 0 |
| [36](../static/src/frontend/portal_posventa.js#L36) | `get maquinaUrl` | 1 | A | 3 | 0 |
| [40](../static/src/frontend/portal_posventa.js#L40) | `onClose` | 1 | A | 3 | 0 |
| [44](../static/src/frontend/portal_posventa.js#L44) | `onSuccess` | 1 | A | 3 | 1 |
| [54](../static/src/frontend/portal_posventa.js#L54) | `setup` | 1 | A | 3 | 0 |
| [58](../static/src/frontend/portal_posventa.js#L58) | `get maquinaUrl` | 1 | A | 3 | 0 |
| [62](../static/src/frontend/portal_posventa.js#L62) | `onClose` | 1 | A | 3 | 0 |
| [66](../static/src/frontend/portal_posventa.js#L66) | `onSuccess` | 1 | A | 3 | 0 |
| [76](../static/src/frontend/portal_posventa.js#L76) | `setup` | 1 | A | 6 | 0 |
| [80](../static/src/frontend/portal_posventa.js#L80) | `(anónima)` | 1 | A | 3 | 0 |
| [85](../static/src/frontend/portal_posventa.js#L85) | `onFilesChange` | 4 | A | 12 | 1 |
| [98](../static/src/frontend/portal_posventa.js#L98) | `removeFile` | 1 | A | 3 | 1 |
| [102](../static/src/frontend/portal_posventa.js#L102) | `upload` | 8 | B | 30 | 0 |
| [118](../static/src/frontend/portal_posventa.js#L118) | `onProgress` | 1 | A | 3 | 2 |
| [147](../static/src/frontend/portal_posventa.js#L147) | `onClick` | 1 | A | 8 | 0 |
| [151](../static/src/frontend/portal_posventa.js#L151) | `confirm` | 1 | A | 1 | 0 |
| [152](../static/src/frontend/portal_posventa.js#L152) | `cancel` | 1 | A | 1 | 0 |

</details>

<details><summary><code>static/src/frontend/wizards/certificado_wizard.js</code> — 21 funciones, CCN máxima 13</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [16](../static/src/frontend/wizards/certificado_wizard.js#L16) | `setup` | 10 | B | 26 | 0 |
| [24](../static/src/frontend/wizards/certificado_wizard.js#L24) | `(anónima)` | 3 | A | 1 | 1 |
| [47](../static/src/frontend/wizards/certificado_wizard.js#L47) | `get fechaMax` | 1 | A | 3 | 0 |
| [51](../static/src/frontend/wizards/certificado_wizard.js#L51) | `get fechaMin` | 2 | A | 3 | 0 |
| [55](../static/src/frontend/wizards/certificado_wizard.js#L55) | `get showFeuWarning` | 4 | A | 8 | 0 |
| [60](../static/src/frontend/wizards/certificado_wizard.js#L60) | `(anónima)` | 3 | A | 1 | 1 |
| [65](../static/src/frontend/wizards/certificado_wizard.js#L65) | `get stepLabels` | 1 | A | 7 | 0 |
| [74](../static/src/frontend/wizards/certificado_wizard.js#L74) | `get certificateTypes` | 13 | C | 43 | 0 |
| [77](../static/src/frontend/wizards/certificado_wizard.js#L77) | `(anónima)` | 2 | A | 1 | 1 |
| [78](../static/src/frontend/wizards/certificado_wizard.js#L78) | `(anónima)` | 1 | A | 1 | 1 |
| [80](../static/src/frontend/wizards/certificado_wizard.js#L80) | `(anónima)` | 3 | A | 1 | 1 |
| [95](../static/src/frontend/wizards/certificado_wizard.js#L95) | `_t` | 2 | A | 5 | 0 |
| [107](../static/src/frontend/wizards/certificado_wizard.js#L107) | `_t` | 3 | A | 5 | 0 |
| [127](../static/src/frontend/wizards/certificado_wizard.js#L127) | `onFileChange` | 3 | A | 17 | 1 |
| [133](../static/src/frontend/wizards/certificado_wizard.js#L133) | `(anónima)` | 1 | A | 1 | 1 |
| [144](../static/src/frontend/wizards/certificado_wizard.js#L144) | `reader.onload` | 2 | A | 6 | 0 |
| [154](../static/src/frontend/wizards/certificado_wizard.js#L154) | `validateStep` | 12 | C | 34 | 1 |
| [160](../static/src/frontend/wizards/certificado_wizard.js#L160) | `(anónima)` | 1 | A | 1 | 1 |
| [189](../static/src/frontend/wizards/certificado_wizard.js#L189) | `nextStep` | 2 | A | 5 | 0 |
| [195](../static/src/frontend/wizards/certificado_wizard.js#L195) | `prevStep` | 2 | A | 5 | 0 |
| [201](../static/src/frontend/wizards/certificado_wizard.js#L201) | `submitCertificado` | 6 | B | 23 | 0 |

</details>

<details><summary><code>static/src/frontend/wizards/ticket_wizard.js</code> — 46 funciones, CCN máxima 17</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [14](../static/src/frontend/wizards/ticket_wizard.js#L14) | `certificadosParaReclamo` | 3 | A | 6 | 2 |
| [17](../static/src/frontend/wizards/ticket_wizard.js#L17) | `(anónima)` | 3 | A | 1 | 1 |
| [21](../static/src/frontend/wizards/ticket_wizard.js#L21) | `nombreDe` | 2 | A | 3 | 2 |
| [22](../static/src/frontend/wizards/ticket_wizard.js#L22) | `(anónima)` | 1 | A | 1 | 1 |
| [25](../static/src/frontend/wizards/ticket_wizard.js#L25) | `mensajeDeError` | 3 | A | 3 | 2 |
| [47](../static/src/frontend/wizards/ticket_wizard.js#L47) | `setup` | 3 | A | 40 | 0 |
| [91](../static/src/frontend/wizards/ticket_wizard.js#L91) | `(anónima)` | 1 | A | 1 | 0 |
| [95](../static/src/frontend/wizards/ticket_wizard.js#L95) | `loadCatalogs` | 6 | B | 26 | 0 |
| [122](../static/src/frontend/wizards/ticket_wizard.js#L122) | `onDesvioTipoChange` | 2 | A | 3 | 1 |
| [126](../static/src/frontend/wizards/ticket_wizard.js#L126) | `onSistemaChange` | 2 | A | 10 | 1 |
| [137](../static/src/frontend/wizards/ticket_wizard.js#L137) | `onSubsistemaChange` | 3 | A | 13 | 1 |
| [139](../static/src/frontend/wizards/ticket_wizard.js#L139) | `(anónima)` | 1 | A | 1 | 1 |
| [147](../static/src/frontend/wizards/ticket_wizard.js#L147) | `(anónima)` | 2 | A | 1 | 1 |
| [151](../static/src/frontend/wizards/ticket_wizard.js#L151) | `setCampoValue` | 1 | A | 3 | 2 |
| [156](../static/src/frontend/wizards/ticket_wizard.js#L156) | `onFilesChange` | 5 | A | 20 | 1 |
| [178](../static/src/frontend/wizards/ticket_wizard.js#L178) | `onHeavyFilesChange` | 3 | A | 6 | 1 |
| [185](../static/src/frontend/wizards/ticket_wizard.js#L185) | `agregarArchivoPesado` | 3 | A | 19 | 1 |
| [205](../static/src/frontend/wizards/ticket_wizard.js#L205) | `removeAttachment` | 1 | A | 3 | 1 |
| [209](../static/src/frontend/wizards/ticket_wizard.js#L209) | `removeHeavyFile` | 1 | A | 3 | 1 |
| [214](../static/src/frontend/wizards/ticket_wizard.js#L214) | `get steps` | 3 | A | 11 | 0 |
| [223](../static/src/frontend/wizards/ticket_wizard.js#L223) | `(anónima)` | 1 | A | 1 | 2 |
| [226](../static/src/frontend/wizards/ticket_wizard.js#L226) | `get currentStepKey` | 2 | A | 3 | 0 |
| [231](../static/src/frontend/wizards/ticket_wizard.js#L231) | `stepError` | 17 | C | 33 | 1 |
| [251](../static/src/frontend/wizards/ticket_wizard.js#L251) | `(anónima)` | 2 | A | 1 | 1 |
| [252](../static/src/frontend/wizards/ticket_wizard.js#L252) | `_t` | 1 | A | 1 | 1 |
| [265](../static/src/frontend/wizards/ticket_wizard.js#L265) | `nextStep` | 3 | A | 8 | 0 |
| [274](../static/src/frontend/wizards/ticket_wizard.js#L274) | `prevStep` | 2 | A | 5 | 0 |
| [281](../static/src/frontend/wizards/ticket_wizard.js#L281) | `get borradoresExistentes` | 2 | A | 3 | 0 |
| [282](../static/src/frontend/wizards/ticket_wizard.js#L282) | `(anónima)` | 1 | A | 1 | 1 |
| [285](../static/src/frontend/wizards/ticket_wizard.js#L285) | `get availableCertificates` | 1 | A | 3 | 0 |
| [289](../static/src/frontend/wizards/ticket_wizard.js#L289) | `get selectedCertificado` | 2 | A | 3 | 0 |
| [290](../static/src/frontend/wizards/ticket_wizard.js#L290) | `(anónima)` | 1 | A | 1 | 1 |
| [293](../static/src/frontend/wizards/ticket_wizard.js#L293) | `get selectedSistemaName` | 1 | A | 3 | 0 |
| [297](../static/src/frontend/wizards/ticket_wizard.js#L297) | `get selectedSubsistemaName` | 1 | A | 3 | 0 |
| [301](../static/src/frontend/wizards/ticket_wizard.js#L301) | `get selectedProblemaName` | 2 | A | 6 | 0 |
| [308](../static/src/frontend/wizards/ticket_wizard.js#L308) | `get desvioTipoLabel` | 1 | A | 3 | 0 |
| [313](../static/src/frontend/wizards/ticket_wizard.js#L313) | `ticketVals` | 4 | A | 25 | 0 |
| [335](../static/src/frontend/wizards/ticket_wizard.js#L335) | `(anónima)` | 2 | A | 5 | 1 |
| [343](../static/src/frontend/wizards/ticket_wizard.js#L343) | `subirArchivo` | 2 | A | 15 | 2 |
| [355](../static/src/frontend/wizards/ticket_wizard.js#L355) | `onProgress` | 1 | A | 6 | 2 |
| [365](../static/src/frontend/wizards/ticket_wizard.js#L365) | `subirArchivosPendientes` | 3 | A | 26 | 1 |
| [367](../static/src/frontend/wizards/ticket_wizard.js#L367) | `(anónima)` | 2 | A | 1 | 1 |
| [392](../static/src/frontend/wizards/ticket_wizard.js#L392) | `submitTicket` | 7 | B | 26 | 1 |
| [421](../static/src/frontend/wizards/ticket_wizard.js#L421) | `retryUpload` | 1 | A | 3 | 0 |
| [425](../static/src/frontend/wizards/ticket_wizard.js#L425) | `proceedWithoutFailedFile` | 1 | A | 4 | 0 |
| [430](../static/src/frontend/wizards/ticket_wizard.js#L430) | `keepInDraft` | 1 | A | 7 | 0 |

</details>

<details><summary><code>static/src/shared/chunk_upload.js</code> — 9 funciones, CCN máxima 16</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [4](../static/src/shared/chunk_upload.js#L4) | `formatFileSize` | 2 | A | 8 | 1 |
| [13](../static/src/shared/chunk_upload.js#L13) | `newUploadUuid` | 1 | A | 3 | 0 |
| [17](../static/src/shared/chunk_upload.js#L17) | `fileToBase64` | 1 | A | 3 | 1 |
| [18](../static/src/shared/chunk_upload.js#L18) | `(anónima)` | 1 | A | 6 | 2 |
| [20](../static/src/shared/chunk_upload.js#L20) | `reader.onload` | 2 | A | 1 | 0 |
| [21](../static/src/shared/chunk_upload.js#L21) | `reader.onerror` | 1 | A | 1 | 1 |
| [27](../static/src/shared/chunk_upload.js#L27) | `adjuntarArchivo` | 4 | A | 8 | 4 |
| [40](../static/src/shared/chunk_upload.js#L40) | `uploadFileInChunks` | 16 | C | 47 | 1 |
| [81](../static/src/shared/chunk_upload.js#L81) | `(anónima)` | 1 | A | 1 | 1 |

</details>

<details><summary><code>static/tests/tours/portal_posventa_tour.js</code> — 11 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [12](../static/tests/tours/portal_posventa_tour.js#L12) | `steps` | 1 | A | 41 | 0 |
| [56](../static/tests/tours/portal_posventa_tour.js#L56) | `elegirArchivo` | 1 | A | 6 | 4 |
| [65](../static/tests/tours/portal_posventa_tour.js#L65) | `steps` | 1 | A | 35 | 0 |
| [78](../static/tests/tours/portal_posventa_tour.js#L78) | `run` | 1 | A | 3 | 0 |
| [106](../static/tests/tours/portal_posventa_tour.js#L106) | `elegirOpcion` | 1 | A | 7 | 2 |
| [110](../static/tests/tours/portal_posventa_tour.js#L110) | `run` | 1 | A | 4 | 0 |
| [111](../static/tests/tours/portal_posventa_tour.js#L111) | `(anónima)` | 1 | A | 1 | 1 |
| [119](../static/tests/tours/portal_posventa_tour.js#L119) | `steps` | 1 | A | 56 | 0 |
| [153](../static/tests/tours/portal_posventa_tour.js#L153) | `run` | 1 | A | 3 | 0 |
| [180](../static/tests/tours/portal_posventa_tour.js#L180) | `steps` | 1 | A | 17 | 0 |
| [184](../static/tests/tours/portal_posventa_tour.js#L184) | `run` | 1 | A | 3 | 0 |

</details>

<details><summary><code>tests/common.py</code> — 4 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [11](../tests/common.py#L11) | `setUpClass` | 1 | A | 41 | 1 |
| [69](../tests/common.py#L69) | `_crear_usuario` | 2 | A | 8 | 4 |
| [79](../tests/common.py#L79) | `_crear_usuario_concesionario` | 1 | A | 4 | 3 |
| [87](../tests/common.py#L87) | `_crear_usuario_concesionario_portal` | 1 | A | 3 | 3 |

</details>

<details><summary><code>tests/test_api.py</code> — 19 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [20](../tests/test_api.py#L20) | `setUpClass` | 1 | A | 5 | 1 |
| [26](../tests/test_api.py#L26) | `_get` | 2 | A | 3 | 4 |
| [30](../tests/test_api.py#L30) | `_assert_error` | 1 | A | 3 | 4 |
| [34](../tests/test_api.py#L34) | `_registro` | 1 | A | 2 | 2 |
| [38](../tests/test_api.py#L38) | `test_01_clave_valida_devuelve_su_concesionario` | 1 | A | 8 | 1 |
| [47](../tests/test_api.py#L47) | `test_02_sin_clave_o_clave_inventada` | 2 | A | 5 | 1 |
| [53](../tests/test_api.py#L53) | `test_03_la_sesion_del_navegador_no_alcanza` | 1 | A | 3 | 1 |
| [58](../tests/test_api.py#L58) | `test_04_clave_vencida` | 1 | A | 5 | 1 |
| [64](../tests/test_api.py#L64) | `test_05_clave_revocada` | 1 | A | 5 | 1 |
| [70](../tests/test_api.py#L70) | `test_06_usuario_desactivado` | 1 | A | 3 | 1 |
| [74](../tests/test_api.py#L74) | `test_07_usuario_que_cambio_de_concesionario` | 1 | A | 3 | 1 |
| [79](../tests/test_api.py#L79) | `test_08_clave_de_odoo_sin_ambito_no_entra` | 1 | A | 3 | 1 |
| [84](../tests/test_api.py#L84) | `test_09_la_clave_no_sirve_en_la_api_generica_de_odoo` | 2 | A | 8 | 1 |
| [94](../tests/test_api.py#L94) | `test_10_usuario_interno_del_concesionario` | 1 | A | 7 | 1 |
| [104](../tests/test_api.py#L104) | `test_20_solo_el_admin_genera_y_revoca` | 2 | A | 8 | 1 |
| [113](../tests/test_api.py#L113) | `test_21_validaciones_al_generar` | 2 | A | 14 | 1 |
| [128](../tests/test_api.py#L128) | `test_22_asistente_y_ficha_del_concesionario` | 1 | A | 13 | 1 |
| [143](../tests/test_api.py#L143) | `test_23_la_clave_no_queda_guardada` | 1 | A | 4 | 1 |
| [149](../tests/test_api.py#L149) | `test_30_paginacion` | 2 | A | 6 | 1 |

</details>

<details><summary><code>tests/test_api_archivos_pesados.py</code> — 10 funciones, CCN máxima 5</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [19](../tests/test_api_archivos_pesados.py#L19) | `setUp` | 1 | A | 9 | 1 |
| [30](../tests/test_api_archivos_pesados.py#L30) | `_fragmento` | 5 | A | 8 | 7 |
| [39](../tests/test_api_archivos_pesados.py#L39) | `_subir` | 3 | A | 5 | 3 |
| [45](../tests/test_api_archivos_pesados.py#L45) | `test_01_sube_un_archivo_en_tres_fragmentos` | 2 | A | 17 | 1 |
| [64](../tests/test_api_archivos_pesados.py#L64) | `test_02_modo_odoo_queda_como_archivo_del_reclamo` | 1 | A | 7 | 1 |
| [72](../tests/test_api_archivos_pesados.py#L72) | `test_03_fragmentos_que_no_cierran` | 1 | A | 11 | 1 |
| [85](../tests/test_api_archivos_pesados.py#L85) | `test_04_parametros` | 2 | A | 6 | 1 |
| [92](../tests/test_api_archivos_pesados.py#L92) | `test_05_el_nombre_no_sale_de_staging` | 1 | A | 6 | 1 |
| [99](../tests/test_api_archivos_pesados.py#L99) | `test_06_reclamo_ajeno_o_terminado` | 1 | A | 10 | 1 |
| [111](../tests/test_api_archivos_pesados.py#L111) | `test_07_limites_y_clave` | 1 | A | 8 | 1 |

</details>

<details><summary><code>tests/test_api_certificados.py</code> — 9 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [16](../tests/test_api_certificados.py#L16) | `setUpClass` | 1 | A | 3 | 1 |
| [20](../tests/test_api_certificados.py#L20) | `_cargar` | 3 | A | 3 | 4 |
| [24](../tests/test_api_certificados.py#L24) | `test_01_carga_el_fru` | 1 | A | 13 | 1 |
| [38](../tests/test_api_certificados.py#L38) | `test_02_secuencia_completa` | 2 | A | 6 | 1 |
| [45](../tests/test_api_certificados.py#L45) | `test_03_reglas_del_modelo` | 1 | A | 9 | 1 |
| [56](../tests/test_api_certificados.py#L56) | `test_04_datos_mal_formados` | 3 | A | 16 | 1 |
| [73](../tests/test_api_certificados.py#L73) | `test_05_maquina_de_otro_concesionario` | 1 | A | 4 | 1 |
| [78](../tests/test_api_certificados.py#L78) | `test_06_maquina_que_le_proponen_trasladar` | 1 | A | 7 | 1 |
| [87](../tests/test_api_certificados.py#L87) | `test_07_pide_clave` | 1 | A | 4 | 1 |

</details>

<details><summary><code>tests/test_api_doc.py</code> — 6 funciones, CCN máxima 10</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [16](../tests/test_api_doc.py#L16) | `test_01_la_pagina_abre_sin_sesion` | 4 | A | 12 | 1 |
| [30](../tests/test_api_doc.py#L30) | `test_02_la_especificacion_es_publica_y_es_la_generada` | 1 | A | 4 | 1 |
| [35](../tests/test_api_doc.py#L35) | `test_03_la_api_sigue_pidiendo_clave` | 1 | A | 3 | 1 |
| [40](../tests/test_api_doc.py#L40) | `test_04_no_usa_sesion_ni_muestra_datos` | 1 | A | 4 | 1 |
| [45](../tests/test_api_doc.py#L45) | `test_10_armado_de_la_pagina` | 10 | B | 21 | 1 |
| [69](../tests/test_api_doc.py#L69) | `test_11_tipos_campos_y_ejemplos` | 3 | A | 11 | 1 |

</details>

<details><summary><code>tests/test_api_lectura.py</code> — 22 funciones, CCN máxima 5</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [21](../tests/test_api_lectura.py#L21) | `setUpClass` | 1 | A | 14 | 1 |
| [37](../tests/test_api_lectura.py#L37) | `_crear_maquina` | 1 | A | 7 | 4 |
| [45](../tests/test_api_lectura.py#L45) | `_get` | 4 | A | 4 | 4 |
| [50](../tests/test_api_lectura.py#L50) | `_post` | 4 | A | 3 | 5 |
| [54](../tests/test_api_lectura.py#L54) | `_patch` | 2 | A | 3 | 4 |
| [58](../tests/test_api_lectura.py#L58) | `_datos` | 1 | A | 4 | 4 |
| [63](../tests/test_api_lectura.py#L63) | `_assert_error` | 1 | A | 3 | 4 |
| [72](../tests/test_api_lectura.py#L72) | `test_01_maquinas_propias` | 3 | A | 10 | 1 |
| [83](../tests/test_api_lectura.py#L83) | `test_02_del_cliente_solo_el_nombre` | 1 | A | 4 | 1 |
| [88](../tests/test_api_lectura.py#L88) | `test_03_filtros_y_paginacion` | 4 | A | 12 | 1 |
| [101](../tests/test_api_lectura.py#L101) | `test_04_detalle_de_maquina` | 2 | A | 7 | 1 |
| [109](../tests/test_api_lectura.py#L109) | `test_05_maquina_ajena_o_inexistente` | 1 | A | 3 | 1 |
| [113](../tests/test_api_lectura.py#L113) | `test_06_traslado_pendiente_hacia_el_concesionario` | 1 | A | 8 | 1 |
| [123](../tests/test_api_lectura.py#L123) | `test_10_certificados` | 2 | A | 8 | 1 |
| [132](../tests/test_api_lectura.py#L132) | `test_11_descarga_del_archivo` | 1 | A | 7 | 1 |
| [140](../tests/test_api_lectura.py#L140) | `test_12_certificado_ajeno` | 1 | A | 6 | 1 |
| [148](../tests/test_api_lectura.py#L148) | `test_20_reclamos` | 2 | A | 9 | 1 |
| [158](../tests/test_api_lectura.py#L158) | `test_21_detalle_de_reclamo` | 4 | A | 24 | 1 |
| [186](../tests/test_api_lectura.py#L186) | `test_22_archivos_del_reclamo` | 1 | A | 21 | 1 |
| [211](../tests/test_api_lectura.py#L211) | `test_23_reclamo_ajeno_o_inexistente` | 1 | A | 3 | 1 |
| [216](../tests/test_api_lectura.py#L216) | `test_30_catalogos` | 5 | A | 18 | 1 |
| [235](../tests/test_api_lectura.py#L235) | `test_40_todas_las_rutas_piden_clave` | 2 | A | 5 | 1 |

</details>

<details><summary><code>tests/test_api_openapi.py</code> — 5 funciones, CCN máxima 6</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [15](../tests/test_api_openapi.py#L15) | `test_01_archivo_actualizado` | 1 | A | 4 | 1 |
| [20](../tests/test_api_openapi.py#L20) | `test_02_las_mismas_rutas_que_el_codigo` | 3 | A | 6 | 1 |
| [27](../tests/test_api_openapi.py#L27) | `test_03_las_referencias_existen` | 1 | A | 7 | 1 |
| [30](../tests/test_api_openapi.py#L30) | `test_03_las_referencias_existen.recorrer` | 6 | B | 9 | 1 |
| [44](../tests/test_api_openapi.py#L44) | `test_04_las_respuestas_traen_los_campos_declarados` | 2 | A | 17 | 1 |

</details>

<details><summary><code>tests/test_api_reclamos.py</code> — 20 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [18](../tests/test_api_reclamos.py#L18) | `setUpClass` | 2 | A | 17 | 1 |
| [37](../tests/test_api_reclamos.py#L37) | `_crear` | 2 | A | 4 | 5 |
| [42](../tests/test_api_reclamos.py#L42) | `_tickets` | 1 | A | 2 | 2 |
| [46](../tests/test_api_reclamos.py#L46) | `test_01_crea_un_borrador` | 1 | A | 11 | 1 |
| [58](../tests/test_api_reclamos.py#L58) | `test_02_crea_con_archivos_y_envia` | 2 | A | 8 | 1 |
| [67](../tests/test_api_reclamos.py#L67) | `test_03_enviar_sin_archivos_no_crea_nada` | 1 | A | 8 | 1 |
| [78](../tests/test_api_reclamos.py#L78) | `test_04_post_pm` | 2 | A | 8 | 1 |
| [88](../tests/test_api_reclamos.py#L88) | `test_05_post_pm_reglas_del_modelo` | 2 | A | 15 | 1 |
| [89](../tests/test_api_reclamos.py#L89) | `test_05_post_pm_reglas_del_modelo.crear` | 1 | A | 2 | 1 |
| [105](../tests/test_api_reclamos.py#L105) | `test_06_datos_mal_formados` | 2 | A | 11 | 1 |
| [118](../tests/test_api_reclamos.py#L118) | `test_07_maquina_que_no_admite_reclamos_o_ajena` | 1 | A | 6 | 1 |
| [126](../tests/test_api_reclamos.py#L126) | `test_10_reintento_con_la_misma_clave` | 1 | A | 9 | 1 |
| [136](../tests/test_api_reclamos.py#L136) | `test_11_las_claves_no_chocan_entre_concesionarios` | 1 | A | 6 | 1 |
| [144](../tests/test_api_reclamos.py#L144) | `test_20_modifica_el_borrador` | 3 | A | 13 | 1 |
| [159](../tests/test_api_reclamos.py#L159) | `test_21_enviado_no_se_modifica` | 1 | A | 4 | 1 |
| [165](../tests/test_api_reclamos.py#L165) | `test_30_adjunta_y_envia` | 1 | A | 12 | 1 |
| [179](../tests/test_api_reclamos.py#L179) | `test_31_archivo_mal_formado_o_reclamo_ajeno` | 3 | A | 8 | 1 |
| [188](../tests/test_api_reclamos.py#L188) | `test_32_el_tipo_del_archivo_sale_del_nombre` | 1 | A | 5 | 1 |
| [194](../tests/test_api_reclamos.py#L194) | `test_33_mensaje_al_staff` | 3 | A | 11 | 1 |
| [206](../tests/test_api_reclamos.py#L206) | `test_40_todas_piden_clave` | 2 | A | 7 | 1 |

</details>

<details><summary><code>tests/test_api_traslados.py</code> — 11 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [12](../tests/test_api_traslados.py#L12) | `setUpClass` | 1 | A | 5 | 1 |
| [19](../tests/test_api_traslados.py#L19) | `_proponer` | 3 | A | 4 | 4 |
| [24](../tests/test_api_traslados.py#L24) | `_resolver` | 1 | A | 2 | 4 |
| [27](../tests/test_api_traslados.py#L27) | `test_01_destinos` | 3 | A | 8 | 1 |
| [36](../tests/test_api_traslados.py#L36) | `test_02_proponer_y_aceptar` | 1 | A | 16 | 1 |
| [55](../tests/test_api_traslados.py#L55) | `test_03_rechazar` | 1 | A | 7 | 1 |
| [63](../tests/test_api_traslados.py#L63) | `test_04_cancelar` | 1 | A | 5 | 1 |
| [69](../tests/test_api_traslados.py#L69) | `test_05_cada_uno_lo_suyo` | 1 | A | 8 | 1 |
| [79](../tests/test_api_traslados.py#L79) | `test_06_propuestas_invalidas` | 2 | A | 10 | 1 |
| [90](../tests/test_api_traslados.py#L90) | `test_10_solicitar_liberacion` | 2 | A | 13 | 1 |
| [104](../tests/test_api_traslados.py#L104) | `test_20_todas_piden_clave` | 3 | A | 6 | 1 |

</details>

<details><summary><code>tests/test_documentacion.py</code> — 1 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [10](../tests/test_documentacion.py#L10) | `test_referencia_actualizada` | 1 | A | 4 | 1 |

</details>

<details><summary><code>tests/test_drive.py</code> — 6 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [13](../tests/test_drive.py#L13) | `_resultado` | 1 | A | 2 | 3 |
| [19](../tests/test_drive.py#L19) | `setUp` | 1 | A | 6 | 1 |
| [26](../tests/test_drive.py#L26) | `test_01_config_en_memoria_por_entorno` | 1 | A | 7 | 1 |
| [35](../tests/test_drive.py#L35) | `test_02_errores_legibles` | 1 | A | 12 | 1 |
| [49](../tests/test_drive.py#L49) | `test_03_enlace_interno_si_la_unidad_no_permite_publicos` | 1 | A | 4 | 1 |
| [54](../tests/test_drive.py#L54) | `test_04_ajustes` | 1 | A | 11 | 1 |

</details>

<details><summary><code>tests/test_import_maquinas.py</code> — 6 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [20](../tests/test_import_maquinas.py#L20) | `_wizard` | 2 | A | 10 | 3 |
| [31](../tests/test_import_maquinas.py#L31) | `test_01_vista_previa_e_importacion` | 2 | A | 21 | 1 |
| [54](../tests/test_import_maquinas.py#L54) | `test_02_archivo_invalido` | 1 | A | 8 | 1 |
| [64](../tests/test_import_maquinas.py#L64) | `test_03_cliente_provincias_y_filas_vacias` | 2 | A | 26 | 1 |
| [93](../tests/test_import_maquinas.py#L93) | `test_04_solo_excel` | 2 | A | 7 | 1 |
| [101](../tests/test_import_maquinas.py#L101) | `test_05_salida_de_fabrica` | 1 | A | 17 | 1 |

</details>

<details><summary><code>tests/test_maquina_certificados.py</code> — 15 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [11](../tests/test_maquina_certificados.py#L11) | `test_01_maquina_lifecycle_and_certificates` | 1 | A | 47 | 1 |
| [67](../tests/test_maquina_certificados.py#L67) | `test_02_certificate_sequence_constraints` | 1 | A | 29 | 1 |
| [104](../tests/test_maquina_certificados.py#L104) | `test_03_action_liberar_maquina_and_reupload` | 1 | A | 45 | 1 |
| [157](../tests/test_maquina_certificados.py#L157) | `test_04_cpm_never_expires_and_protects_other_certificates_from_expiration` | 1 | A | 51 | 1 |
| [219](../tests/test_maquina_certificados.py#L219) | `test_05_cannot_create_ticket_on_expired_certificate_and_fru_not_renewable` | 1 | A | 41 | 1 |
| [270](../tests/test_maquina_certificados.py#L270) | `test_06_feu_expiration_and_renewal_workflow` | 1 | A | 54 | 1 |
| [339](../tests/test_maquina_certificados.py#L339) | `test_07_portal_proximo_certificado_countdown_and_retraso_carga` | 3 | A | 54 | 1 |
| [408](../tests/test_maquina_certificados.py#L408) | `test_08_upload_certificate_with_string_dates` | 1 | A | 18 | 1 |
| [429](../tests/test_maquina_certificados.py#L429) | `test_09_certificate_order_hardening` | 1 | A | 56 | 1 |
| [502](../tests/test_maquina_certificados.py#L502) | `test_10_cpm_rejected_when_feu_vencido` | 1 | A | 57 | 1 |
| [575](../tests/test_maquina_certificados.py#L575) | `_cargar` | 2 | A | 11 | 4 |
| [587](../tests/test_maquina_certificados.py#L587) | `test_04_informe_servicio_solo_despues_del_cpm` | 1 | A | 13 | 1 |
| [602](../tests/test_maquina_certificados.py#L602) | `test_05_maquina_completa_sigue_rechazando_otros_certificados` | 3 | A | 9 | 1 |
| [613](../tests/test_maquina_certificados.py#L613) | `test_11_reclamo_enviado_con_plazo_vencido_deja_trazabilidad` | 3 | A | 28 | 1 |
| [647](../tests/test_maquina_certificados.py#L647) | `test_12_garantia_corre_desde_la_salida_de_fabrica` | 1 | A | 25 | 1 |

</details>

<details><summary><code>tests/test_multimedia_upload.py</code> — 14 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [19](../tests/test_multimedia_upload.py#L19) | `setUp` | 1 | A | 19 | 1 |
| [39](../tests/test_multimedia_upload.py#L39) | `test_01_multimedia_model_and_computes` | 1 | A | 28 | 1 |
| [76](../tests/test_multimedia_upload.py#L76) | `test_02_actions_and_links` | 1 | A | 20 | 1 |
| [103](../tests/test_multimedia_upload.py#L103) | `_request_falso` | 1 | A | 6 | 1 |
| [105](../tests/test_multimedia_upload.py#L105) | `_request_falso.make_json_response` | 1 | A | 4 | 2 |
| [114](../tests/test_multimedia_upload.py#L114) | `_drive_falso` | 2 | A | 6 | 1 |
| [122](../tests/test_multimedia_upload.py#L122) | `test_03_sync_a_drive` | 1 | A | 25 | 1 |
| [152](../tests/test_multimedia_upload.py#L152) | `test_04_chunked_streaming_controller_assembly` | 1 | A | 50 | 1 |
| [216](../tests/test_multimedia_upload.py#L216) | `test_05_backend_multimedia_wizard_and_retry` | 1 | A | 45 | 1 |
| [275](../tests/test_multimedia_upload.py#L275) | `test_06_error_sync_con_backoff_y_aviso_unico` | 3 | A | 20 | 1 |
| [297](../tests/test_multimedia_upload.py#L297) | `test_07_controller_rechaza_archivo_excedido` | 1 | A | 9 | 1 |
| [308](../tests/test_multimedia_upload.py#L308) | `test_08_cron_espera_drive_sin_consumir_reintentos` | 1 | A | 17 | 1 |
| [329](../tests/test_multimedia_upload.py#L329) | `test_09_subida_no_depende_de_drive` | 1 | A | 15 | 1 |
| [346](../tests/test_multimedia_upload.py#L346) | `test_10_modo_odoo_la_nota_lleva_el_archivo` | 1 | A | 16 | 1 |

</details>

<details><summary><code>tests/test_pertenencia.py</code> — 21 funciones, CCN máxima 4</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [18](../tests/test_pertenencia.py#L18) | `setUpClass` | 1 | A | 17 | 1 |
| [39](../tests/test_pertenencia.py#L39) | `_crear_maquina` | 1 | A | 5 | 3 |
| [46](../tests/test_pertenencia.py#L46) | `_vals_certificado` | 1 | A | 3 | 3 |
| [51](../tests/test_pertenencia.py#L51) | `_crear_ticket` | 1 | A | 5 | 4 |
| [58](../tests/test_pertenencia.py#L58) | `_sumar_al_equipo` | 1 | A | 2 | 3 |
| [61](../tests/test_pertenencia.py#L61) | `_concesionarios_segun_reglas` | 1 | A | 2 | 2 |
| [65](../tests/test_pertenencia.py#L65) | `_actual` | 1 | A | 2 | 2 |
| [69](../tests/test_pertenencia.py#L69) | `test_01_miembro_del_equipo_ve_solo_su_concesionario` | 2 | A | 15 | 1 |
| [85](../tests/test_pertenencia.py#L85) | `test_02_miembro_del_equipo_opera_por_su_concesionario` | 1 | A | 14 | 1 |
| [100](../tests/test_pertenencia.py#L100) | `test_03_miembro_del_equipo_en_portal_y_api` | 2 | A | 18 | 1 |
| [120](../tests/test_pertenencia.py#L120) | `test_04_deja_de_pertenecer_al_salir_del_equipo` | 1 | A | 16 | 1 |
| [140](../tests/test_pertenencia.py#L140) | `test_10_usuario_de_dos_concesionarios_ve_los_dos` | 1 | A | 11 | 1 |
| [153](../tests/test_pertenencia.py#L153) | `test_11_usuario_de_dos_concesionarios_opera_con_el_de_su_contacto` | 1 | A | 26 | 1 |
| [183](../tests/test_pertenencia.py#L183) | `test_12_usuario_de_dos_concesionarios_en_el_portal` | 1 | A | 9 | 1 |
| [194](../tests/test_pertenencia.py#L194) | `test_20_reglas_iguales_a_la_pertenencia_base` | 4 | A | 27 | 1 |
| [226](../tests/test_pertenencia.py#L226) | `test_21_empresa_que_deja_de_ser_concesionario` | 2 | A | 8 | 1 |
| [235](../tests/test_pertenencia.py#L235) | `test_22_contacto_que_cambia_de_empresa` | 1 | A | 10 | 1 |
| [251](../tests/test_pertenencia.py#L251) | `test_30_no_se_traslada_a_una_empresa_que_no_es_concesionario` | 3 | A | 11 | 1 |
| [263](../tests/test_pertenencia.py#L263) | `test_33_nombre_de_otro_concesionario` | 2 | A | 20 | 1 |
| [288](../tests/test_pertenencia.py#L288) | `test_31_el_admin_de_posventa_administra_concesionarios` | 1 | A | 10 | 1 |
| [299](../tests/test_pertenencia.py#L299) | `test_32_contadores_y_ficha` | 2 | A | 13 | 1 |

</details>

<details><summary><code>tests/test_portal.py</code> — 13 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [12](../tests/test_portal.py#L12) | `setUpClass` | 1 | A | 24 | 1 |
| [37](../tests/test_portal.py#L37) | `_post` | 1 | A | 2 | 3 |
| [40](../tests/test_portal.py#L40) | `test_01_paginas_y_aislamiento` | 1 | A | 25 | 1 |
| [70](../tests/test_portal.py#L70) | `test_02_acciones_via_formularios` | 1 | A | 10 | 1 |
| [84](../tests/test_portal.py#L84) | `test_03_no_opera_registros_ajenos` | 1 | A | 11 | 1 |
| [96](../tests/test_portal.py#L96) | `test_04_usuario_sin_concesionario` | 1 | A | 3 | 1 |
| [100](../tests/test_portal.py#L100) | `test_05_tour_nuevo_ticket` | 1 | A | 7 | 1 |
| [109](../tests/test_portal.py#L109) | `test_05b_tour_ticket_post_pm` | 2 | A | 22 | 1 |
| [134](../tests/test_portal.py#L134) | `test_06_tour_cargar_certificado` | 1 | A | 9 | 1 |
| [144](../tests/test_portal.py#L144) | `test_07_tour_adjuntar_foto` | 1 | A | 6 | 1 |
| [151](../tests/test_portal.py#L151) | `test_08_mails_al_concesionario_linkean_al_portal` | 1 | A | 7 | 1 |
| [159](../tests/test_portal.py#L159) | `test_subida_por_fragmentos_exige_token_csrf` | 1 | A | 11 | 1 |
| [165](../tests/test_portal.py#L165) | `test_subida_por_fragmentos_exige_token_csrf.subir` | 1 | A | 3 | 1 |

</details>

<details><summary><code>tests/test_prop_api.py</code> — 23 funciones, CCN máxima 9</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [55](../tests/test_prop_api.py#L55) | `st_azar_a` | 2 | A | 2 | 1 |
| [60](../tests/test_prop_api.py#L60) | `_maquina_de_estados` | 1 | A | 43 | 2 |
| [70](../tests/test_prop_api.py#L70) | `_maquina_de_estados.__init__` | 1 | A | 5 | 1 |
| [76](../tests/test_prop_api.py#L76) | `_maquina_de_estados.teardown` | 1 | A | 3 | 1 |
| [80](../tests/test_prop_api.py#L80) | `_maquina_de_estados._respuesta` | 4 | A | 13 | 3 |
| [95](../tests/test_prop_api.py#L95) | `_maquina_de_estados._ticket` | 1 | A | 2 | 2 |
| [98](../tests/test_prop_api.py#L98) | `_maquina_de_estados._clave` | 5 | A | 5 | 3 |
| [109](../tests/test_prop_api.py#L109) | `_maquina_de_estados.crear` | 9 | B | 25 | 7 |
| [135](../tests/test_prop_api.py#L135) | `_maquina_de_estados._congelar` | 1 | A | 3 | 2 |
| [142](../tests/test_prop_api.py#L142) | `_maquina_de_estados.editar` | 2 | A | 7 | 4 |
| [151](../tests/test_prop_api.py#L151) | `_maquina_de_estados.enviar` | 2 | A | 5 | 3 |
| [158](../tests/test_prop_api.py#L158) | `_maquina_de_estados.mensaje` | 1 | A | 3 | 4 |
| [163](../tests/test_prop_api.py#L163) | `_maquina_de_estados.ver` | 2 | A | 7 | 3 |
| [172](../tests/test_prop_api.py#L172) | `_maquina_de_estados.listar` | 2 | A | 5 | 5 |
| [181](../tests/test_prop_api.py#L181) | `_maquina_de_estados.staff_tomar` | 1 | A | 2 | 2 |
| [185](../tests/test_prop_api.py#L185) | `_maquina_de_estados.staff_aceptar` | 1 | A | 2 | 2 |
| [189](../tests/test_prop_api.py#L189) | `_maquina_de_estados.staff_nota` | 1 | A | 2 | 2 |
| [193](../tests/test_prop_api.py#L193) | `_maquina_de_estados.staff_sap` | 1 | A | 2 | 2 |
| [196](../tests/test_prop_api.py#L196) | `_maquina_de_estados._staff` | 5 | A | 20 | 3 |
| [220](../tests/test_prop_api.py#L220) | `_maquina_de_estados.cada_clave_ve_lo_suyo` | 6 | B | 15 | 1 |
| [237](../tests/test_prop_api.py#L237) | `_maquina_de_estados.lo_enviado_no_cambia` | 2 | A | 5 | 1 |
| [251](../tests/test_prop_api.py#L251) | `setUpClass` | 1 | A | 5 | 1 |
| [257](../tests/test_prop_api.py#L257) | `test_api_en_secuencias_al_azar` | 4 | A | 14 | 1 |

</details>

<details><summary><code>tests/test_propiedades.py</code> — 26 funciones, CCN máxima 15</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [63](../tests/test_propiedades.py#L63) | `_maquina_de_estados` | 1 | A | 54 | 2 |
| [82](../tests/test_propiedades.py#L82) | `_maquina_de_estados.__init__` | 1 | A | 4 | 1 |
| [88](../tests/test_propiedades.py#L88) | `_maquina_de_estados.teardown` | 1 | A | 3 | 1 |
| [94](../tests/test_propiedades.py#L94) | `_maquina_de_estados._como` | 1 | A | 2 | 3 |
| [97](../tests/test_propiedades.py#L97) | `_maquina_de_estados._actor` | 9 | B | 8 | 4 |
| [111](../tests/test_propiedades.py#L111) | `_maquina_de_estados._intentar` | 3 | A | 13 | 3 |
| [134](../tests/test_propiedades.py#L134) | `_maquina_de_estados.crear_maquinas` | 2 | A | 5 | 1 |
| [143](../tests/test_propiedades.py#L143) | `_maquina_de_estados.cargar_certificado` | 3 | A | 9 | 4 |
| [156](../tests/test_propiedades.py#L156) | `_maquina_de_estados.crear_ticket` | 2 | A | 8 | 3 |
| [160](../tests/test_propiedades.py#L160) | `_maquina_de_estados._maquina_de_estados.crear_ticket.crear` | 1 | A | 8 | 0 |
| [174](../tests/test_propiedades.py#L174) | `_maquina_de_estados.enviar` | 4 | A | 9 | 3 |
| [187](../tests/test_propiedades.py#L187) | `_maquina_de_estados.operar` | 5 | A | 15 | 4 |
| [203](../tests/test_propiedades.py#L203) | `_maquina_de_estados._rechazar` | 1 | A | 3 | 2 |
| [207](../tests/test_propiedades.py#L207) | `_maquina_de_estados._cerrar` | 1 | A | 4 | 3 |
| [215](../tests/test_propiedades.py#L215) | `_maquina_de_estados.trasladar` | 1 | A | 5 | 4 |
| [224](../tests/test_propiedades.py#L224) | `_maquina_de_estados.responder_traslado` | 3 | A | 7 | 4 |
| [233](../tests/test_propiedades.py#L233) | `_maquina_de_estados.liberar` | 6 | B | 12 | 4 |
| [250](../tests/test_propiedades.py#L250) | `_maquina_de_estados.avanzar` | 15 | C | 30 | 4 |
| [295](../tests/test_propiedades.py#L295) | `_maquina_de_estados.retroceder` | 3 | A | 9 | 4 |
| [309](../tests/test_propiedades.py#L309) | `_maquina_de_estados.transiciones_de_reclamo_permitidas` | 7 | B | 9 | 1 |
| [321](../tests/test_propiedades.py#L321) | `_maquina_de_estados.datos_que_exige_cada_estado` | 12 | C | 13 | 1 |
| [337](../tests/test_propiedades.py#L337) | `_maquina_de_estados.certificados_en_secuencia` | 4 | A | 10 | 1 |
| [349](../tests/test_propiedades.py#L349) | `_maquina_de_estados.estado_de_maquina_coherente` | 5 | A | 11 | 1 |
| [362](../tests/test_propiedades.py#L362) | `_maquina_de_estados.cada_uno_ve_solo_lo_suyo` | 4 | A | 14 | 1 |
| [385](../tests/test_propiedades.py#L385) | `setUpClass` | 1 | A | 3 | 1 |
| [389](../tests/test_propiedades.py#L389) | `test_invariantes_en_secuencias_al_azar` | 5 | A | 23 | 1 |

</details>

<details><summary><code>tests/test_revision_seguridad.py</code> — 9 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [21](../tests/test_revision_seguridad.py#L21) | `setUp` | 1 | A | 11 | 1 |
| [25](../tests/test_revision_seguridad.py#L25) | `setUp.maquina` | 1 | A | 5 | 2 |
| [40](../tests/test_revision_seguridad.py#L40) | `test_01_no_escribe_campos_calculados_del_borrador` | 2 | A | 8 | 1 |
| [49](../tests/test_revision_seguridad.py#L49) | `test_01b_no_elige_el_numero_al_crear` | 1 | A | 5 | 1 |
| [56](../tests/test_revision_seguridad.py#L56) | `test_04_informacion_adicional_congelada_y_de_su_ticket` | 1 | A | 15 | 1 |
| [73](../tests/test_revision_seguridad.py#L73) | `test_05_no_lee_contactos_ajenos_por_el_operador` | 1 | A | 8 | 1 |
| [85](../tests/test_revision_seguridad.py#L85) | `test_07_no_sube_archivos_a_un_reclamo_cerrado` | 2 | A | 8 | 1 |
| [98](../tests/test_revision_seguridad.py#L98) | `test_02_adjuntos_del_staff_no_se_listan` | 2 | A | 14 | 1 |
| [116](../tests/test_revision_seguridad.py#L116) | `test_09_desde_enorme_es_un_error_json` | 1 | A | 4 | 1 |

</details>

<details><summary><code>tests/test_sap.py</code> — 14 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [20](../tests/test_sap.py#L20) | `setUpClass` | 1 | A | 7 | 1 |
| [28](../tests/test_sap.py#L28) | `_sap` | 1 | A | 2 | 4 |
| [31](../tests/test_sap.py#L31) | `_como` | 1 | A | 2 | 2 |
| [34](../tests/test_sap.py#L34) | `test_01_el_filtro_del_concesionario_lo_pone_el_servidor` | 2 | A | 14 | 1 |
| [49](../tests/test_sap.py#L49) | `test_02_las_filas_ajenas_se_descartan` | 3 | A | 11 | 1 |
| [61](../tests/test_sap.py#L61) | `test_03_pedido_ajeno_igual_que_inexistente` | 1 | A | 10 | 1 |
| [72](../tests/test_sap.py#L72) | `test_04_staff_consulta_sin_filtro_o_por_concesionario` | 1 | A | 8 | 1 |
| [81](../tests/test_sap.py#L81) | `test_04b_criterios_de_la_busqueda_de_avisos` | 2 | A | 21 | 1 |
| [107](../tests/test_sap.py#L107) | `test_05_sin_concesionario_o_sin_codigo` | 1 | A | 9 | 1 |
| [117](../tests/test_sap.py#L117) | `test_06_criterios_invalidos` | 2 | A | 13 | 1 |
| [131](../tests/test_sap.py#L131) | `test_07_registro_de_consultas` | 1 | A | 13 | 1 |
| [145](../tests/test_sap.py#L145) | `test_08b_un_error_de_sap_se_muestra_al_usuario` | 1 | A | 5 | 1 |
| [151](../tests/test_sap.py#L151) | `test_09_codigo_sap_valido_y_unico` | 1 | A | 6 | 1 |
| [158](../tests/test_sap.py#L158) | `test_10_el_admin_de_posventa_ve_solo_el_registro_de_posventa` | 1 | A | 4 | 1 |

</details>

<details><summary><code>tests/test_sap_pantallas.py</code> — 14 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [30](../tests/test_sap_pantallas.py#L30) | `setUpClass` | 1 | A | 19 | 1 |
| [50](../tests/test_sap_pantallas.py#L50) | `_sap` | 1 | A | 2 | 3 |
| [53](../tests/test_sap_pantallas.py#L53) | `_asistente` | 1 | A | 3 | 3 |
| [58](../tests/test_sap_pantallas.py#L58) | `test_01_presentar` | 1 | A | 11 | 1 |
| [71](../tests/test_sap_pantallas.py#L71) | `test_02_el_staff_busca_avisos_del_concesionario_del_ticket` | 1 | A | 22 | 1 |
| [95](../tests/test_sap_pantallas.py#L95) | `test_02b_sin_criterio_trae_todos_los_avisos_del_concesionario` | 2 | A | 18 | 1 |
| [116](../tests/test_sap_pantallas.py#L116) | `test_03_la_busqueda_de_avisos_es_solo_del_staff_y_con_el_ticket_en_curso` | 1 | A | 12 | 1 |
| [130](../tests/test_sap_pantallas.py#L130) | `test_04_mail_de_aceptacion_y_mail_de_datos_de_sap` | 1 | A | 23 | 1 |
| [155](../tests/test_sap_pantallas.py#L155) | `test_05_el_concesionario_ve_los_numeros_en_el_portal` | 1 | A | 7 | 1 |
| [164](../tests/test_sap_pantallas.py#L164) | `test_06_pedidos_y_remitos_del_portal` | 1 | A | 22 | 1 |
| [190](../tests/test_sap_pantallas.py#L190) | `test_07_documento_ajeno_igual_que_inexistente` | 3 | A | 14 | 1 |
| [206](../tests/test_sap_pantallas.py#L206) | `test_08_errores_de_sap_en_el_portal` | 1 | A | 11 | 1 |
| [219](../tests/test_sap_pantallas.py#L219) | `test_09_piezas_a_devolver` | 1 | A | 22 | 1 |
| [243](../tests/test_sap_pantallas.py#L243) | `test_10_el_mail_de_datos_de_sap_lleva_las_piezas_a_devolver` | 1 | A | 26 | 1 |

</details>

<details><summary><code>tests/test_security_access.py</code> — 9 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [9](../tests/test_security_access.py#L9) | `setUp` | 1 | A | 30 | 1 |
| [43](../tests/test_security_access.py#L43) | `test_01_concesionario_isolation` | 1 | A | 7 | 1 |
| [53](../tests/test_security_access.py#L53) | `test_02_staff_access` | 1 | A | 13 | 1 |
| [77](../tests/test_security_access.py#L77) | `test_03_admin_unrestricted_access` | 1 | A | 7 | 1 |
| [87](../tests/test_security_access.py#L87) | `test_04_menu_visibility_restrictions` | 2 | A | 11 | 1 |
| [101](../tests/test_security_access.py#L101) | `test_05_portal_certificados_view_and_isolation` | 2 | A | 6 | 1 |
| [111](../tests/test_security_access.py#L111) | `test_06_concesionario_contact_user_access` | 1 | A | 22 | 1 |
| [145](../tests/test_security_access.py#L145) | `test_07_alta_por_asistente_de_portal` | 1 | A | 16 | 1 |
| [166](../tests/test_security_access.py#L166) | `test_08_correo_ya_usado_dice_por_quien` | 2 | A | 21 | 1 |

</details>

<details><summary><code>tests/test_security_hardening.py</code> — 18 funciones, CCN máxima 2</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [13](../tests/test_security_hardening.py#L13) | `setUp` | 1 | A | 13 | 1 |
| [27](../tests/test_security_hardening.py#L27) | `_ticket_a` | 1 | A | 9 | 2 |
| [38](../tests/test_security_hardening.py#L38) | `test_01_otro_concesionario_no_opera_maquina_ajena` | 1 | A | 16 | 1 |
| [55](../tests/test_security_hardening.py#L55) | `test_02_solo_admin_libera` | 1 | A | 18 | 1 |
| [78](../tests/test_security_hardening.py#L78) | `test_03_transferencia_solo_desde_stock` | 1 | A | 8 | 1 |
| [89](../tests/test_security_hardening.py#L89) | `test_04_contacto_del_destino_acepta_transferencia` | 1 | A | 13 | 1 |
| [104](../tests/test_security_hardening.py#L104) | `test_05_usuario_sin_concesionario_no_ve_nada` | 1 | A | 9 | 1 |
| [116](../tests/test_security_hardening.py#L116) | `test_06_concesionario_no_salta_estados` | 1 | A | 18 | 1 |
| [137](../tests/test_security_hardening.py#L137) | `test_07_otro_concesionario_no_envia_ticket_ajeno` | 1 | A | 4 | 1 |
| [142](../tests/test_security_hardening.py#L142) | `test_08_staff_no_modifica_datos_del_concesionario` | 1 | A | 12 | 1 |
| [157](../tests/test_security_hardening.py#L157) | `test_09_ticket_en_curso_sigue_operable_tras_transferencia` | 1 | A | 17 | 1 |
| [178](../tests/test_security_hardening.py#L178) | `test_10_aislamiento_multimedia_y_medidas` | 1 | A | 12 | 1 |
| [193](../tests/test_security_hardening.py#L193) | `_cert_vals` | 1 | A | 7 | 3 |
| [201](../tests/test_security_hardening.py#L201) | `test_11_concesionario_no_modifica_certificados` | 2 | A | 10 | 1 |
| [213](../tests/test_security_hardening.py#L213) | `test_12_fecha_de_certificado_acotada` | 1 | A | 11 | 1 |
| [225](../tests/test_security_hardening.py#L225) | `test_13_retraso_se_mide_contra_la_carga_real` | 1 | A | 10 | 1 |
| [237](../tests/test_security_hardening.py#L237) | `test_14_concesionario_no_elige_emisor_ni_estado` | 1 | A | 8 | 1 |
| [247](../tests/test_security_hardening.py#L247) | `test_15_of_unica` | 1 | A | 5 | 1 |

</details>

<details><summary><code>tests/test_subida_fragmentos.py</code> — 26 funciones, CCN máxima 4</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [29](../tests/test_subida_fragmentos.py#L29) | `setUpClass` | 1 | A | 12 | 1 |
| [42](../tests/test_subida_fragmentos.py#L42) | `setUp` | 1 | A | 6 | 1 |
| [52](../tests/test_subida_fragmentos.py#L52) | `_subir` | 4 | A | 18 | 5 |
| [69](../tests/test_subida_fragmentos.py#L69) | `_subir.make_json_response` | 1 | A | 4 | 2 |
| [84](../tests/test_subida_fragmentos.py#L84) | `_limpiar_staging` | 2 | A | 4 | 2 |
| [90](../tests/test_subida_fragmentos.py#L90) | `_assertError` | 1 | A | 3 | 4 |
| [96](../tests/test_subida_fragmentos.py#L96) | `test_parametros_no_numericos` | 1 | A | 2 | 1 |
| [99](../tests/test_subida_fragmentos.py#L99) | `test_parametros_fuera_de_rango` | 2 | A | 5 | 1 |
| [105](../tests/test_subida_fragmentos.py#L105) | `test_cantidad_de_fragmentos_no_coincide_con_el_tamano` | 1 | A | 4 | 1 |
| [113](../tests/test_subida_fragmentos.py#L113) | `test_ticket_inexistente` | 1 | A | 2 | 1 |
| [116](../tests/test_subida_fragmentos.py#L116) | `test_ticket_de_otro_concesionario` | 1 | A | 4 | 1 |
| [122](../tests/test_subida_fragmentos.py#L122) | `test_usuario_que_no_pertenece_al_concesionario` | 1 | A | 3 | 1 |
| [127](../tests/test_subida_fragmentos.py#L127) | `test_staff_sube_a_reclamos_enviados` | 1 | A | 9 | 1 |
| [140](../tests/test_subida_fragmentos.py#L140) | `test_fragmento_mas_grande_que_lo_configurado` | 1 | A | 6 | 1 |
| [147](../tests/test_subida_fragmentos.py#L147) | `test_fragmentos_intermedios_y_faltantes` | 1 | A | 7 | 1 |
| [156](../tests/test_subida_fragmentos.py#L156) | `test_archivo_final_de_otro_tamano` | 1 | A | 5 | 1 |
| [164](../tests/test_subida_fragmentos.py#L164) | `test_fragmento_sin_stream_o_en_el_cuerpo` | 2 | A | 6 | 1 |
| [171](../tests/test_subida_fragmentos.py#L171) | `test_nombre_y_uuid_no_salen_de_staging` | 1 | A | 7 | 1 |
| [180](../tests/test_subida_fragmentos.py#L180) | `test_webm_es_video` | 1 | A | 5 | 1 |
| [188](../tests/test_subida_fragmentos.py#L188) | `test_modo_odoo_guarda_un_adjunto` | 1 | A | 10 | 1 |
| [199](../tests/test_subida_fragmentos.py#L199) | `test_modo_odoo_la_nota_lleva_el_archivo` | 1 | A | 5 | 1 |
| [205](../tests/test_subida_fragmentos.py#L205) | `_notas` | 1 | A | 3 | 2 |
| [210](../tests/test_subida_fragmentos.py#L210) | `test_error_inesperado_responde_500` | 1 | A | 3 | 1 |
| [216](../tests/test_subida_fragmentos.py#L216) | `_estado` | 1 | A | 5 | 3 |
| [222](../tests/test_subida_fragmentos.py#L222) | `test_estado_de_la_subida` | 1 | A | 8 | 1 |
| [233](../tests/test_subida_fragmentos.py#L233) | `test_cierre_trae_los_datos_del_reclamo` | 1 | A | 15 | 1 |

</details>

<details><summary><code>tests/test_ticket_workflow.py</code> — 10 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [9](../tests/test_ticket_workflow.py#L9) | `setUp` | 1 | A | 31 | 1 |
| [44](../tests/test_ticket_workflow.py#L44) | `test_01_pre_pm_ticket_creation_and_lifecycle` | 1 | A | 43 | 1 |
| [105](../tests/test_ticket_workflow.py#L105) | `test_02_post_pm_ticket_reject` | 1 | A | 19 | 1 |
| [129](../tests/test_ticket_workflow.py#L129) | `test_03_accept_and_close_with_sap_order_wizard` | 1 | A | 61 | 1 |
| [204](../tests/test_ticket_workflow.py#L204) | `test_04_tipo_desvio_and_rechazo_tags` | 1 | A | 23 | 1 |
| [232](../tests/test_ticket_workflow.py#L232) | `_ticket_en_proceso` | 1 | A | 10 | 2 |
| [243](../tests/test_ticket_workflow.py#L243) | `test_05_rechazo_requiere_tags_de_reclamo` | 1 | A | 8 | 1 |
| [254](../tests/test_ticket_workflow.py#L254) | `test_06_cierre_sin_garantia_requiere_motivos_y_solucion` | 1 | A | 21 | 1 |
| [282](../tests/test_ticket_workflow.py#L282) | `test_07_clasificacion_post_pm_obligatoria` | 1 | A | 25 | 1 |
| [312](../tests/test_ticket_workflow.py#L312) | `test_08_kpis_promedian_solo_etapas_alcanzadas` | 1 | A | 15 | 1 |

</details>

<details><summary><code>tests/test_transferencia.py</code> — 10 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [9](../tests/test_transferencia.py#L9) | `setUp` | 2 | A | 19 | 1 |
| [30](../tests/test_transferencia.py#L30) | `test_01_propose_and_cancel_transfer` | 1 | A | 11 | 1 |
| [45](../tests/test_transferencia.py#L45) | `test_02_accept_transfer_workflow` | 1 | A | 27 | 1 |
| [83](../tests/test_transferencia.py#L83) | `test_03_reject_transfer_workflow` | 1 | A | 10 | 1 |
| [96](../tests/test_transferencia.py#L96) | `test_04_transfer_archives_previous_certificates` | 1 | A | 12 | 1 |
| [113](../tests/test_transferencia.py#L113) | `_reclamo` | 2 | A | 12 | 2 |
| [126](../tests/test_transferencia.py#L126) | `_trasladar` | 1 | A | 7 | 1 |
| [134](../tests/test_transferencia.py#L134) | `test_05_transfer_deletes_drafts_and_keeps_sent_claims` | 2 | A | 11 | 1 |
| [149](../tests/test_transferencia.py#L149) | `test_06_release_deletes_drafts` | 2 | A | 6 | 1 |
| [159](../tests/test_transferencia.py#L159) | `test_07_release_closes_claims_in_progress` | 3 | A | 16 | 1 |

</details>

<details><summary><code>tests/test_usuario_interno.py</code> — 12 funciones, CCN máxima 3</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [14](../tests/test_usuario_interno.py#L14) | `setUpClass` | 1 | A | 13 | 1 |
| [30](../tests/test_usuario_interno.py#L30) | `_crear_maquina` | 1 | A | 8 | 3 |
| [40](../tests/test_usuario_interno.py#L40) | `test_01_sumar_usuario_interno` | 1 | A | 6 | 1 |
| [48](../tests/test_usuario_interno.py#L48) | `test_02_validaciones_al_sumar` | 1 | A | 15 | 1 |
| [64](../tests/test_usuario_interno.py#L64) | `test_03_asistente` | 1 | A | 6 | 1 |
| [72](../tests/test_usuario_interno.py#L72) | `test_10_ve_solo_lo_de_su_concesionario` | 1 | A | 11 | 1 |
| [84](../tests/test_usuario_interno.py#L84) | `test_11_no_lee_las_notas_internas` | 3 | A | 30 | 1 |
| [120](../tests/test_usuario_interno.py#L120) | `test_20_paginas_del_portal` | 1 | A | 16 | 1 |
| [138](../tests/test_usuario_interno.py#L138) | `test_21_tour_nuevo_reclamo` | 1 | A | 6 | 1 |
| [146](../tests/test_usuario_interno.py#L146) | `test_22_tour_cargar_certificado` | 1 | A | 7 | 1 |
| [154](../tests/test_usuario_interno.py#L154) | `test_23_tour_adjuntar_foto` | 1 | A | 4 | 1 |
| [159](../tests/test_usuario_interno.py#L159) | `test_24_menu_del_backend` | 1 | A | 8 | 1 |

</details>

<details><summary><code>tools/complejidad.py</code> — 11 funciones, CCN máxima 8</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [45](../tools/complejidad.py#L45) | `rango` | 4 | A | 5 | 1 |
| [57](../tools/complejidad.py#L57) | `analizar` | 8 | B | 25 | 0 |
| [90](../tools/complejidad.py#L90) | `_enlace` | 1 | A | 2 | 1 |
| [99](../tools/complejidad.py#L99) | `_resumen` | 7 | B | 10 | 1 |
| [117](../tools/complejidad.py#L117) | `_tabla_areas` | 8 | B | 12 | 1 |
| [136](../tools/complejidad.py#L136) | `_tabla_atencion` | 4 | A | 9 | 1 |
| [152](../tools/complejidad.py#L152) | `_por_archivo` | 2 | A | 5 | 1 |
| [164](../tools/complejidad.py#L164) | `_tabla_archivos` | 2 | A | 9 | 1 |
| [180](../tools/complejidad.py#L180) | `_tabla_funciones` | 3 | A | 13 | 1 |
| [200](../tools/complejidad.py#L200) | `generar` | 2 | A | 3 | 1 |
| [210](../tools/complejidad.py#L210) | `escribir` | 3 | A | 7 | 0 |

</details>

<details><summary><code>tools/documentacion.py</code> — 18 funciones, CCN máxima 14</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [30](../tools/documentacion.py#L30) | `generar` | 6 | B | 25 | 1 |
| [57](../tools/documentacion.py#L57) | `escribir` | 1 | A | 3 | 1 |
| [63](../tools/documentacion.py#L63) | `_id_mermaid` | 1 | A | 2 | 1 |
| [67](../tools/documentacion.py#L67) | `_campos_propios` | 4 | A | 3 | 1 |
| [73](../tools/documentacion.py#L73) | `_diagrama` | 8 | B | 11 | 1 |
| [86](../tools/documentacion.py#L86) | `_celda` | 2 | A | 2 | 1 |
| [90](../tools/documentacion.py#L90) | `_detalle` | 10 | B | 15 | 1 |
| [107](../tools/documentacion.py#L107) | `_tabla_campos` | 2 | A | 8 | 1 |
| [118](../tools/documentacion.py#L118) | `_metodos_publicos` | 7 | B | 9 | 1 |
| [131](../tools/documentacion.py#L131) | `_resumen` | 3 | A | 2 | 1 |
| [135](../tools/documentacion.py#L135) | `_registros_del_modulo` | 1 | A | 3 | 2 |
| [140](../tools/documentacion.py#L140) | `_llamadores` | 14 | C | 19 | 1 |
| [144](../tools/documentacion.py#L144) | `_llamadores.agregar` | 1 | A | 2 | 3 |
| [166](../tools/documentacion.py#L166) | `_modelo_del_boton` | 2 | A | 4 | 3 |
| [173](../tools/documentacion.py#L173) | `_llamadas_python` | 4 | A | 4 | 1 |
| [179](../tools/documentacion.py#L179) | `_puntos_de_entrada` | 7 | B | 11 | 2 |
| [194](../tools/documentacion.py#L194) | `_matriz_acceso` | 6 | B | 7 | 1 |
| [203](../tools/documentacion.py#L203) | `_reglas` | 3 | A | 7 | 1 |

</details>

<details><summary><code>tools/drive.py</code> — 12 funciones, CCN máxima 5</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [25](../tools/drive.py#L25) | `cuenta_de_servicio` | 3 | A | 5 | 1 |
| [35](../tools/drive.py#L35) | `__init__` | 4 | A | 4 | 4 |
| [41](../tools/drive.py#L41) | `desde_ajustes` | 1 | A | 3 | 2 |
| [45](../tools/drive.py#L45) | `ruta` | 1 | A | 2 | 2 |
| [50](../tools/drive.py#L50) | `verificar` | 3 | A | 6 | 1 |
| [58](../tools/drive.py#L58) | `copiar` | 1 | A | 3 | 4 |
| [62](../tools/drive.py#L62) | `existe` | 2 | A | 6 | 3 |
| [69](../tools/drive.py#L69) | `enlace` | 5 | A | 13 | 3 |
| [85](../tools/drive.py#L85) | `_rclone` | 4 | A | 9 | 3 |
| [96](../tools/drive.py#L96) | `_entorno` | 1 | A | 9 | 1 |
| [107](../tools/drive.py#L107) | `_binario` | 3 | A | 5 | 0 |
| [114](../tools/drive.py#L114) | `_ultima_linea` | 5 | A | 7 | 1 |

</details>

<details><summary><code>tools/openapi.py</code> — 18 funciones, CCN máxima 8</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [29](../tools/openapi.py#L29) | `opcional` | 1 | A | 2 | 1 |
| [33](../tools/openapi.py#L33) | `objeto` | 1 | A | 2 | 1 |
| [37](../tools/openapi.py#L37) | `lista` | 1 | A | 2 | 1 |
| [41](../tools/openapi.py#L41) | `ref` | 1 | A | 2 | 1 |
| [45](../tools/openapi.py#L45) | `extiende` | 1 | A | 2 | 2 |
| [154](../tools/openapi.py#L154) | `filtro` | 2 | A | 2 | 2 |
| [158](../tools/openapi.py#L158) | `consulta` | 1 | A | 2 | 3 |
| [162](../tools/openapi.py#L162) | `datos` | 1 | A | 2 | 2 |
| [166](../tools/openapi.py#L166) | `pagina` | 1 | A | 3 | 1 |
| [171](../tools/openapi.py#L171) | `cuerpo` | 1 | A | 2 | 2 |
| [282](../tools/openapi.py#L282) | `grupo` | 6 | B | 8 | 1 |
| [293](../tools/openapi.py#L293) | `_error` | 1 | A | 2 | 1 |
| [297](../tools/openapi.py#L297) | `_operacion` | 8 | B | 15 | 3 |
| [314](../tools/openapi.py#L314) | `generar` | 4 | A | 22 | 0 |
| [339](../tools/openapi.py#L339) | `texto` | 1 | A | 2 | 0 |
| [343](../tools/openapi.py#L343) | `escribir` | 1 | A | 3 | 0 |
| [348](../tools/openapi.py#L348) | `rutas_del_codigo` | 5 | A | 9 | 0 |
| [360](../tools/openapi.py#L360) | `propiedades` | 3 | A | 6 | 1 |

</details>

<details><summary><code>tools/openapi_pagina.py</code> — 8 funciones, CCN máxima 16</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [15](../tools/openapi_pagina.py#L15) | `_nombre_ref` | 2 | A | 2 | 1 |
| [19](../tools/openapi_pagina.py#L19) | `_resolver` | 4 | A | 9 | 2 |
| [31](../tools/openapi_pagina.py#L31) | `describir` | 16 | C | 22 | 1 |
| [56](../tools/openapi_pagina.py#L56) | `campos` | 6 | B | 12 | 4 |
| [72](../tools/openapi_pagina.py#L72) | `ejemplo` | 10 | B | 21 | 3 |
| [96](../tools/openapi_pagina.py#L96) | `_curl` | 10 | B | 15 | 5 |
| [113](../tools/openapi_pagina.py#L113) | `_operacion` | 6 | B | 25 | 5 |
| [141](../tools/openapi_pagina.py#L141) | `pagina` | 8 | B | 17 | 2 |

</details>

<details><summary><code>wizard/portal_wizard.py</code> — 4 funciones, CCN máxima 5</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [10](../wizard/portal_wizard.py#L10) | `action_grant_access` | 2 | A | 5 | 1 |
| [17](../wizard/portal_wizard.py#L17) | `action_quien_usa_el_correo` | 1 | A | 4 | 1 |
| [23](../wizard/portal_wizard.py#L23) | `_assert_user_email_uniqueness` | 5 | A | 15 | 1 |
| [42](../wizard/portal_wizard.py#L42) | `_describir_usuario` | 5 | A | 10 | 2 |

</details>

<details><summary><code>wizard/pv_adjuntar_multimedia_wizard.py</code> — 3 funciones, CCN máxima 6</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [32](../wizard/pv_adjuntar_multimedia_wizard.py#L32) | `action_adjuntar` | 2 | A | 7 | 1 |
| [40](../wizard/pv_adjuntar_multimedia_wizard.py#L40) | `_vincular_enlace` | 6 | B | 27 | 1 |
| [68](../wizard/pv_adjuntar_multimedia_wizard.py#L68) | `_confirmar_archivo_subido` | 6 | B | 9 | 1 |

</details>

<details><summary><code>wizard/pv_api_clave_wizard.py</code> — 1 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [20](../wizard/pv_api_clave_wizard.py#L20) | `action_generar` | 1 | A | 11 | 1 |

</details>

<details><summary><code>wizard/pv_cerrar_ticket_wizard.py</code> — 2 funciones, CCN máxima 15</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [49](../wizard/pv_cerrar_ticket_wizard.py#L49) | `default_get` | 13 | C | 15 | 2 |
| [65](../wizard/pv_cerrar_ticket_wizard.py#L65) | `action_confirmar` | 15 | C | 57 | 1 |

</details>

<details><summary><code>wizard/pv_concesionario_usuario_wizard.py</code> — 1 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [15](../wizard/pv_concesionario_usuario_wizard.py#L15) | `action_agregar` | 1 | A | 4 | 1 |

</details>

<details><summary><code>wizard/pv_import_maquinas.py</code> — 11 funciones, CCN máxima 16</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [31](../wizard/pv_import_maquinas.py#L31) | `_celda` | 2 | A | 2 | 2 |
| [35](../wizard/pv_import_maquinas.py#L35) | `_clave` | 1 | A | 3 | 1 |
| [41](../wizard/pv_import_maquinas.py#L41) | `_fecha` | 7 | B | 14 | 1 |
| [58](../wizard/pv_import_maquinas.py#L58) | `_indice` | 2 | A | 5 | 1 |
| [66](../wizard/pv_import_maquinas.py#L66) | `_tabla_html` | 4 | A | 8 | 4 |
| [89](../wizard/pv_import_maquinas.py#L89) | `_leer_excel` | 16 | C | 22 | 1 |
| [116](../wizard/pv_import_maquinas.py#L116) | `_clientes` | 6 | B | 7 | 2 |
| [125](../wizard/pv_import_maquinas.py#L125) | `_buscar` | 4 | A | 10 | 5 |
| [137](../wizard/pv_import_maquinas.py#L137) | `_validar_filas` | 16 | C | 54 | 1 |
| [197](../wizard/pv_import_maquinas.py#L197) | `action_preview` | 6 | B | 30 | 1 |
| [228](../wizard/pv_import_maquinas.py#L228) | `action_import` | 2 | A | 13 | 1 |

</details>

<details><summary><code>wizard/pv_liberar_maquina_wizard.py</code> — 1 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [14](../wizard/pv_liberar_maquina_wizard.py#L14) | `action_liberar` | 1 | A | 4 | 1 |

</details>

<details><summary><code>wizard/pv_sap_aviso_wizard.py</code> — 2 funciones, CCN máxima 4</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [29](../wizard/pv_sap_aviso_wizard.py#L29) | `action_buscar` | 2 | A | 22 | 1 |
| [67](../wizard/pv_sap_aviso_wizard.py#L67) | `action_usar` | 4 | A | 12 | 1 |

</details>

<details><summary><code>wizard/pv_transferir_maquina_wizard.py</code> — 1 funciones, CCN máxima 1</summary>

| Línea | Función | CCN | Rango | Líneas de código | Parámetros |
|--:|---|--:|:-:|--:|--:|
| [13](../wizard/pv_transferir_maquina_wizard.py#L13) | `action_transferir` | 1 | A | 5 | 1 |

</details>

<!-- complejidad:fin -->
