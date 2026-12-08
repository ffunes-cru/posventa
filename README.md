# Posventa Crucianelli

Módulo de Odoo 19 para gestionar el servicio de posventa de Crucianelli: las máquinas que salen de fábrica,
los certificados que el concesionario carga (FRU, FEU, CPM) y los reclamos de garantía.

- **Concesionarios** (usuarios portal) trabajan desde la web en `/my/posventa`: ven sus máquinas, cargan
  certificados, piden traslados y crean reclamos con fotos y videos.
- **Staff de Crucianelli** (usuarios internos) atiende los reclamos desde el backend de Odoo: los toma,
  carga medidas, los acepta o rechaza y los cierra con los datos de garantía y SAP.
- **Administrador de Posventa** configura todo: concesionarios y su acceso, catálogos, importación de
  máquinas, liberaciones y ajustes.

El concesionario es la empresa (`res.partner`) marcada como tal por el módulo `concesionarios`, del que posventa
depende: tiene que estar en el `addons_path`.

## Documentación

Está separada según quién la lee. Las guías de uso y de administración son tutoriales paso a paso; la parte de
desarrollo explica el diseño y se apoya en el código.

| Para quién | Qué hay |
|---|---|
| Quien usa el módulo | [Conceptos](docs/conceptos.md): el negocio y el glosario. Tutoriales del [concesionario](docs/uso/concesionario/index.md) y del [Staff](docs/uso/staff/index.md). |
| Quien lo administra | [Administración](docs/administracion/index.md): accesos, importación de máquinas, catálogos, ajustes, claves de la API, Google Drive, SAP y problemas comunes. |
| Quien integra un sistema | [API](docs/api.md): reglas, rutas y errores. |
| Quien lo mantiene | [Arquitectura](docs/arquitectura.md), [Flujos](docs/flujos.md), [Seguridad](docs/seguridad.md), [Conceptos de Odoo](docs/odoo.md), [Recetas](docs/recetas.md), [Despliegue](docs/despliegue.md), [Herramientas](docs/herramientas.md), [Mantenibilidad](docs/mantenibilidad.md) y [Referencia](docs/referencia.md). |

El [sitio de documentación](https://ffunes-cru.github.io/posventa/) junta todo con buscador y agrega la referencia del código, con un grafo de llamadas por
función. Se genera con Sphinx: ver [Herramientas](docs/herramientas.md#sitio-de-documentación-sphinx).

## Inicio rápido

```bash
# Instalar o actualizar (y reiniciar el servidor)
./odoo-bin -d <base> -u posventa --stop-after-init

# Correr los tests del módulo
./odoo-bin -d <base> -u posventa --test-tags=/posventa --stop-after-init --http-port=8071

# Generar el sitio de documentación (abrir docs/_build/html/index.html)
uv run --no-project --with-requirements docs/requirements.txt sphinx-build -W --keep-going docs docs/_build/html
```

Requisitos: `openpyxl` (importación de máquinas desde Excel) y, si los videos se guardan en Google Drive, el
programa `rclone` instalado en el servidor. La conexión con Drive se configura desde Ajustes (ver
[Conectar Google Drive](docs/administracion/google_drive.md)). Para subirlo a un servidor, ver [Despliegue](docs/despliegue.md).
