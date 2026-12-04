# Part of Crucianelli Posventa Module
"""API de posventa: archivos pesados por fragmentos (la misma subida del portal, controllers/multimedia.py)."""
import os
import shutil
import uuid
from unittest.mock import patch

from odoo.tests import tagged

from ..models.pv_ticket_multimedia import get_staging_root
from .test_api_lectura import RAIZ, ApiCase

FRAGMENTO = 1024  # posventa.chunk_size_kb = 1


@tagged('post_install', '-at_install')
class TestApiArchivosPesados(ApiCase):

    def setUp(self):
        super().setUp()
        parametros = self.env['ir.config_parameter']
        parametros.set_param('posventa.storage_mode', 'drive')
        parametros.set_param('posventa.chunk_size_kb', 1)
        # El cron de Drive no corre en los tests: la subida solo lo encola
        patcher = patch('odoo.addons.base.models.ir_cron.IrCron._trigger')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.contenido = os.urandom(2500)  # tres fragmentos: 1024 + 1024 + 452

    def _fragmento(self, subida, indice, datos, ticket=None, clave=None, **cambios):
        ticket = ticket or self.ticket_a
        self.addCleanup(shutil.rmtree, os.path.join(get_staging_root(), f'api-{ticket.id}-{subida}'), True)
        parametros = dict({'subida': subida, 'nombre': 'video.mp4', 'fragmento': indice, 'fragmentos': 3,
                           'bytes': len(self.contenido)}, **cambios)
        consulta = '&'.join(f'{k}={v}' for k, v in parametros.items() if v is not None)
        return self.url_open(f'{RAIZ}/reclamos/{ticket.name}/archivos_pesados?{consulta}', data=datos, headers={
            'Authorization': f'Bearer {clave or self.clave_a}', 'Content-Type': 'application/octet-stream'})

    def _subir(self, subida=None, **cambios):
        subida = subida or uuid.uuid4().hex
        respuestas = [self._fragmento(subida, i, self.contenido[i * FRAGMENTO:(i + 1) * FRAGMENTO], **cambios)
                      for i in range(3)]
        return respuestas

    def test_01_sube_un_archivo_en_tres_fragmentos(self):
        primero, segundo, ultimo = self._subir()
        for i, respuesta in enumerate((primero, segundo)):
            self.assertEqual(respuesta.status_code, 200, respuesta.text)
            self.assertEqual(respuesta.json()['datos'], {'estado': 'fragmento_recibido', 'fragmento': i, 'fragmentos': 3})
        self.assertEqual(ultimo.status_code, 201, ultimo.text)
        datos = ultimo.json()['datos']
        self.assertEqual((datos['estado'], datos['almacenamiento']), ('completo', 'drive'))
        self.assertEqual((datos['archivo']['nombre'], datos['archivo']['bytes'], datos['archivo']['estado']),
                         ('video.mp4', 2500, 'procesando'))
        multimedia = self.ticket_a.multimedia_ids
        self.assertEqual(multimedia.id, datos['archivo']['id'])
        self.assertEqual(multimedia.usuario_id, self.user_concesionario_a)
        with open(multimedia.staging_path, 'rb') as archivo:
            self.assertEqual(archivo.read(), self.contenido, 'El archivo armado es igual al original')
        self.assertEqual(self._datos(f'/reclamos/{self.ticket_a.name}')['archivos_pesados'], [datos['archivo']])
        # Con un archivo pesado ya se puede enviar el reclamo
        self.assertEqual(self._post(f'/reclamos/{self.ticket_a.name}/enviar').status_code, 200)

    def test_02_modo_odoo_queda_como_archivo_del_reclamo(self):
        self.env['ir.config_parameter'].set_param('posventa.storage_mode', 'odoo')
        datos = self._subir()[-1].json()['datos']
        self.assertEqual(datos['almacenamiento'], 'odoo')
        descarga = self.url_open(datos['archivo']['url'], headers={'Authorization': f'Bearer {self.clave_a}'})
        self.assertEqual(descarga.content, self.contenido)
        self.assertFalse(self.ticket_a.multimedia_ids)

    def test_03_fragmentos_que_no_cierran(self):
        subida = uuid.uuid4().hex
        self._assert_error(self._fragmento(subida, 0, self.contenido[:FRAGMENTO], fragmentos=5), 422, 'datos_invalidos')
        self._assert_error(self._fragmento(subida, 3, b'x'), 422, 'datos_invalidos')            # índice fuera de rango
        self._assert_error(self._fragmento(subida, 0, self.contenido[:FRAGMENTO + 1]), 422, 'datos_invalidos')  # muy grande
        self._assert_error(self._fragmento(subida, 2, self.contenido[2 * FRAGMENTO:]), 422, 'datos_invalidos')  # faltan 0 y 1
        # Tamaño total distinto del declarado
        otra = uuid.uuid4().hex
        self._fragmento(otra, 0, self.contenido[:FRAGMENTO])
        self._fragmento(otra, 1, self.contenido[FRAGMENTO:2 * FRAGMENTO])
        self._assert_error(self._fragmento(otra, 2, b'corto'), 422, 'datos_invalidos')
        self.assertFalse(self.ticket_a.multimedia_ids)

    def test_04_parametros(self):
        for cambios in ({'subida': 'corta'}, {'subida': '../../etc/passwd'}, {'nombre': None}, {'fragmento': 'x'},
                        {'fragmentos': None}, {'bytes': -1}, {'bytes': 10 ** 13}):
            cambios = dict({'subida': uuid.uuid4().hex}, **cambios)
            subida = cambios.pop('subida')
            self._assert_error(self._fragmento(subida, 0, b'x', **cambios), 422, 'datos_invalidos')

    def test_05_el_nombre_no_sale_de_staging(self):
        subida = uuid.uuid4().hex
        self._subir(subida, nombre='..%2F..%2F..%2Ftmp%2Ffuera.mp4')
        multimedia = self.ticket_a.multimedia_ids
        self.assertEqual(multimedia.staging_path,
                         os.path.join(get_staging_root(), f'api-{self.ticket_a.id}-{subida}', 'fuera.mp4'))

    def test_06_reclamo_ajeno_o_terminado(self):
        subida = uuid.uuid4().hex
        self._assert_error(self._fragmento(subida, 0, b'x', clave=self.clave_b), 404, 'no_encontrado')
        self.assertFalse(os.path.exists(os.path.join(get_staging_root(), f'api-{self.ticket_a.id}-{subida}')))
        # La misma subida en reclamos distintos va a carpetas distintas: no se pisan
        self._fragmento(subida, 0, self.contenido[:FRAGMENTO])
        self._fragmento(subida, 0, b'B' * FRAGMENTO, ticket=self.ticket_b, clave=self.clave_b)
        with open(os.path.join(get_staging_root(), f'api-{self.ticket_a.id}-{subida}', 'part_00000'), 'rb') as parte:
            self.assertEqual(parte.read(), self.contenido[:FRAGMENTO])
        self.ticket_a.sudo().with_context(pv_transicion_estado=True).write({'estado': 'cerrado'})
        self._assert_error(self._fragmento(uuid.uuid4().hex, 0, b'x'), 422, 'datos_invalidos')

    def test_07_limites_y_clave(self):
        self.assertEqual(self._datos('/limites'), {
            'archivo_bytes': 20 * 1024 * 1024, 'fragmento_bytes': FRAGMENTO,
            'archivo_pesado_bytes': 1024 * 1024 * 1024, 'almacenamiento': 'drive'})
        self._assert_error(self.url_open(f'{RAIZ}/limites'), 401, 'no_autenticado')
        self._assert_error(self.url_open(f'{RAIZ}/reclamos/{self.ticket_a.name}/archivos_pesados?subida=12345678',
                                         data=b'x', headers={'Content-Type': 'application/octet-stream'}),
                           401, 'no_autenticado')
