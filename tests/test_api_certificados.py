# Part of Crucianelli Posventa Module
"""API de posventa: carga de certificados (POST /maquinas/<OF>/certificados)."""
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import DUMMY_PDF_BASE64
from .test_api_lectura import RAIZ, ApiCase


@tagged('post_install', '-at_install')
class TestApiCertificados(ApiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.nueva = cls.env['pv.maquina'].create({'tipo': 'gringa', 'of': 'OF-API-NUEVA', 'concesionario_id': cls.concesionario_a.id})

    def _cargar(self, of='OF-API-NUEVA', clave=None, **datos):
        datos = dict({'tipo': 'fru', 'archivo': {'nombre': 'fru.pdf', 'contenido': DUMMY_PDF_BASE64}}, **datos)
        return self._post(f'/maquinas/{of}/certificados', {k: v for k, v in datos.items() if v is not None}, clave)

    def test_01_carga_el_fru(self):
        respuesta = self._cargar(observaciones='Llegó sin daños')
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        datos = respuesta.json()['datos']
        self.assertEqual((datos['tipo'], datos['of'], datos['estado']), ('fru', 'OF-API-NUEVA', 'vigente'))
        self.assertEqual(datos['fecha'], str(fields.Date.today()))
        self.assertEqual(datos['observaciones'], 'Llegó sin daños')
        certificado = self.nueva.certificado_ids
        self.assertEqual(certificado.id, datos['id'])
        self.assertEqual(certificado.concesionario_id, self.concesionario_a)
        self.assertEqual(certificado.archivo.decode(), DUMMY_PDF_BASE64)
        self.assertEqual(self.nueva.estado, 'stock')
        self.assertEqual(self._datos(f"/certificados/{datos['id']}"), datos)

    def test_02_secuencia_completa(self):
        for tipo in ('fru', 'feu', 'cpm'):
            respuesta = self._cargar(tipo=tipo, archivo={'nombre': f'{tipo}.pdf', 'contenido': DUMMY_PDF_BASE64})
            self.assertEqual(respuesta.status_code, 201, respuesta.text)
        self.assertEqual(self.nueva.estado, 'vendida')
        self.assertEqual(self._datos('/maquinas/OF-API-NUEVA')['tiene'], {'fru': True, 'feu': True, 'cpm': True})

    def test_03_reglas_del_modelo(self):
        """Las mismas validaciones que el portal, con su mensaje."""
        respuesta = self._cargar(tipo='cpm')  # fuera de orden
        self._assert_error(respuesta, 422, 'datos_invalidos')
        self.assertIn('FRU', respuesta.json()['error']['mensaje'])
        self._assert_error(self._cargar(of='OF-API-A'), 422, 'datos_invalidos')  # ya tiene FRU
        self._assert_error(self._cargar(fecha=str(fields.Date.today() + timedelta(days=1))), 422, 'datos_invalidos')
        self._assert_error(self._cargar(archivo={'nombre': 'fru.exe', 'contenido': DUMMY_PDF_BASE64}), 422, 'datos_invalidos')
        self.assertFalse(self.nueva.certificado_ids, 'Un pedido rechazado no deja nada cargado')
        self.assertEqual(self.nueva.estado, 'liberada')

    def test_04_datos_mal_formados(self):
        for datos in (
            {'tipo': 'inventado'}, {'tipo': None}, {'tipo': 5},
            {'fecha': '04/12/2026'}, {'fecha': 20261204},
            {'archivo': None}, {'archivo': 'fru.pdf'},
            {'archivo': {'nombre': 'fru.pdf', 'contenido': 'esto no es base64 !!'}},
            {'archivo': {'nombre': 'fru.pdf', 'contenido': ''}},
            {'archivo': {'nombre': '', 'contenido': DUMMY_PDF_BASE64}},
            {'observaciones': ['una lista']},
        ):
            self._assert_error(self._cargar(**datos), 422, 'datos_invalidos')
        cabecera = {'Authorization': f'Bearer {self.clave_a}', 'Content-Type': 'application/json'}
        for crudo in ('esto no es json', '[1, 2]', '"texto"'):
            self._assert_error(self.url_open(f'{RAIZ}/maquinas/OF-API-NUEVA/certificados', data=crudo, headers=cabecera),
                               422, 'datos_invalidos')
        self.assertFalse(self.nueva.certificado_ids)

    def test_05_maquina_de_otro_concesionario(self):
        self._assert_error(self._cargar(of='OF-API-NUEVA', clave=self.clave_b), 404, 'no_encontrado')
        self._assert_error(self._cargar(of='NO-EXISTE'), 404, 'no_encontrado')
        self.assertFalse(self.nueva.certificado_ids)

    def test_06_maquina_que_le_proponen_trasladar(self):
        """El destino de un traslado pendiente ve la máquina, pero todavía no es suya: no le carga certificados."""
        self._cargar()
        self.nueva.with_user(self.user_concesionario_a)._iniciar_transferencia(
            self.concesionario_b, self.env.ref('base.state_ar_x'), 'Córdoba')
        self.assertEqual(self._datos('/maquinas/OF-API-NUEVA', self.clave_b)['estado'], 'pendiente')
        self._assert_error(self._cargar(tipo='feu', clave=self.clave_b), 422, 'datos_invalidos')
        self.assertEqual(self.nueva.certificado_ids.mapped('tipo'), ['fru'])

    def test_07_pide_clave(self):
        respuesta = self.url_open(f'{RAIZ}/maquinas/OF-API-NUEVA/certificados', data='{}',
                                  headers={'Content-Type': 'application/json'})
        self._assert_error(respuesta, 401, 'no_autenticado')
