# Part of Crucianelli Posventa Module
"""La especificación OpenAPI (docs/openapi.json) coincide con la API real."""
import json

from odoo.tests import tagged

from ..tools import openapi
from .test_api_lectura import ApiCase
from .test_api_reclamos import FOTO


@tagged('post_install', '-at_install')
class TestApiOpenapi(ApiCase):

    def test_01_archivo_actualizado(self):
        self.assertEqual(
            openapi.ARCHIVO.read_text(encoding='utf-8'), openapi.texto(),
            'docs/openapi.json está desactualizado: regenerarlo como indica tools/openapi.py y commitearlo.')

    def test_02_las_mismas_rutas_que_el_codigo(self):
        documentadas = {(ruta, metodo) for ruta, metodos in openapi.RUTAS.items() for metodo in metodos}
        del_codigo = openapi.rutas_del_codigo()
        self.assertTrue(del_codigo, 'No se encontraron rutas en controllers/api.py')
        self.assertEqual(documentadas - del_codigo, set(), 'Rutas documentadas que no existen')
        self.assertEqual(del_codigo - documentadas, set(), 'Rutas sin documentar: agregarlas a tools/openapi.py')

    def test_03_las_referencias_existen(self):
        referencias = set()

        def recorrer(nodo):
            if isinstance(nodo, dict):
                if '$ref' in nodo:
                    referencias.add(nodo['$ref'].rsplit('/', 1)[1])
                for valor in nodo.values():
                    recorrer(valor)
            elif isinstance(nodo, list):
                for valor in nodo:
                    recorrer(valor)
        documento = openapi.generar()
        recorrer(documento)
        self.assertEqual(referencias - set(documento['components']['schemas']), set())
        json.dumps(documento)  # es JSON válido

    def test_04_las_respuestas_traen_los_campos_declarados(self):
        """Un campo que se agrega o se quita en api_formato.py tiene que reflejarse en la especificación."""
        numero = self.ticket_a.name
        self._post(f'/reclamos/{numero}/archivos', FOTO)
        self._post(f'/reclamos/{numero}/mensajes', {'texto': 'hola'})
        reclamo = self._datos(f'/reclamos/{numero}')
        casos = {
            'Concesionario': self._datos('/concesionario'),
            'Maquina': self._datos('/maquinas')[0],
            'MaquinaDetalle': self._datos('/maquinas/OF-API-A'),
            'Certificado': self._datos('/certificados')[0],
            'Reclamo': self._datos('/reclamos')[0],
            'ReclamoDetalle': reclamo,
            'Archivo': reclamo['archivos'][0],
            'Mensaje': reclamo['mensajes'][0],
        }
        for esquema, respuesta in casos.items():
            self.assertEqual(set(respuesta), openapi.propiedades(esquema), esquema)
