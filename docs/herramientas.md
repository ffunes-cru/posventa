# Herramientas de desarrollo

Comandos para trabajar en el módulo y cómo se genera este sitio.

## Comandos frecuentes

Opciones explicadas en [Línea de comandos](odoo.md#línea-de-comandos).

```bash
# Actualizar el módulo después de cambiar código (y reiniciar el servidor)
./odoo-bin -d <base> -u posventa --stop-after-init

# Tests del módulo (usar una base de prueba, nunca la de producción)
./odoo-bin -d <base_de_prueba> -u posventa --test-tags=/posventa --stop-after-init --http-port=8071

# Un solo test
./odoo-bin -d <base_de_prueba> --test-tags=/posventa:TestPortalPosventa.test_01_paginas_y_aislamiento --stop-after-init --http-port=8071

# Regenerar docs/referencia.md (el test test_documentacion falla si quedó desactualizado)
./odoo-bin shell -d <base_de_prueba> --no-http <<< "from odoo.addons.posventa.tools.documentacion import escribir; escribir(env)"

# Regenerar docs/openapi.json, la especificación de la API (el test test_api_openapi falla si quedó desactualizada)
./odoo-bin shell -d <base_de_prueba> --no-http <<< "from odoo.addons.posventa.tools.openapi import escribir; escribir()"
```

Los tests de navegador (`start_tour`) necesitan Chrome o Chromium instalado.

## Sitio de documentación (Sphinx)

[Sphinx](https://www.sphinx-doc.org/) es la herramienta con la que Odoo arma su propia documentación. Acá genera
un sitio web navegable, con buscador, que junta en un solo lugar:

- estos documentos, con sus diagramas;
- la **referencia del código**: una página por archivo Python de `models/`, `controllers/`, `wizard/` y `tools/`.
  De cada función muestra la firma, el docstring, el código y un **grafo de llamadas**.

Está publicado en <https://ffunes-cru.github.io/posventa/>: se vuelve a generar y publicar con cada cambio en
`master` (`.github/workflows/docs.yml`). No se guarda en git.

Para verlo en local antes de subir un cambio. No necesita Odoo instalado, porque lee el código sin importarlo:

```bash
# Una vez: instalar Graphviz, que dibuja los grafos (Arch: pacman -S graphviz; Debian/Ubuntu: apt install graphviz)
# Desde la carpeta del módulo:
uv run --no-project --with-requirements docs/requirements.txt sphinx-build -W --keep-going docs docs/_build/html
# Abrir docs/_build/html/index.html en el navegador
```

Sin `uv`: `pip install -r docs/requirements.txt` en un entorno virtual aparte y después el mismo `sphinx-build`.

| Archivo | Qué hace |
|---|---|
| `docs/conf.py` | Configuración del sitio. |
| `docs/index.md` | Portada (el `README.md`) y menú. Un documento nuevo de `docs/` se agrega a mano en el `toctree` que corresponda. |
| `docs/_ext/odoo_codigo.py` | Extensión propia: arma las páginas de código y los grafos. Un archivo Python nuevo aparece solo. |
| `docs/requirements.txt` | Paquetes que hacen falta para generarlo. |

La opción `-W` hace fallar la generación ante cualquier advertencia, por ejemplo un enlace roto entre documentos.
El CI la corre en cada push (job `documentacion`), así que el error aparece en la PR.

### Grafos de llamadas

El grafo de una función muestra a la izquierda quién la llama y a la derecha a quién llama, hasta dos niveles.
Cada caja lleva a esa función.

| En el grafo | Qué es |
|---|---|
| Caja violeta | La función que se está viendo. |
| Caja gris | Otra función del módulo. |
| Nota amarilla | Algo de Odoo que la llama sin que figure en el código Python: un botón de una vista, un cron, una acción de servidor, una ruta HTTP, un campo calculado, un decorador del ORM (`depends`, `constrains`, `onchange`) o un `orm.call` del JS. |
| Línea punteada | Llamada supuesta por el nombre del método. |

Los grafos salen de leer el código, las vistas y el JS, sin ejecutarlos. La extensión sabe de qué modelo es
`self`, un bucle sobre `self`, `self.env['modelo']` y un campo relacional (`self.maquina_id.metodo()`). Cuando no
lo sabe (un parámetro, por ejemplo), enlaza la llamada solo si en todo el módulo hay un único método con ese
nombre, y la dibuja punteada. Si hay más de uno, no dibuja nada.

**Qué no muestran:**

- las llamadas al propio Odoo (`write`, `search`…) y a `super()`;
- las que se arman en tiempo de ejecución (`getattr(self, nombre)`);
- el código JS, que no tiene páginas propias: solo aparece como origen de un `orm.call`.

La lista completa de botones, crons y llamadas del JS, leída del Odoo instalado y no del código, está en la
[referencia generada](referencia.md#puntos-de-entrada).

## Ver también

- [Conceptos de Odoo](odoo.md): línea de comandos y tests.
- [Sphinx](https://www.sphinx-doc.org/es/master/) · [MyST, Markdown para Sphinx](https://myst-parser.readthedocs.io/) · [Graphviz](https://graphviz.org/)
