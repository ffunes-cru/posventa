"""Sitio de documentación (Sphinx): los documentos de docs/ más la referencia del código con grafos de llamadas.

Cómo generarlo: docs/herramientas.md, "Sitio de documentación". Necesita Graphviz (el programa `dot`).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / '_ext'))

project = 'Posventa Crucianelli'
author = 'Crucianelli'
copyright = '2026, Crucianelli'
language = 'es'

extensions = [
    'myst_parser',            # los documentos son Markdown, los mismos que se leen en GitHub
    'sphinxcontrib.mermaid',  # diagramas ```mermaid
    'odoo_codigo',            # docs/_ext/odoo_codigo.py: páginas de código y grafos de llamadas
]

# --- Markdown ---
source_suffix = {'.md': 'markdown'}
exclude_patterns = ['_build', '_ext', 'requirements.txt']
myst_enable_extensions = ['colon_fence', 'deflist', 'attrs_inline']
# Anclas de los títulos como las de GitHub, para que los enlaces #sección sirvan en los dos lados
myst_heading_anchors = 4
myst_fence_as_directive = ['mermaid']
# myst.header: documentos generados que no empiezan en un título de nivel 1. highlighting_failure: ejemplos
# de JSON abreviados con "..." que el resaltador no reconoce (se muestran igual)
suppress_warnings = ['myst.header', 'misc.highlighting_failure']

# --- Código ---
codigo_carpetas = {
    'models': 'Modelos',
    'controllers': 'Controladores',
    'wizard': 'Asistentes',
    'tools': 'Herramientas',
}
codigo_repo_url = 'https://github.com/ffunes-cru/posventa'
codigo_rama = 'master'
graphviz_output_format = 'svg'
add_module_names = False
toc_object_entries_show_parents = 'hide'

# --- Aspecto ---
html_theme = 'furo'
html_title = project
html_baseurl = 'https://ffunes-cru.github.io/posventa/'
html_static_path = ['_static']
html_css_files = ['sitio.css']
# Colores de Odoo: violeta para la marca, verde azulado para los enlaces
html_theme_options = {
    'source_repository': codigo_repo_url,
    'source_branch': codigo_rama,
    'source_directory': 'docs/',
    'navigation_with_keys': True,
    'light_css_variables': {
        'color-brand-primary': '#714B67',
        'color-brand-content': '#017E84',
    },
    'dark_css_variables': {
        'color-brand-primary': '#C9A0BD',
        'color-brand-content': '#4FC3C9',
    },
}
