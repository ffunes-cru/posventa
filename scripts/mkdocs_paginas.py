"""Páginas del sitio de documentación que se arman al generarlo (plugin gen-files, ver mkdocs.yml).

- index.md: el README, con los enlaces `docs/x.md` pasados a `x.md`.
- codigo/: una página por archivo Python de CARPETAS, con sus docstrings (mkdocstrings), y el índice.

Nada de esto se guarda en git: un archivo Python nuevo aparece solo en el sitio.
"""
from pathlib import Path

import mkdocs_gen_files

RAIZ = Path(__file__).resolve().parent.parent
CARPETAS = {
    'models': 'Modelos',
    'controllers': 'Controladores',
    'wizard': 'Asistentes',
    'tools': 'Herramientas',
}

with mkdocs_gen_files.open('index.md', 'w') as salida:
    salida.write((RAIZ / 'README.md').read_text(encoding='utf-8').replace('](docs/', ']('))

indice = []
for carpeta, titulo in CARPETAS.items():
    indice.append(f'- {titulo}')
    for archivo in sorted((RAIZ / carpeta).glob('*.py')):
        if archivo.name == '__init__.py':
            continue
        pagina = f'{carpeta}/{archivo.stem}.md'
        with mkdocs_gen_files.open(f'codigo/{pagina}', 'w') as salida:
            salida.write(f'# `{carpeta}/{archivo.name}`\n\n::: {carpeta}.{archivo.stem}\n')
        indice.append(f'    - [{archivo.name}]({pagina})')

with mkdocs_gen_files.open('codigo/INDICE.md', 'w') as salida:
    salida.write('\n'.join(indice) + '\n')
