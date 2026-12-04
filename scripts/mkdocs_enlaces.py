"""Hook de MkDocs: pasa a GitHub los enlaces que salen de docs/ hacia el código.

Los documentos enlazan archivos del módulo con rutas relativas (`../models/pv_ticket.py#L10`), que en GitHub
funcionan pero en el sitio no existen.
"""
import re

ENLACE = re.compile(r'\]\(\.\./([^)\s]+)\)')


def on_page_markdown(markdown, page, config, files):
    base = f'{config["repo_url"].rstrip("/")}/blob/master'
    return ENLACE.sub(rf']({base}/\1)', markdown)
