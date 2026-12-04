# Part of Crucianelli Posventa Module
"""Documentación pública de la API de posventa, servida por Odoo.

- `/posventa/api/v1/doc`: la página para quien integra el sistema de un concesionario.
- `/posventa/api/v1/openapi.json`: la especificación, para Postman o para generar un cliente.

Son públicas a propósito: no muestran ningún dato, solo la misma especificación que está en el repositorio
(tools/openapi.py). Por eso van en un controlador aparte del de la API, que exige clave en todas sus rutas.
"""
from odoo import http
from odoo.http import request

from ..tools import openapi
from ..tools.openapi_pagina import pagina


class PosventaApiDoc(http.Controller):

    @http.route(f'{openapi.RAIZ}/doc', type='http', auth='public', methods=['GET'])
    def doc(self, **kw):
        base = request.httprequest.url_root.rstrip('/') + openapi.RAIZ
        html = request.env['ir.qweb']._render('posventa.api_doc', pagina(openapi.generar(), base))
        return request.make_response(f'<!DOCTYPE html>\n{html}', headers=[('Content-Type', 'text/html; charset=utf-8')])

    @http.route(f'{openapi.RAIZ}/openapi.json', type='http', auth='public', methods=['GET'])
    def especificacion(self, **kw):
        return request.make_json_response(openapi.generar())
