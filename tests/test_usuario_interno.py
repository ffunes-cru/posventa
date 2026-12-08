# Part of Crucianelli Posventa Module
"""Concesionario con usuario interno (issue #39): usa el mismo portal y ve lo mismo que uno con usuario portal."""
from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .common import TestPosventaCommon, DUMMY_PDF_BASE64


@tagged('post_install', '-at_install')
class TestUsuarioInterno(TestPosventaCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Usuario interno suelto, como el que un concesionario ya usa en otra app: todavía sin concesionario
        cls.interno = cls._crear_usuario('interno_a', [cls.group_internal])
        cls.concesionario_a.with_user(cls.user_admin)._pv_agregar_usuario_interno(cls.interno)
        cls.maquina_a = cls._crear_maquina('OF-INT-A', cls.concesionario_a)
        cls.maquina_b = cls._crear_maquina('OF-INT-B', cls.concesionario_b)
        cls.ticket_a = cls.env['pv.ticket'].with_user(cls.interno).create({
            'maquina_id': cls.maquina_a.id, 'desvio_tipo_id': cls.desvio_faltante.id, 'descripcion': 'Falta manual A',
            'multimedia_url': 'https://drive.google.com/test-a',
        })
        cls.ticket_b = cls.env['pv.ticket'].with_user(cls.user_concesionario_b).create({
            'maquina_id': cls.maquina_b.id, 'desvio_tipo_id': cls.desvio_faltante.id, 'descripcion': 'Falta manual B',
        })

    @classmethod
    def _crear_maquina(cls, of, concesionario):
        maquina = cls.env['pv.maquina'].create({
            'tipo': 'plantor', 'of': of, 'concesionario_id': concesionario.id, 'cliente_id': cls.cliente_final.id})
        cls.env['pv.certificado'].create({
            'maquina_id': maquina.id, 'tipo': 'fru', 'fecha': fields.Date.today(),
            'archivo': DUMMY_PDF_BASE64, 'archivo_nombre': 'fru.pdf',
        })
        return maquina

    # --- Alta ---
    def test_01_sumar_usuario_interno(self):
        self.assertEqual(self.interno.partner_id.parent_id, self.partner_conc_a)
        self.assertTrue(self.interno.has_group('posventa.group_pv_concesionario'))
        self.assertFalse(self.interno.share, 'Sigue siendo un usuario interno')
        self.assertTrue(self.concesionario_a._pv_opera(self.interno))
        # Repetirlo no cambia nada
        self.concesionario_a.with_user(self.user_admin)._pv_agregar_usuario_interno(self.interno)

    def test_02_validaciones_al_sumar(self):
        sumar_a = self.concesionario_a.with_user(self.user_admin)._pv_agregar_usuario_interno
        with self.assertRaises(UserError):  # usuario portal: va por "Gestionar acceso al portal"
            sumar_a(self.user_concesionario_b)
        with self.assertRaises(UserError):  # personal de posventa
            sumar_a(self.user_staff)
        with self.assertRaises(UserError):  # ya es de otro concesionario
            self.concesionario_b.with_user(self.user_admin)._pv_agregar_usuario_interno(self.interno)
        otra_empresa = self.env['res.partner'].create({'name': 'Otra Empresa', 'is_company': True})
        ajeno = self._crear_usuario('interno_ajeno', [self.group_internal])
        ajeno.partner_id.parent_id = otra_empresa
        with self.assertRaises(UserError):  # su contacto depende de una empresa que no es un concesionario
            sumar_a(ajeno)
        with self.assertRaises(AccessError):
            self.concesionario_a.with_user(self.user_staff)._pv_agregar_usuario_interno(ajeno)

    def test_03_asistente(self):
        nuevo = self._crear_usuario('interno_b', [self.group_internal])
        accion = self.concesionario_b.with_user(self.user_admin).action_pv_sumar_usuario_interno()
        self.env['pv.concesionario.usuario.wizard'].with_user(self.user_admin).with_context(accion['context']).create(
            {'usuario_id': nuevo.id}).action_agregar()
        self.assertTrue(self.concesionario_b._pv_opera(nuevo))

    # --- Aislamiento: igual que un usuario portal ---
    def test_10_ve_solo_lo_de_su_concesionario(self):
        Maquina = self.env['pv.maquina'].with_user(self.interno)
        self.assertEqual(Maquina.search([]), self.maquina_a)
        self.assertEqual(self.env['pv.ticket'].with_user(self.interno).search([]), self.ticket_a)
        self.assertEqual(self.env['pv.certificado'].with_user(self.interno).search([]), self.maquina_a.certificado_ids)
        with self.assertRaises(AccessError):
            self.maquina_b.with_user(self.interno).read(['of'])
        with self.assertRaises(AccessError):
            self.ticket_b.with_user(self.interno).write({'descripcion': 'x'})
        with self.assertRaises(UserError):  # datos de fábrica: solo el admin
            self.maquina_a.with_user(self.interno).write({'of': 'OF-CAMBIADA'})

    def test_11_no_lee_las_notas_internas(self):
        """Un usuario interno lee las notas internas de lo que puede leer: en posventa, el concesionario no."""
        self.ticket_a.with_user(self.interno).action_enviar_ticket()
        self.ticket_a.with_user(self.user_staff).action_tomar_ticket()
        nota = self.ticket_a.with_user(self.user_staff).message_post(
            body='NOTA-INTERNA del Staff', message_type='comment', subtype_xmlid='mail.mt_note')
        publico = self.ticket_a.with_user(self.user_staff).message_post(
            body='Respuesta al concesionario', message_type='comment', subtype_xmlid='mail.mt_comment')
        dominio = [('model', '=', 'pv.ticket'), ('res_id', '=', self.ticket_a.id)]

        for usuario in (self.interno, self.user_concesionario_a):
            visibles = self.env['mail.message'].with_user(usuario).search(dominio)
            self.assertIn(publico, visibles)
            self.assertNotIn(nota, visibles)
            self.assertFalse(visibles.filtered(lambda m: m.is_internal or m.subtype_id.internal))
            with self.assertRaises(AccessError):
                nota.with_user(usuario).read(['body'])
        self.assertNotIn(nota, self.ticket_a.with_user(self.interno).message_ids)
        # El Staff las sigue leyendo, y el concesionario interno sigue leyendo las notas de otros documentos
        self.assertIn(nota, self.env['mail.message'].with_user(self.user_staff).search(dominio))
        # En la ficha de su concesionario (la empresa) tampoco lee las notas del Staff
        nota_empresa = self.concesionario_a.with_user(self.user_admin).message_post(
            body='NOTA-INTERNA sobre el concesionario', message_type='comment', subtype_xmlid='mail.mt_note')
        publico_empresa = self.concesionario_a.with_user(self.user_admin).message_post(
            body='Aviso al concesionario', message_type='comment', subtype_xmlid='mail.mt_comment')
        visibles = self.env['mail.message'].with_user(self.interno).search(
            [('model', '=', 'res.partner'), ('res_id', '=', self.concesionario_a.id)])
        self.assertIn(publico_empresa, visibles)
        self.assertNotIn(nota_empresa, visibles)
        with self.assertRaises(AccessError):
            nota_empresa.with_user(self.interno).read(['body'])
        nota_contacto = self.interno.partner_id.message_post(body='nota', subtype_xmlid='mail.mt_note')
        self.assertIn(nota_contacto, self.env['mail.message'].with_user(self.interno).search(
            [('model', '=', 'res.partner'), ('res_id', '=', self.interno.partner_id.id)]))

    # --- Portal: la misma pantalla ---
    def test_20_paginas_del_portal(self):
        self.ticket_a.with_user(self.interno).action_enviar_ticket()
        self.ticket_a.with_user(self.user_staff).message_post(
            body='NOTA-INTERNA del Staff', message_type='comment', subtype_xmlid='mail.mt_note')
        self.authenticate('interno_a', 'interno_a')
        self.assertIn('Portal de Posventa', self.url_open('/my/posventa').text)
        maquinas = self.url_open('/my/posventa/maquinas').text
        self.assertIn('OF-INT-A', maquinas)
        self.assertNotIn('OF-INT-B', maquinas)
        self.assertIn('OF-INT-A', self.url_open(f'/my/posventa/maquina/{self.maquina_a.id}').text)
        ticket = self.url_open(f'/my/posventa/ticket/{self.ticket_a.id}').text
        self.assertIn('Falta manual A', ticket)
        self.assertNotIn('NOTA-INTERNA', ticket)
        self.assertEqual(self.url_open('/my/posventa/certificados').status_code, 200)
        # Lo de otro concesionario redirige a la lista, como para un usuario portal
        self.assertNotIn('OF-INT-B', self.url_open(f'/my/posventa/maquina/{self.maquina_b.id}').text)
        self.assertNotIn('Falta manual B', self.url_open(f'/my/posventa/ticket/{self.ticket_b.id}').text)

    def test_21_tour_nuevo_reclamo(self):
        """El asistente de reclamo del portal funciona igual con un usuario interno."""
        self.start_tour(f'/my/posventa/maquina/{self.maquina_a.id}/ticket/nuevo',
                        'posventa_portal_nuevo_ticket', login='interno_a')
        nuevo = self.env['pv.ticket'].search([('descripcion', 'like', 'tour portal')])
        self.assertEqual(nuevo.estado, 'abierto')
        self.assertEqual(nuevo.concesionario_id, self.concesionario_a)

    def test_22_tour_cargar_certificado(self):
        maquina = self.env['pv.maquina'].create({
            'tipo': 'gringa', 'of': 'OF-INT-CERT', 'concesionario_id': self.concesionario_a.id})
        self.start_tour(f'/my/posventa/maquina/{maquina.id}/certificado/nuevo',
                        'posventa_portal_cargar_certificado', login='interno_a')
        self.assertEqual(maquina.estado, 'stock')
        self.assertEqual(maquina.certificado_ids.concesionario_id, self.concesionario_a)

    def test_23_tour_adjuntar_foto(self):
        self.start_tour(f'/my/posventa/ticket/{self.ticket_a.id}', 'posventa_portal_adjuntar_foto', login='interno_a')
        self.assertTrue(self.env['ir.attachment'].search([
            ('res_model', '=', 'pv.ticket'), ('res_id', '=', self.ticket_a.id), ('name', '=', 'foto_tour.png')]))

    def test_24_menu_del_backend(self):
        """En el backend ve una sola entrada de Posventa, que lo lleva al portal; no los menús del Staff."""
        menus = self.env['ir.ui.menu'].with_user(self.interno).search(
            [('name', '=', 'Posventa'), ('parent_id', '=', False)])._filter_visible_menus()
        self.assertEqual(menus, self.env.ref('posventa.menu_pv_portal_concesionario'))
        self.assertEqual(menus.sudo().action.url, '/my/posventa')
        menus_staff = self.env['ir.ui.menu'].with_user(self.user_staff).search(
            [('name', '=', 'Posventa'), ('parent_id', '=', False)])._filter_visible_menus()
        self.assertEqual(menus_staff, self.env.ref('posventa.menu_pv_root'))
