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

Leer en este orden. Los diagramas son [Mermaid](https://mermaid.js.org/): GitHub, GitLab y VS Code
(con la extensión *Markdown Preview Mermaid Support*) los dibujan solos.

| Documento | Para qué |
|---|---|
| [Conceptos](docs/conceptos.md) | El negocio en palabras simples y el glosario (OF, FRU, FEU, CPM, T1…). Empezar acá. |
| [Conceptos de Odoo](docs/odoo.md) | Las piezas de Odoo que usa el módulo (permisos, reglas, campos related, crons…), explicadas con ejemplos y con enlaces a la documentación oficial. |
| [Arquitectura](docs/arquitectura.md) | Cómo está armado el módulo, qué hace cada archivo y cómo viaja un pedido. |
| [Flujos](docs/flujos.md) | Estados de ticket, máquina y certificado, y qué acción los cambia. |
| [Seguridad](docs/seguridad.md) | Quién ve y hace qué, y cómo diagnosticar un error de acceso. |
| [API](docs/api.md) | La API para los sistemas de los concesionarios: reglas, rutas y errores. |
| [Operación](docs/operacion.md) | Ajustes, tareas programadas, Google Drive, comandos y problemas comunes. |
| [Despliegue](docs/despliegue.md) | Flujo de staging y producción, CI/CD con GitHub Actions y checklist de prueba. |
| [Recetas](docs/recetas.md) | Paso a paso para los cambios más habituales. |
| [Mantenibilidad](docs/mantenibilidad.md) | Complejidad ciclomática y cobertura de tests función por función, puntos críticos y mejoras priorizadas. La parte de métricas es **generada** con `tools/complejidad.py`. |
| [Referencia](docs/referencia.md) | **Generada** desde Odoo: todos los modelos y campos, permisos y quién llama a cada método. |
| Sitio de documentación | **Generado** con MkDocs: estos documentos y la referencia del código (los docstrings de cada archivo Python) en un sitio con buscador. Ver [Operación](docs/operacion.md#sitio-de-documentación-mkdocs). |

## Inicio rápido

```bash
# Instalar o actualizar (y reiniciar el servidor)
./odoo-bin -d <base> -u posventa --stop-after-init

# Correr los tests del módulo
./odoo-bin -d <base> -u posventa --test-tags=/posventa --stop-after-init --http-port=8071

# Ver el sitio de documentación en http://127.0.0.1:8000
uv run --no-project --with-requirements scripts/mkdocs_requisitos.txt mkdocs serve
```

Requisitos: `openpyxl` (importación de máquinas desde Excel) y, si los videos se guardan en Google Drive, el
programa `rclone` instalado en el servidor. La conexión con Drive se configura desde Ajustes (ver
[Operación](docs/operacion.md#google-drive)). Para subirlo a un servidor, ver [Despliegue](docs/despliegue.md).
