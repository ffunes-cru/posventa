# Part of Crucianelli Posventa Module
"""API de posventa: traslados entre concesionarios y solicitud de liberación."""
from odoo.tests import tagged

from .test_api_lectura import RAIZ, ApiCase


@tagged('post_install', '-at_install')
class TestApiTraslados(ApiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.santa_fe = cls.env.ref('base.state_ar_s')
        cls.cordoba = cls.env.ref('base.state_ar_x')
        # Sin reclamos: un traslado aceptado descarta los borradores de la máquina
        cls.maquina = cls._crear_maquina('OF-API-TRASLADO', cls.concesionario_a)

    def _proponer(self, of='OF-API-TRASLADO', clave=None, **cambios):
        datos = dict({'concesionario_id': self.concesionario_b.id, 'provincia_id': self.cordoba.id, 'ciudad': 'Río Cuarto'},
                     **cambios)
        return self._post(f'/maquinas/{of}/traslado', {k: v for k, v in datos.items() if v is not None}, clave)

    def _resolver(self, accion, clave, of='OF-API-TRASLADO'):
        return self._post(f'/maquinas/{of}/traslado/{accion}', clave=clave)

    def test_01_destinos(self):
        concesionarios = {c['nombre']: c for c in self._datos('/concesionarios')}
        self.assertTrue(concesionarios['Concesionario A (Rosario)']['propio'])
        self.assertEqual(concesionarios['Concesionario B (Córdoba)'], {
            'id': self.concesionario_b.id, 'nombre': 'Concesionario B (Córdoba)', 'propio': False})
        provincias = {p['nombre']: p for p in self._datos('/provincias')}
        self.assertEqual(provincias[self.cordoba.name], {'id': self.cordoba.id, 'codigo': 'X', 'nombre': self.cordoba.name})
        self.assertEqual(len(provincias), 24)

    def test_02_proponer_y_aceptar(self):
        respuesta = self._proponer()
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        datos = respuesta.json()['datos']
        self.assertEqual(datos['estado'], 'pendiente')
        self.assertEqual(datos['traslado_pendiente'], {
            'destino': 'Concesionario B (Córdoba)', 'ciudad': 'Río Cuarto', 'provincia': self.cordoba.name, 'soy_destino': False})
        self.assertTrue(self._datos('/maquinas/OF-API-TRASLADO', self.clave_b)['traslado_pendiente']['soy_destino'])

        aceptada = self._resolver('aceptar', self.clave_b)
        self.assertEqual(aceptada.status_code, 200, aceptada.text)
        datos = aceptada.json()['datos']
        self.assertEqual((datos['estado'], datos['concesionario'], datos['ciudad']),
                         ('liberada', 'Concesionario B (Córdoba)', 'Río Cuarto'))
        self.assertIsNone(datos['traslado_pendiente'])
        self.assertEqual(self.maquina.concesionario_id, self.concesionario_b)
        # El origen deja de verla
        self._assert_error(self._get('/maquinas/OF-API-TRASLADO'), 404, 'no_encontrado')

    def test_03_rechazar(self):
        self._proponer()
        rechazada = self._resolver('rechazar', self.clave_b)
        self.assertEqual(rechazada.status_code, 200, rechazada.text)
        self.assertEqual(rechazada.json()['datos'], {'of': 'OF-API-TRASLADO', 'traslado': 'rechazado'})
        self._assert_error(self._get('/maquinas/OF-API-TRASLADO', self.clave_b), 404, 'no_encontrado')
        self.assertEqual(self._datos('/maquinas/OF-API-TRASLADO')['estado'], 'stock')

    def test_04_cancelar(self):
        self._proponer()
        cancelada = self._resolver('cancelar', self.clave_a)
        self.assertEqual(cancelada.json()['datos']['estado'], 'stock')
        self._assert_error(self._resolver('cancelar', self.clave_a), 422, 'datos_invalidos')  # ya no hay traslado

    def test_05_cada_uno_lo_suyo(self):
        """Solo el destino acepta o rechaza; solo el origen cancela."""
        self._proponer()
        self._assert_error(self._resolver('aceptar', self.clave_a), 403, 'sin_permiso')
        self._assert_error(self._resolver('rechazar', self.clave_a), 403, 'sin_permiso')
        self._assert_error(self._resolver('cancelar', self.clave_b), 403, 'sin_permiso')
        self._assert_error(self._resolver('inventada', self.clave_a), 404, 'no_encontrado')
        self.assertEqual(self.maquina.estado, 'pendiente')
        self.assertEqual(self.maquina.concesionario_id, self.concesionario_a)

    def test_06_propuestas_invalidas(self):
        for cambios in ({'concesionario_id': self.concesionario_a.id}, {'concesionario_id': 999999999},
                        {'concesionario_id': None}, {'concesionario_id': 'B'}, {'provincia_id': None},
                        {'provincia_id': 999999999}, {'ciudad': None}, {'ciudad': '  '}, {'estado': 'vendida'}):
            self._assert_error(self._proponer(**cambios), 422, 'datos_invalidos')
        self.env['pv.maquina'].create({'tipo': 'gringa', 'of': 'OF-API-LIB', 'concesionario_id': self.concesionario_a.id})
        self._assert_error(self._proponer(of='OF-API-LIB'), 422, 'datos_invalidos')  # solo desde STOCK
        self._assert_error(self._proponer(of='OF-API-B'), 404, 'no_encontrado')     # máquina de otro
        self._assert_error(self._proponer(clave=self.clave_b), 404, 'no_encontrado')
        self.assertEqual(self.maquina.estado, 'stock')

    def test_10_solicitar_liberacion(self):
        ruta = '/maquinas/OF-API-TRASLADO/liberacion'
        for datos in ({}, {'motivo': ''}, {'motivo': 5}, {'motivo': 'x', 'aprobar': True}):
            self._assert_error(self._post(ruta, datos), 422, 'datos_invalidos')
        respuesta = self._post(ruta, {'motivo': 'Canje de unidad'})
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        self.assertTrue(respuesta.json()['datos']['liberacion_solicitada'])
        self.assertFalse(respuesta.json()['datos']['puede']['trasladar'], 'Con una liberación pedida no se traslada')
        self.assertEqual(self.maquina.liberacion_motivo, 'Canje de unidad')
        self.assertEqual(self.maquina.estado, 'stock', 'Pedirla no libera: la aprueba el admin')
        self._assert_error(self._post(ruta, {'motivo': 'otra vez'}), 422, 'datos_invalidos')
        self._assert_error(self._post(ruta, {'motivo': 'x'}, self.clave_b), 404, 'no_encontrado')
        self._assert_error(self._proponer(), 422, 'datos_invalidos')

    def test_20_todas_piden_clave(self):
        for ruta in ('/concesionarios', '/provincias'):
            self._assert_error(self.url_open(f'{RAIZ}{ruta}'), 401, 'no_autenticado')
        for ruta in ('/traslado', '/traslado/aceptar', '/liberacion'):
            self._assert_error(self.url_open(f'{RAIZ}/maquinas/OF-API-TRASLADO{ruta}', data='{}',
                                             headers={'Content-Type': 'application/json'}), 401, 'no_autenticado')
