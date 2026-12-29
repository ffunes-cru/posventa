# Part of Crucianelli Posventa Module
from datetime import date

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from odoo.addons.sap_conexion.tests.common import configurar, simular

from ..models.pv_sap import CAMPOS_NUMERO
from .common import DUMMY_PDF_BASE64, TestPosventaCommon
from .test_sap import CODIGO_A, CODIGO_B

PEDIDO_A = {
    'Pedido': '0000000005', 'Concesionario': CODIGO_A, 'Cliente': '0030000999', 'FechaCreacion': '2026-03-02',
    'Aviso': '000300000001', 'EstadoEntrega': 'B',
    '_Posicion': [{'Posicion': '000010', 'Concesionario': CODIGO_A, 'Material': '000000000000123456',
                   'Descripcion': 'RODAMIENTO PRUEBA', 'Cantidad': 2, 'Unidad': 'UN', 'EstadoEntrega': 'C',
                   'EstadoRechazo': ''}],
    '_RemitoPosicion': [{'Entrega': '0080000007', 'Posicion': '000010', 'Concesionario': CODIGO_A,
                         'Material': '000000000000123456', 'Descripcion': 'RODAMIENTO PRUEBA', 'Cantidad': 2,
                         'Unidad': 'UN', 'Pedido': '0000000005', 'PedidoPosicion': '000010'}],
}


@tagged('post_install', '-at_install')
class TestSapPantallas(TestPosventaCommon, HttpCase):
    """Pantallas que leen SAP: ayuda de búsqueda del Staff, números de SAP del reclamo y pedidos del portal."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.concesionario_a.codigo_sap = CODIGO_A
        cls.concesionario_b.codigo_sap = CODIGO_B
        configurar(cls.env, mandante='')
        cls.maquina_a = cls.env['pv.maquina'].create({
            'tipo': 'plantor', 'of': 'OF-SAP-A', 'concesionario_id': cls.concesionario_a.id,
            'cliente_id': cls.cliente_final.id,
        })
        cls.env['pv.certificado'].create({
            'maquina_id': cls.maquina_a.id, 'tipo': 'fru', 'fecha': fields.Date.today(),
            'archivo': DUMMY_PDF_BASE64, 'archivo_nombre': 'fru.pdf',
        })
        cls.ticket = cls.env['pv.ticket'].with_user(cls.user_concesionario_a).create({
            'maquina_id': cls.maquina_a.id, 'desvio_tipo_id': cls.desvio_faltante.id, 'descripcion': 'Falta manual',
            'multimedia_url': 'https://drive.google.com/test-a',
        })
        cls.ticket.with_user(cls.user_concesionario_a).action_enviar_ticket()
        cls.ticket.with_user(cls.user_staff).action_tomar_ticket()

    def _sap(self, filas=(), status_code=200):
        return simular(filas, status_code)

    def _asistente(self, usuario, **vals):
        accion = self.ticket.with_user(usuario).action_buscar_aviso_sap()
        return self.env[accion['res_model']].with_user(usuario).with_context(accion['context']).create(vals)

    # --- Presentación ---
    def test_01_presentar(self):
        pedido = self.env['pv.sap']._presentar(dict(PEDIDO_A, FechaCreacion='2026-03-02', Aviso=None))
        self.assertEqual((pedido['Pedido'], pedido['Concesionario']), ('5', CODIGO_A.lstrip('0')))
        self.assertEqual(pedido['FechaCreacion'], date(2026, 3, 2))
        self.assertEqual((pedido['EstadoEntrega'], pedido['EstadoEntregaTexto']), ('B', 'Entrega parcial'))
        posicion = pedido['_Posicion'][0]
        self.assertEqual((posicion['Posicion'], posicion['Material'], posicion['EstadoRechazoTexto']),
                         ('10', '123456', ''))
        self.assertIsNone(pedido['Aviso'])
        self.assertEqual(PEDIDO_A['Pedido'], '0000000005', 'la fila original no se modifica')
        self.assertIs(self.env['pv.sap']._presentar({'FechaCreacion': 'x'})['FechaCreacion'], False)

    # --- Ayuda de búsqueda del Staff (issue 16) ---
    def test_02_el_staff_busca_avisos_del_concesionario_del_ticket(self):
        asistente = self._asistente(self.user_staff, desde=date(2026, 1, 1), hasta=date(2026, 3, 31))
        avisos = [
            {'Aviso': '000300000001', 'Concesionario': CODIGO_A, 'Orden': '000004000001', 'Pedido': '0000000005',
             'Material': '000000000000123456', 'NumeroSerie': 'OF-SAP-A', 'FechaCreacion': '2026-03-01'},
            {'Aviso': '000300000002', 'Concesionario': CODIGO_A, 'Orden': '', 'Pedido': '',
             'FechaCreacion': '2026-02-01'},
            {'Aviso': '000300000009', 'Concesionario': CODIGO_B, 'FechaCreacion': '2026-02-01'},
        ]
        with self._sap(avisos) as get, self.assertLogs(level='WARNING'):
            asistente.action_buscar()
        self.assertIn(f"Concesionario eq '{CODIGO_A}'", get.call_args.kwargs['params']['$filter'])
        self.assertEqual(asistente.linea_ids.mapped('aviso'), ['300000001', '300000002'],
                         'el aviso de otro concesionario no llega al asistente')
        asistente.linea_ids[0].action_usar()
        self.assertEqual(
            (self.ticket.sap_numero_aviso, self.ticket.sap_numero_orden, self.ticket.sap_numero_pedido),
            ('300000001', '4000001', '5'))
        # Una nueva búsqueda reemplaza los resultados; un aviso sin orden ni pedido los deja vacíos
        with self._sap(avisos[1:2]):
            asistente.action_buscar()
        asistente.linea_ids.action_usar()
        self.assertEqual((self.ticket.sap_numero_aviso, self.ticket.sap_numero_orden), ('300000002', False))

    def test_02b_sin_criterio_trae_todos_los_avisos_del_concesionario(self):
        asistente = self._asistente(self.user_staff)
        with self._sap([{'Aviso': '000300000001', 'Concesionario': CODIGO_A, 'FechaCreacion': '2025-01-10'}]) as get:
            asistente.action_buscar()
        self.assertEqual(get.call_args.kwargs['params']['$filter'], f"Concesionario eq '{CODIGO_A}'",
                         'sin fechas no se limita a los últimos días: los avisos viejos también aparecen')
        self.assertEqual(asistente.linea_ids.mapped('aviso'), ['300000001'])
        self.assertFalse(asistente.incompleto)
        # Con parte del número
        asistente.numero = '0000'
        with self._sap([{'Aviso': '000300000001', 'Concesionario': CODIGO_A}]) as get:
            asistente.action_buscar()
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"contains(Aviso,'0') and Concesionario eq '{CODIGO_A}'")
        # SAP devuelve el tope de filas: se avisa que puede haber más
        asistente.numero = False
        tope = [{'Aviso': str(300000000 + i).zfill(12), 'Concesionario': CODIGO_A} for i in range(200)]
        with self._sap(tope):
            asistente.action_buscar()
        self.assertTrue(asistente.incompleto)

    def test_02c_sap_puede_devolver_los_numeros_sin_ceros(self):
        """El servicio OData puede devolver los números sin los ceros con los que SAP los guarda: es lo mismo."""
        def sin_ceros(fila):
            return {campo: [sin_ceros(hija) for hija in valor] if isinstance(valor, list)
                    else valor.lstrip('0') if campo in CAMPOS_NUMERO and isinstance(valor, str) else valor
                    for campo, valor in fila.items()}

        asistente = self._asistente(self.user_staff, numero='300000001')
        avisos = [sin_ceros(aviso) for aviso in (
            {'Aviso': '000300000001', 'Concesionario': CODIGO_A, 'Orden': '000004000001', 'Pedido': '0000000005',
             'FechaCreacion': '2025-01-10'},
            {'Aviso': '000300000009', 'Concesionario': CODIGO_B, 'FechaCreacion': '2025-01-10'},
        )]
        self.assertEqual(avisos[0]['Concesionario'], '30000111')
        with self._sap(avisos) as get, self.assertLogs(level='WARNING'):
            asistente.action_buscar()
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"contains(Aviso,'300000001') and Concesionario eq '{CODIGO_A}'")
        self.assertEqual(asistente.linea_ids.mapped('aviso'), ['300000001'],
                         'el aviso propio aparece y el de otro concesionario no')
        asistente.linea_ids.action_usar()
        self.assertEqual(
            (self.ticket.sap_numero_aviso, self.ticket.sap_numero_orden, self.ticket.sap_numero_pedido),
            ('300000001', '4000001', '5'))

        # El portal del concesionario: el pedido con sus posiciones y sus remitos
        self.authenticate('concesionario_a', 'concesionario_a')
        with self._sap([sin_ceros(PEDIDO_A)]):
            pedido = self.url_open('/my/posventa/pedido/5').text
        self.assertIn('RODAMIENTO PRUEBA', pedido)
        self.assertIn('/my/posventa/remito/80000007', pedido)

    def test_03_la_busqueda_de_avisos_es_solo_del_staff_y_con_el_ticket_en_curso(self):
        with self.assertRaises(UserError):
            self.ticket.with_user(self.user_concesionario_a).action_buscar_aviso_sap()
        asistente = self._asistente(self.user_staff)
        with self._sap([{'Aviso': '000300000001', 'Concesionario': CODIGO_A}]):
            asistente.action_buscar()
        self.ticket.with_user(self.user_staff).action_aceptar_ticket()
        self.ticket.with_user(self.user_staff)._cerrar({'solucion_aplicada': 'Listo'})
        with self.assertRaisesRegex(UserError, 'EN PROCESO o ACEPTADO'):
            asistente.linea_ids.action_usar()
        with self.assertRaisesRegex(UserError, 'EN PROCESO o ACEPTADO'):
            self.ticket.with_user(self.user_staff).action_buscar_aviso_sap()

    # --- Números de SAP hacia el concesionario (issue 16) ---
    def test_04_mail_de_aceptacion_y_mail_de_datos_de_sap(self):
        ticket = self.ticket.with_user(self.user_staff)
        template = self.env.ref('posventa.mail_template_ticket_aceptado')
        self.assertNotIn('Aviso SAP', template._render_field('body_html', ticket.ids)[ticket.id])
        ticket.write({'sap_numero_aviso': '300000001', 'sap_numero_pedido': '5'})
        body = template._render_field('body_html', ticket.ids)[ticket.id]
        self.assertIn('Nro. Aviso SAP', body)
        self.assertIn('300000001', body)
        self.assertIn('Nro. Pedido SAP', body)
        self.assertNotIn('Nro. Orden SAP', body, 'un número sin cargar no se muestra')

        with self.assertRaisesRegex(UserError, 'ya aceptado'):
            ticket.action_enviar_datos_sap()
        ticket.action_aceptar_ticket()
        with self.assertRaises(UserError):
            self.ticket.with_user(self.user_concesionario_a).action_enviar_datos_sap()
        antes = self.env['mail.mail'].search_count([('model', '=', 'pv.ticket'), ('res_id', '=', ticket.id)])
        ticket.action_enviar_datos_sap()
        mails = self.env['mail.mail'].search([('model', '=', 'pv.ticket'), ('res_id', '=', ticket.id)])
        self.assertEqual(len(mails), antes + 1)
        self.assertIn('300000001', mails.sorted('id')[-1].body_html)
        ticket.write({'sap_numero_aviso': False, 'sap_numero_pedido': False})
        with self.assertRaisesRegex(UserError, 'ningún número de SAP'):
            ticket.action_enviar_datos_sap()

    def test_05_el_concesionario_ve_los_numeros_en_el_portal(self):
        self.ticket.with_user(self.user_staff).write({'sap_numero_aviso': '300000001', 'sap_numero_pedido': '5'})
        self.authenticate('concesionario_a', 'concesionario_a')
        pagina = self.url_open(f'/my/posventa/ticket/{self.ticket.id}').text
        self.assertIn('Datos de SAP', pagina)
        self.assertIn('300000001', pagina)
        self.assertIn('/my/posventa/pedido/5', pagina)

    # --- Pedidos y remitos en el portal (issue 18) ---
    def test_06_pedidos_y_remitos_del_portal(self):
        self.authenticate('concesionario_a', 'concesionario_a')
        with self._sap([PEDIDO_A]) as get:
            # Un concesionario pasado por parámetro no cambia el filtro
            lista = self.url_open(f'/my/posventa/pedidos?desde=2026-03-01&hasta=2026-03-31&concesionario={CODIGO_B}')
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"FechaCreacion ge 2026-03-01 and FechaCreacion le 2026-03-31 "
                         f"and Concesionario eq '{CODIGO_A}'")
        self.assertIn('/my/posventa/pedido/5', lista.text)
        self.assertIn('Entrega parcial', lista.text)

        with self._sap([PEDIDO_A]):
            pedido = self.url_open('/my/posventa/pedido/5').text
        self.assertIn('RODAMIENTO PRUEBA', pedido)
        self.assertIn('/my/posventa/remito/80000007', pedido)

        remito = {'Entrega': '0080000007', 'NumeroRemito': '0001R00001234', 'Concesionario': CODIGO_A,
                  'FechaSalida': '2026-03-05', 'EstadoSalida': 'C', '_Posicion': PEDIDO_A['_RemitoPosicion']}
        with self._sap([remito]) as get:
            pagina = self.url_open('/my/posventa/remito/80000007').text
        self.assertIn(f"Entrega eq '0080000007' and Concesionario eq '{CODIGO_A}'",
                      get.call_args.kwargs['params']['$filter'])
        self.assertIn('0001R00001234', pagina)
        self.assertIn('Despachado', pagina)
        self.assertIn('/my/posventa/pedido/5', pagina)

    def test_07_documento_ajeno_igual_que_inexistente(self):
        self.authenticate('concesionario_a', 'concesionario_a')
        ajeno = dict(PEDIDO_A, Concesionario=CODIGO_B, Pedido='0000000006')
        for ruta, filas in (('/my/posventa/pedido/6', [ajeno]), ('/my/posventa/pedido/7', []),
                            ('/my/posventa/remito/6', [dict(ajeno, Entrega='0000000006')]),
                            ('/my/posventa/pedido/abc', [])):
            with self._sap(filas), self.assertLogs(level='WARNING') if filas else self._sap(filas):
                respuesta = self.url_open(ruta)
            self.assertIn('/my/posventa/pedidos', respuesta.url, ruta)
            self.assertNotIn('RODAMIENTO PRUEBA', respuesta.text, ruta)
        # Aunque SAP devolviera todo, el listado solo muestra lo propio
        with self._sap([PEDIDO_A, ajeno]), self.assertLogs(level='WARNING'):
            lista = self.url_open('/my/posventa/pedidos').text
        self.assertIn('/my/posventa/pedido/5', lista)
        self.assertNotIn('/my/posventa/pedido/6', lista)

    def test_08_errores_de_sap_en_el_portal(self):
        self.authenticate('concesionario_a', 'concesionario_a')
        with self._sap(status_code=500), self.assertLogs(level='WARNING'):
            lista = self.url_open('/my/posventa/pedidos')
        self.assertEqual(lista.status_code, 200)
        self.assertIn('código 500', lista.text)
        self.assertNotIn('secreto', lista.text)
        self.concesionario_a.codigo_sap = False
        with self._sap([PEDIDO_A]) as get:
            self.assertIn('no tiene cargado el código de cliente SAP', self.url_open('/my/posventa/pedidos').text)
        get.assert_not_called()

    # --- Piezas a devolver de la orden de servicio (issue 16) ---
    def test_09_piezas_a_devolver(self):
        self.ticket.with_user(self.user_staff).write({'sap_numero_orden': '4000001'})
        self.authenticate('concesionario_a', 'concesionario_a')
        self.assertIn('/my/posventa/orden/4000001', self.url_open(f'/my/posventa/ticket/{self.ticket.id}').text)
        pieza = {'Orden': '000004000001', 'Posicion': '0001', 'Concesionario': CODIGO_A, 'Almacen': 'GTIA',
                 'ClaseMovimiento': '262', 'Material': '000000000000123456', 'Descripcion': 'RODAMIENTO PRUEBA',
                 'Cantidad': 1, 'Unidad': 'UN'}
        ajena = dict(pieza, Concesionario=CODIGO_B, Descripcion='PIEZA AJENA')
        with self._sap([pieza, ajena]) as get, self.assertLogs(level='WARNING'):
            pagina = self.url_open('/my/posventa/orden/4000001').text
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         "Orden eq '000004000001' and Almacen eq 'GTIA' and ClaseMovimiento eq '262' "
                         f"and Concesionario eq '{CODIGO_A}'")
        self.assertIn('RODAMIENTO PRUEBA', pagina)
        self.assertNotIn('PIEZA AJENA', pagina)
        # Una orden ajena o inexistente se ve igual que una sin piezas
        with self._sap([ajena]), self.assertLogs(level='WARNING'):
            pagina = self.url_open('/my/posventa/orden/4000002').text
        self.assertIn('no tiene piezas a devolver', pagina)
        self.assertNotIn('PIEZA AJENA', pagina)
        with self._sap([pieza]) as get:
            self.assertIn('no es válido', self.url_open('/my/posventa/orden/abc').text)
        get.assert_not_called()

    def test_10_el_mail_de_datos_de_sap_lleva_las_piezas_a_devolver(self):
        ticket = self.ticket.with_user(self.user_staff)
        ticket.write({'sap_numero_aviso': '300000001', 'sap_numero_orden': '4000001'})
        ticket.action_aceptar_ticket()
        pieza = {'Orden': '000004000001', 'Concesionario': CODIGO_A, 'Material': '000000000000123456',
                 'Descripcion': 'RODAMIENTO PRUEBA', 'Cantidad': 2, 'Unidad': 'UN'}
        ajena = dict(pieza, Concesionario=CODIGO_B, Descripcion='PIEZA AJENA')
        dominio = [('model', '=', 'pv.ticket'), ('res_id', '=', ticket.id)]
        with self._sap([pieza, ajena]) as get, self.assertLogs(level='WARNING'):
            ticket.action_enviar_datos_sap()
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         "Orden eq '000004000001' and Almacen eq 'GTIA' and ClaseMovimiento eq '262' "
                         f"and Concesionario eq '{CODIGO_A}'")
        cuerpo = self.env['mail.mail'].search(dominio, order='id desc', limit=1).body_html
        self.assertIn('Piezas a devolver', cuerpo)
        self.assertIn('RODAMIENTO PRUEBA', cuerpo)
        self.assertIn('123456', cuerpo)
        self.assertIn('Productor Juan Perez', cuerpo)
        self.assertNotIn('PIEZA AJENA', cuerpo)
        # Sin piezas, el mail sale sin la tabla; si SAP falla, no sale
        with self._sap([]):
            ticket.action_enviar_datos_sap()
        self.assertNotIn('Piezas a devolver', self.env['mail.mail'].search(dominio, order='id desc', limit=1).body_html)
        enviados = self.env['mail.mail'].search_count(dominio)
        with self._sap(status_code=500), self.assertLogs(level='WARNING'), self.assertRaisesRegex(UserError, '500'):
            ticket.action_enviar_datos_sap()
        self.assertEqual(self.env['mail.mail'].search_count(dominio), enviados)

    # --- Paginación de pedidos en el portal ---
    def test_11_paginacion_de_pedidos(self):
        self.authenticate('concesionario_a', 'concesionario_a')
        pedidos = [{'Pedido': str(n).zfill(10), 'Concesionario': CODIGO_A} for n in range(1001, 1026)]
        with self._sap(pedidos):
            primera = self.url_open('/my/posventa/pedidos?desde=2026-03-01&hasta=2026-03-31').text
        self.assertIn('/my/posventa/pedido/1020"', primera)
        self.assertNotIn('/my/posventa/pedido/1021"', primera)
        self.assertRegex(primera, r'/my/posventa/pedidos/page/2\?[^"]*desde=2026-03-01', 'conserva las fechas')
        self.assertNotIn('Se muestran los pedidos más nuevos', primera)
        with self._sap(pedidos) as get:
            segunda = self.url_open('/my/posventa/pedidos/page/2?desde=2026-03-01&hasta=2026-03-31').text
        self.assertIn(f"Concesionario eq '{CODIGO_A}'", get.call_args.kwargs['params']['$filter'])
        self.assertNotIn('/my/posventa/pedido/1020"', segunda)
        self.assertIn('/my/posventa/pedido/1025"', segunda)
        with self._sap(pedidos * 8):
            self.assertIn('Se muestran los pedidos más nuevos', self.url_open('/my/posventa/pedidos').text)

    # --- Ver el pedido desde el ticket (Staff) ---
    def test_12_el_staff_ve_el_pedido_del_ticket(self):
        ticket = self.ticket.with_user(self.user_staff)
        with self.assertRaisesRegex(UserError, 'no tiene cargado el número de pedido'):
            ticket.action_ver_pedido_sap()
        ticket.sap_numero_pedido = '5'
        with self._sap([PEDIDO_A]) as get:
            accion = ticket.action_ver_pedido_sap()
        self.assertEqual(get.call_args.kwargs['params']['$filter'],
                         f"Pedido eq '0000000005' and Concesionario eq '{CODIGO_A}'")
        asistente = self.env[accion['res_model']].with_user(self.user_staff).browse(accion['res_id'])
        asistente.invalidate_recordset()
        self.assertEqual((asistente.pedido, asistente.aviso, asistente.estado_entrega, asistente.fecha),
                         ('5', '300000001', 'Entrega parcial', date(2026, 3, 2)))
        self.assertEqual(asistente.posicion_ids.mapped(lambda p: (p.material, p.cantidad, p.estado)),
                         [('123456', 2.0, 'Entregado')])
        self.assertEqual(asistente.remito_ids.mapped('entrega'), ['80000007'])

        # El pedido de otro concesionario no se muestra aunque SAP lo devuelva
        with self._sap([dict(PEDIDO_A, Concesionario=CODIGO_B)]), self.assertLogs(level='WARNING'), \
                self.assertRaisesRegex(UserError, 'SAP no tiene el pedido'):
            ticket.action_ver_pedido_sap()
        with self._sap([PEDIDO_A]) as get, self.assertRaisesRegex(UserError, 'Staff'):
            self.ticket.with_user(self.user_concesionario_a).action_ver_pedido_sap()
        get.assert_not_called()
