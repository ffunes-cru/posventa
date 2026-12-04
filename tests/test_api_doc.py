# Part of Crucianelli Posventa Module
"""Página pública de documentación de la API (/posventa/api/v1/doc) y su especificación."""
import html

from odoo.tests import HttpCase, tagged

from ..tools import openapi
from ..tools.openapi_pagina import campos, describir, ejemplo, pagina

RAIZ = '/posventa/api/v1'


@tagged('post_install', '-at_install')
class TestApiDoc(HttpCase):

    def test_01_la_pagina_abre_sin_sesion(self):
        respuesta = self.url_open(f'{RAIZ}/doc')
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.text.startswith('<!DOCTYPE html>'))
        self.assertIn('text/html', respuesta.headers['Content-Type'])
        texto = html.unescape(respuesta.text)
        for ruta, metodos in openapi.RUTAS.items():
            for definicion in metodos.values():
                self.assertIn(definicion['resumen'], texto, ruta)
        for esquema in openapi.ESQUEMAS:
            self.assertIn(f'id="esquema-{esquema}"', respuesta.text)
        # Los ejemplos apuntan al servidor que sirve la página
        self.assertIn(f'{self.base_url()}{RAIZ}/maquinas/<of>', texto)

    def test_02_la_especificacion_es_publica_y_es_la_generada(self):
        respuesta = self.url_open(f'{RAIZ}/openapi.json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), openapi.generar())

    def test_03_la_api_sigue_pidiendo_clave(self):
        """La documentación es pública; las rutas de la API, no."""
        self.assertEqual(self.url_open(f'{RAIZ}/maquinas').status_code, 401)
        self.assertEqual(self.url_open(f'{RAIZ}/concesionario').status_code, 401)

    def test_04_no_usa_sesion_ni_muestra_datos(self):
        self.env['pv.concesionario'].create({
            'name': 'CONCESIONARIO-SECRETO', 'partner_id': self.env['res.partner'].create({'name': 'Empresa'}).id})
        self.authenticate('admin', 'admin')
        self.assertNotIn('CONCESIONARIO-SECRETO', self.url_open(f'{RAIZ}/doc').text)

    def test_10_armado_de_la_pagina(self):
        documento = openapi.generar()
        datos = pagina(documento, 'https://servidor/posventa/api/v1')
        self.assertEqual([g['nombre'] for g in datos['grupos']], openapi.GRUPOS)
        operaciones = {(op['metodo'], op['ruta']): op for g in datos['grupos'] for op in g['operaciones']}
        self.assertEqual({(m.upper(), r) for r, ms in openapi.RUTAS.items() for m in ms}, set(operaciones))
        self.assertEqual(len({op['ancla'] for op in operaciones.values()}), len(operaciones), 'Anclas únicas')

        crear = operaciones['POST', '/maquinas/{of}/reclamos']
        self.assertIn('Idempotency-Key', [p['nombre'] for p in crear['parametros']])
        self.assertIn('archivos[].nombre', [c['nombre'] for c in crear['cuerpo']['campos']])
        self.assertIn('curl -X POST "https://servidor/posventa/api/v1/maquinas/<of>/reclamos"', crear['curl'])
        self.assertIn('-H "Authorization: Bearer <clave>"', crear['curl'])
        self.assertIn('"descripcion": "Faltan los bulones de la tolva"', crear['curl'])
        self.assertEqual([r['estado'] for r in crear['respuestas']], ['200', '201', '401', '403', '404', '422'])

        fragmento = operaciones['POST', '/reclamos/{numero}/archivos_pesados']
        self.assertIn('?subida=<subida>&nombre=<nombre>&fragmento=<fragmento>', fragmento['curl'])
        self.assertIn('--data-binary @<archivo>', fragmento['curl'])
        lista = operaciones['GET', '/maquinas']
        self.assertTrue(lista['curl'].startswith('curl "https://servidor'))
        self.assertTrue(lista['respuestas'][0]['paginada'])
        self.assertEqual((lista['respuestas'][0]['tipo'], lista['respuestas'][0]['ref']), ('lista de Maquina', 'Maquina'))

    def test_11_tipos_campos_y_ejemplos(self):
        documento = openapi.generar()
        self.assertEqual(describir({'type': 'string', 'format': 'date', 'nullable': True}), ('fecha (AAAA-MM-DD) o null', None))
        self.assertEqual(describir({'type': 'string', 'enum': ['a', 'b']}), ('uno de: a, b', None))
        self.assertEqual(describir(openapi.ref('Maquina')), ('Maquina', 'Maquina'))
        nombres = [c['nombre'] for c in campos(openapi.ref('MaquinaDetalle'), documento)]
        for nombre in ('of', 'tiene.fru', 'traslado_pendiente.soy_destino', 'proximo_certificado.tipo', 'certificados',
                       'reclamos[].numero', 'puede.trasladar'):
            self.assertIn(nombre, nombres)
        self.assertEqual(ejemplo(openapi.ARCHIVO_BASE64, documento), {'nombre': 'texto', 'contenido': '<base64>'})
        self.assertEqual(ejemplo(openapi.lista(openapi.FECHA), documento), ['2026-01-31'])
