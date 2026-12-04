# Part of Crucianelli Posventa Module
from datetime import date
from unittest.mock import patch

import requests

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from ..tools import sap
from .common import TestPosventaCommon

CODIGO_A, CODIGO_B = '0030000111', '0030000222'


class _Respuesta:
    def __init__(self, filas, status_code=200):
        self.status_code = status_code
        self._filas = filas

    def json(self):
        return {'value': self._filas}


@tagged('post_install', '-at_install')
class TestSap(TestPosventaCommon):
    """Consultas a SAP: el filtro del concesionario lo pone el servidor y cada fila se verifica."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.concesionario_a.codigo_sap = '30000111'
        cls.concesionario_b.codigo_sap = CODIGO_B
        parametros = cls.env['ir.config_parameter'].sudo()
        for clave, valor in ((sap.PARAM_URL, 'https://sap.example.com/'), (sap.PARAM_MANDANTE, '110'),
                             (sap.PARAM_USUARIO, 'tecnico'), (sap.PARAM_CLAVE, 'secreto')):
            parametros.set_param(clave, valor)
        cls.Consulta = cls.env['pv.sap.consulta']

    def _sap(self, filas=(), status_code=200, error=None):
        """Simula la respuesta de SAP; el mock guarda la URL y los parámetros de cada llamada."""
        return patch.object(sap.requests, 'get', side_effect=error,
                            return_value=_Respuesta(list(filas), status_code))

    def _como(self, usuario):
        return self.Consulta.with_user(usuario)

    def test_01_el_filtro_del_concesionario_lo_pone_el_servidor(self):
        with self._sap([{'Pedido': '0000000005', 'Concesionario': CODIGO_A}]) as get:
            filas = self._como(self.user_concesionario_a)._buscar_pedidos(
                desde=date(2026, 1, 1), hasta=date(2026, 3, 1), concesionario=self.concesionario_b)
        self.assertEqual([f['Pedido'] for f in filas], ['0000000005'])
        url, opciones = get.call_args.args[0], get.call_args.kwargs
        self.assertEqual(url, 'https://sap.example.com' + sap.RUTA_SERVICIO + 'Pedido')
        self.assertEqual(opciones['params']['$filter'],
                         "FechaCreacion ge 2026-01-01 and FechaCreacion le 2026-03-01 "
                         f"and Concesionario eq '{CODIGO_A}'",
                         'el concesionario pedido por parámetro se ignora: vale el del usuario')
        self.assertEqual(opciones['params']['sap-client'], '110')
        self.assertEqual(opciones['auth'], ('tecnico', 'secreto'))
        self.assertNotIn('verify', opciones, 'el certificado de SAP se verifica siempre')

    def test_02_las_filas_ajenas_se_descartan(self):
        filas_sap = [
            {'Pedido': '0000000005', 'Concesionario': CODIGO_A, '_Posicion': [
                {'Posicion': '000010', 'Concesionario': CODIGO_A},
                {'Posicion': '000020', 'Concesionario': CODIGO_B}]},
            {'Pedido': '0000000006', 'Concesionario': CODIGO_B},
        ]
        with self._sap(filas_sap), self.assertLogs('odoo.addons.posventa.models.pv_sap_consulta', 'WARNING'):
            filas = self._como(self.user_concesionario_a)._buscar_pedidos()
        self.assertEqual([f['Pedido'] for f in filas], ['0000000005'])
        self.assertEqual([p['Posicion'] for p in filas[0]['_Posicion']], ['000010'])

    def test_03_pedido_ajeno_igual_que_inexistente(self):
        with self._sap([{'Pedido': '0000000006', 'Concesionario': CODIGO_B}]), self.assertLogs(level='WARNING'):
            ajeno = self._como(self.user_concesionario_a)._leer_pedido('6')
        with self._sap([]) as get:
            inexistente = self._como(self.user_concesionario_a)._leer_pedido('7')
        self.assertIs(ajeno, False)
        self.assertIs(inexistente, False)
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"Pedido eq '0000000007' and Concesionario eq '{CODIGO_A}'")
        self.assertEqual(get.call_args.kwargs['params']['$expand'], '_Posicion,_RemitoPosicion')

    def test_04_staff_consulta_sin_filtro_o_por_concesionario(self):
        with self._sap([{'Aviso': '000300000001', 'Concesionario': CODIGO_B}]) as get:
            filas = self._como(self.user_staff)._buscar_avisos(numero='300000001')
        self.assertEqual(len(filas), 1)
        self.assertEqual(get.call_args.kwargs['params']['$filter'], "Aviso eq '000300000001'")
        with self._sap([]) as get:
            self._como(self.user_staff)._buscar_avisos(numero='300000001', concesionario=self.concesionario_b)
        self.assertIn(f"Concesionario eq '{CODIGO_B}'", get.call_args.kwargs['params']['$filter'])

    def test_05_sin_concesionario_o_sin_codigo(self):
        self.concesionario_b.codigo_sap = False
        with self._sap([]) as get:
            with self.assertRaisesRegex(UserError, 'no tiene cargado el código de cliente SAP'):
                self._como(self.user_concesionario_b)._buscar_pedidos()
            suelto = self._crear_usuario('portal_suelto', [self.group_portal])
            with self.assertRaises(AccessError):
                self._como(suelto)._buscar_pedidos()
        get.assert_not_called()

    def test_06_criterios_invalidos(self):
        consulta = self._como(self.user_concesionario_a)
        with self._sap([]) as get:
            for numero in ("1' or '1' eq '1", '12345678901', 'abc'):
                with self.assertRaisesRegex(UserError, 'no es válido'):
                    consulta._leer_pedido(numero)
            with self.assertRaisesRegex(UserError, 'no puede superar'):
                consulta._buscar_pedidos(desde=date(2024, 1, 1), hasta=date(2026, 1, 1))
            with self.assertRaisesRegex(UserError, 'posterior'):
                consulta._buscar_pedidos(desde=date(2026, 2, 1), hasta=date(2026, 1, 1))
        get.assert_not_called()
        self.assertEqual(sap.literal("O'Higgins"), "'O''Higgins'")
        with self.assertRaises(ValueError):
            sap.filtro([("Pedido eq '1' or Concesionario", 'eq', 'x')])

    def test_07_registro_de_consultas(self):
        with self._sap([{'Pedido': '0000000005', 'Concesionario': CODIGO_A}]):
            self._como(self.user_concesionario_a)._buscar_pedidos(numero='5')
        registro = self.Consulta.search([], limit=1)
        self.assertEqual(registro.create_uid, self.user_concesionario_a)
        self.assertEqual(registro.concesionario_id, self.concesionario_a)
        self.assertEqual((registro.entidad, registro.cantidad), ('Pedido', 1))
        self.assertIn(CODIGO_A, registro.criterio)
        self.assertNotIn('secreto', registro.criterio)
        with self.assertRaises(AccessError):
            self.Consulta.with_user(self.user_staff).search([])
        with self.assertRaises(AccessError):
            self.Consulta.with_user(self.user_concesionario_a).search([])

    def test_08_errores_de_sap_sin_credenciales_en_el_mensaje(self):
        cliente = sap.SapPosventa.desde_ajustes(self.env)
        casos = (
            (dict(status_code=401), 'rechazó el usuario'),
            (dict(status_code=500), 'código 500'),
            (dict(error=requests.exceptions.ConnectTimeout()), 'no respondió'),
            (dict(error=requests.exceptions.SSLError()), 'certificado'),
            (dict(error=requests.exceptions.ConnectionError('tecnico:secreto@sap')), 'No se pudo conectar'),
        )
        for respuesta, mensaje in casos:
            with self._sap(**respuesta), self.assertRaisesRegex(sap.SapError, mensaje) as error:
                cliente.verificar()
            self.assertNotIn('secreto', str(error.exception))
        with self.assertRaisesRegex(sap.SapError, 'https'):
            sap.SapPosventa('http://sap.example.com', '110', 'tecnico', 'secreto').verificar()
        with self.assertRaisesRegex(sap.SapError, 'Falta configurar'):
            sap.SapPosventa('', '', '', '').verificar()

    def test_08b_un_error_de_sap_se_muestra_al_usuario(self):
        with self._sap(status_code=401), self.assertLogs(level='WARNING'), \
                self.assertRaisesRegex(UserError, 'rechazó el usuario'):
            self._como(self.user_concesionario_a)._buscar_pedidos()
        self.assertFalse(self.Consulta.search([]), 'una consulta fallida no accedió a datos: no se registra')

    def test_09_codigo_sap_valido_y_unico(self):
        self.assertEqual(self.concesionario_a._codigo_sap_completo(), CODIGO_A)
        with self.assertRaisesRegex(ValidationError, 'hasta 10 dígitos'):
            self.concesionario_a.codigo_sap = '30000-111'
        with self.assertRaisesRegex(ValidationError, 'ya lo tiene'):
            self.concesionario_a.codigo_sap = '30000222'

    def test_10_probar_conexion_desde_ajustes(self):
        ajustes = self.env['res.config.settings'].create({
            'pv_sap_url': 'https://sap.example.com', 'pv_sap_usuario': 'tecnico', 'pv_sap_clave': 'secreto'})
        with self._sap([]):
            self.assertEqual(ajustes.action_pv_probar_sap()['params']['type'], 'success')
        with self._sap(status_code=403):
            self.assertEqual(ajustes.action_pv_probar_sap()['params']['type'], 'danger')
