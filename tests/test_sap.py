# Part of Crucianelli Posventa Module
from datetime import date

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.sap_conexion.tests.common import configurar, simular

from ..models.pv_sap import SERVICIO
from .common import TestPosventaCommon

CODIGO_A, CODIGO_B = '0030000111', '0030000222'


@tagged('post_install', '-at_install')
class TestSap(TestPosventaCommon):
    """Consultas a SAP: el filtro del concesionario lo pone el servidor y cada fila se verifica."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.concesionario_a.codigo_sap = '30000111'
        cls.concesionario_b.codigo_sap = CODIGO_B
        configurar(cls.env)
        cls.Consulta = cls.env['pv.sap']
        cls.Registro = cls.env['sap.consulta']

    def _sap(self, filas=(), status_code=200, error=None):
        return simular(filas, status_code, error)

    def _como(self, usuario):
        return self.Consulta.with_user(usuario)

    def test_01_el_filtro_del_concesionario_lo_pone_el_servidor(self):
        with self._sap([{'Pedido': '0000000005', 'Concesionario': CODIGO_A}]) as get:
            filas = self._como(self.user_concesionario_a)._buscar_pedidos(
                desde=date(2026, 1, 1), hasta=date(2026, 3, 1), concesionario=self.concesionario_b)
        self.assertEqual([f['Pedido'] for f in filas], ['0000000005'])
        url, opciones = get.call_args.args[0], get.call_args.kwargs
        self.assertEqual(url, 'https://sap.example.com' + SERVICIO + 'Pedido')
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
        with self._sap(filas_sap), self.assertLogs('odoo.addons.sap_conexion.models.sap_consulta', 'WARNING'):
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
        self.assertEqual(get.call_args.kwargs['params']['$filter'], "contains(Aviso,'300000001')")
        with self._sap([]) as get:
            self._como(self.user_staff)._buscar_avisos(numero='300000001', concesionario=self.concesionario_b)
        self.assertIn(f"Concesionario eq '{CODIGO_B}'", get.call_args.kwargs['params']['$filter'])

    def test_04b_criterios_de_la_busqueda_de_avisos(self):
        staff = self._como(self.user_staff)
        # Parte del número: alcanza, sin ceros a la izquierda y sin fechas
        with self._sap([]) as get:
            staff._buscar_avisos(numero=' 0001234 ', desde=date(2026, 1, 1), concesionario=self.concesionario_b)
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"contains(Aviso,'1234') and Concesionario eq '{CODIGO_B}'")
        # Sin nada: todos los del concesionario, los más nuevos primero
        with self._sap([]) as get:
            staff._buscar_avisos(concesionario=self.concesionario_b)
        self.assertEqual(get.call_args.kwargs['params']['$filter'], f"Concesionario eq '{CODIGO_B}'")
        self.assertEqual(get.call_args.kwargs['params']['$orderby'], 'FechaCreacion desc,Aviso desc')
        # Con una fecha: el rango, como siempre
        with self._sap([]) as get:
            staff._buscar_avisos(desde=date(2026, 11, 1), hasta=date(2026, 11, 30), concesionario=self.concesionario_b)
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"FechaCreacion ge 2026-11-01 and FechaCreacion le 2026-11-30 and Concesionario eq '{CODIGO_B}'")
        # El Staff sin concesionario no trae todo SAP: los últimos días
        with self._sap([]) as get:
            staff._buscar_avisos()
        self.assertIn('FechaCreacion ge ', get.call_args.kwargs['params']['$filter'])
        for invalido in ('12a', "1' or '1' eq '1", '1234567890123'):
            with self._sap([]) as get, self.assertRaises(UserError):
                staff._buscar_avisos(numero=invalido, concesionario=self.concesionario_b)
            get.assert_not_called()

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
        with self.assertRaises(ValueError):
            consulta._consultar('Cliente', [])

    def test_07_registro_de_consultas(self):
        with self._sap([{'Pedido': '0000000005', 'Concesionario': CODIGO_A}]):
            self._como(self.user_concesionario_a)._buscar_pedidos(numero='5')
        registro = self.Registro.search([], limit=1)
        self.assertEqual(registro.create_uid, self.user_concesionario_a)
        self.assertEqual(registro.concesionario_id, self.concesionario_a)
        self.assertEqual((registro.origen, registro.entidad, registro.cantidad), ('posventa', 'Pedido', 1))
        self.assertIn(CODIGO_A, registro.criterio)
        self.assertNotIn('secreto', registro.criterio)
        with self.assertRaises(AccessError):
            self.Registro.with_user(self.user_staff).search([])
        with self.assertRaises(AccessError):
            self.Registro.with_user(self.user_concesionario_a).search([])

    def test_08b_un_error_de_sap_se_muestra_al_usuario(self):
        with self._sap(status_code=401), self.assertLogs(level='WARNING'), \
                self.assertRaisesRegex(UserError, 'rechazó el usuario'):
            self._como(self.user_concesionario_a)._buscar_pedidos()
        self.assertFalse(self.Registro.search([]), 'una consulta fallida no accedió a datos: no se registra')

    def test_09_codigo_sap_valido_y_unico(self):
        self.assertEqual(self.concesionario_a._codigo_sap_completo(), CODIGO_A)
        with self.assertRaisesRegex(ValidationError, 'hasta 10 dígitos'):
            self.concesionario_a.codigo_sap = '30000-111'
        with self.assertRaisesRegex(ValidationError, 'ya lo tiene'):
            self.concesionario_a.codigo_sap = '30000222'

    def test_10_el_admin_de_posventa_ve_solo_el_registro_de_posventa(self):
        self.Registro.create([{'origen': 'posventa', 'entidad': 'Pedido'}, {'origen': 'otro', 'entidad': 'X'}])
        self.assertEqual(self.Registro.with_user(self.user_admin).search([]).mapped('origen'), ['posventa'])
        self.assertIn(('Posventa', SERVICIO, 'Aviso'), self.Registro._pruebas_de_conexion())
