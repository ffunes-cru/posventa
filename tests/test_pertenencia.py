# Part of Crucianelli Posventa Module
"""Pertenencia a un concesionario: las ir.rule de posventa repiten la definición del módulo `concesionarios`.

Un usuario pertenece por contacto (su contacto es la empresa o cuelga de ella) o por equipo de ventas (líder o
miembro). Ve lo de todos sus concesionarios y opera con uno solo (res.partner._pv_concesionario_del_usuario()).
"""
from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged

from .common import TestPosventaCommon, DUMMY_PDF_BASE64


@tagged('post_install', '-at_install')
class TestPertenencia(TestPosventaCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].sudo().set_param('sales_team.membership_multi', True)
        cls.equipo_a = cls.concesionario_a.concesionario_equipo_id
        cls.equipo_b = cls.concesionario_b.concesionario_equipo_id
        cls.maquina_a = cls._crear_maquina('OF-PERT-A', cls.concesionario_a)
        cls.maquina_b = cls._crear_maquina('OF-PERT-B', cls.concesionario_b)
        cls.ticket_a = cls._crear_ticket(cls.maquina_a, cls.user_concesionario_a, 'Falta manual A')
        cls.ticket_b = cls._crear_ticket(cls.maquina_b, cls.user_concesionario_b, 'Falta manual B')
        # Solo por equipo: su contacto no cuelga de ninguna empresa
        cls.vendedor_b = cls._crear_usuario('vendedor_b', [cls.group_internal, cls.group_concesionario])
        cls._sumar_al_equipo(cls.equipo_b, cls.vendedor_b)
        cls.lider_b = cls._crear_usuario('lider_b', [cls.group_internal, cls.group_concesionario])
        cls.equipo_b.user_id = cls.lider_b
        # De dos concesionarios: contacto de A (al crearlo queda en el equipo de A) y miembro del equipo de B
        contacto = cls.env['res.partner'].create({'name': 'Vendedor Doble', 'parent_id': cls.concesionario_a.id})
        cls.doble = cls._crear_usuario('vendedor_doble', [cls.group_internal, cls.group_concesionario],
                                       partner_id=contacto.id)
        cls._sumar_al_equipo(cls.equipo_b, cls.doble)

    @classmethod
    def _crear_maquina(cls, of, concesionario):
        maquina = cls.env['pv.maquina'].create({
            'tipo': 'plantor', 'of': of, 'concesionario_id': concesionario.id, 'cliente_id': cls.cliente_final.id})
        cls.env['pv.certificado'].create(cls._vals_certificado(maquina))
        return maquina

    @classmethod
    def _vals_certificado(cls, maquina, tipo='fru'):
        return {'maquina_id': maquina.id, 'tipo': tipo, 'fecha': fields.Date.today(),
                'archivo': DUMMY_PDF_BASE64, 'archivo_nombre': f'{tipo}.pdf'}

    @classmethod
    def _crear_ticket(cls, maquina, usuario, descripcion):
        return cls.env['pv.ticket'].with_user(usuario).create({
            'maquina_id': maquina.id, 'desvio_tipo_id': cls.desvio_faltante.id, 'descripcion': descripcion,
            'multimedia_url': 'https://drive.google.com/test',
        }).with_env(cls.env)

    @classmethod
    def _sumar_al_equipo(cls, equipo, usuario):
        return cls.env['crm.team.member'].create({'crm_team_id': equipo.id, 'user_id': usuario.id})

    def _concesionarios_segun_reglas(self, usuario):
        """Concesionarios de los que el usuario ve máquinas: lo que dejan pasar las ir.rule."""
        return self.env['pv.maquina'].with_user(usuario).search([]).concesionario_id

    def _actual(self, usuario):
        return self.env['res.partner']._pv_concesionario_del_usuario(usuario)

    # --- Solo por equipo de ventas ---
    def test_01_miembro_del_equipo_ve_solo_su_concesionario(self):
        for usuario in (self.vendedor_b, self.lider_b):
            self.assertEqual(usuario._concesionarios(), self.concesionario_b)
            self.assertEqual(self._actual(usuario), self.concesionario_b)
            self.assertEqual(self.env['pv.maquina'].with_user(usuario).search([]), self.maquina_b)
            self.assertEqual(self.env['pv.ticket'].with_user(usuario).search([]), self.ticket_b)
            self.assertEqual(self.env['pv.certificado'].with_user(usuario).search([]), self.maquina_b.certificado_ids)
            with self.assertRaises(AccessError):
                self.maquina_a.with_user(usuario).read(['of'])
            with self.assertRaises(AccessError):
                self.ticket_a.with_user(usuario).read(['descripcion'])
            with self.assertRaises(AccessError):
                self.ticket_a.with_user(usuario).write({'descripcion': 'x'})
            with self.assertRaises(AccessError):
                self.maquina_a.certificado_ids.with_user(usuario).read(['tipo'])

    def test_02_miembro_del_equipo_opera_por_su_concesionario(self):
        ticket = self._crear_ticket(self.maquina_b, self.vendedor_b, 'Reclamo del vendedor')
        self.assertEqual(ticket.concesionario_id, self.concesionario_b)
        ticket.with_user(self.vendedor_b).action_enviar_ticket()
        self.assertEqual(ticket.estado, 'abierto')
        certificado = self.env['pv.certificado'].with_user(self.vendedor_b).create(
            self._vals_certificado(self.maquina_b, 'feu'))
        self.assertEqual(certificado.concesionario_id, self.concesionario_b)
        with self.assertRaises(ValidationError):
            self.env['pv.certificado'].with_user(self.vendedor_b).create(self._vals_certificado(self.maquina_a, 'feu'))
        with self.assertRaises(AccessError):
            self._crear_ticket(self.maquina_a, self.vendedor_b, 'Reclamo ajeno')
        with self.assertRaises(AccessError):
            self.ticket_a.with_user(self.vendedor_b).action_enviar_ticket()

    def test_03_miembro_del_equipo_en_portal_y_api(self):
        self.authenticate('vendedor_b', 'vendedor_b')
        maquinas = self.url_open('/my/posventa/maquinas').text
        self.assertIn('OF-PERT-B', maquinas)
        self.assertNotIn('OF-PERT-A', maquinas)
        ajena = self.url_open(f'/my/posventa/maquina/{self.maquina_a.id}')
        self.assertTrue(ajena.url.endswith('/my/posventa/maquinas'))
        self.assertNotIn('OF-PERT-A', ajena.text)
        self.logout()

        Clave = self.env['pv.api.clave'].with_user(self.user_admin)
        with self.assertRaises(UserError):
            Clave._generar(self.concesionario_a, self.vendedor_b, 'Ajena', 30)
        cabecera = {'Authorization': 'Bearer %s' % Clave._generar(self.concesionario_b, self.vendedor_b, 'Propia', 30)}
        propio = self.url_open('/posventa/api/v1/concesionario', headers=cabecera)
        self.assertEqual(propio.json()['datos']['nombre'], 'Concesionario B (Córdoba)')
        ofs = [m['of'] for m in self.url_open('/posventa/api/v1/maquinas', headers=cabecera).json()['datos']]
        self.assertEqual(ofs, ['OF-PERT-B'])
        self.assertEqual(self.url_open('/posventa/api/v1/maquinas/OF-PERT-A', headers=cabecera).status_code, 404)

    def test_04_deja_de_pertenecer_al_salir_del_equipo(self):
        """Las reglas se evalúan en cada consulta: no queda nada guardado de la pertenencia anterior."""
        Maquina = self.env['pv.maquina'].with_user(self.vendedor_b)
        self.assertEqual(Maquina.search([]), self.maquina_b)
        membresia = self.env['crm.team.member'].search([('user_id', '=', self.vendedor_b.id)])
        membresia.active = False
        self.assertFalse(self.vendedor_b._concesionarios())
        self.assertFalse(Maquina.search([]))
        with self.assertRaises(AccessError):
            self.maquina_b.with_user(self.vendedor_b).read(['of'])
        membresia.active = True
        self.assertEqual(Maquina.search([]), self.maquina_b)
        # Equipo archivado: tampoco cuenta
        self.assertEqual(self._concesionarios_segun_reglas(self.lider_b), self.concesionario_b)
        self.equipo_b.active = False
        self.assertFalse(self.lider_b._concesionarios())
        self.assertFalse(self._concesionarios_segun_reglas(self.lider_b))
        self.assertFalse(Maquina.search([]))

    # --- De dos concesionarios ---
    def test_10_usuario_de_dos_concesionarios_ve_los_dos(self):
        self.assertEqual(self.doble._concesionarios(), self.concesionario_a | self.concesionario_b)
        self.assertEqual(self.env['pv.maquina'].with_user(self.doble).search([]), self.maquina_a | self.maquina_b)
        self.assertEqual(self.env['pv.ticket'].with_user(self.doble).search([]), self.ticket_a | self.ticket_b)
        self.assertEqual(self.env['pv.certificado'].with_user(self.doble).search([]),
                         (self.maquina_a | self.maquina_b).certificado_ids)
        # Y nada de un tercero
        tercero = self.env['res.partner'].create({'name': 'Concesionario C', 'is_company': True, 'es_concesionario': True})
        maquina_c = self._crear_maquina('OF-PERT-C', tercero)
        self.assertNotIn(maquina_c, self.env['pv.maquina'].with_user(self.doble).search([]))
        with self.assertRaises(AccessError):
            maquina_c.with_user(self.doble).read(['of'])

    def test_11_usuario_de_dos_concesionarios_opera_con_el_de_su_contacto(self):
        self.assertEqual(self._actual(self.doble), self.concesionario_a)
        self.assertTrue(self.concesionario_a._pv_opera(self.doble))
        self.assertFalse(self.concesionario_b._pv_opera(self.doble))
        certificado = self.env['pv.certificado'].with_user(self.doble).create(self._vals_certificado(self.maquina_a, 'feu'))
        self.assertEqual(certificado.concesionario_id, self.concesionario_a)
        # Lo de B lo ve, pero no carga ni opera en su nombre
        with self.assertRaises(ValidationError):
            self.env['pv.certificado'].with_user(self.doble).create(self._vals_certificado(self.maquina_b, 'feu'))
        with self.assertRaises(AccessError):
            self.ticket_b.with_user(self.doble).action_enviar_ticket()
        with self.assertRaises(AccessError):
            self.maquina_b.with_user(self.doble).action_solicitar_liberacion('No corresponde')
        estado = self.env['res.country.state'].search([('country_id.code', '=', 'AR')], limit=1)
        self.maquina_a.estado = self.maquina_b.estado = 'stock'
        with self.assertRaises(AccessError):
            self.maquina_b.with_user(self.doble)._iniciar_transferencia(self.concesionario_a, estado, 'Rosario')
        # Un traslado hacia B no lo acepta quien opera como A
        self.maquina_a.with_user(self.doble)._iniciar_transferencia(self.concesionario_b, estado, 'Córdoba')
        self.assertFalse(self.maquina_a.with_user(self.doble).es_concesionario_destino)
        with self.assertRaises(AccessError):
            self.maquina_a.with_user(self.doble).action_aceptar_transferencia()
        # La clave de la API es del concesionario con el que opera
        Clave = self.env['pv.api.clave'].with_user(self.user_admin)
        with self.assertRaises(UserError):
            Clave._generar(self.concesionario_b, self.doble, 'De B', 30)
        cabecera = {'Authorization': 'Bearer %s' % Clave._generar(self.concesionario_a, self.doble, 'De A', 30)}
        respuesta = self.url_open('/posventa/api/v1/concesionario', headers=cabecera)
        self.assertEqual(respuesta.json()['datos']['nombre'], 'Concesionario A (Rosario)')

    def test_12_usuario_de_dos_concesionarios_en_el_portal(self):
        self.authenticate('vendedor_doble', 'vendedor_doble')
        self.assertIn('Concesionario A (Rosario)', self.url_open('/my/posventa').text)
        maquinas = self.url_open('/my/posventa/maquinas').text
        self.assertIn('OF-PERT-A', maquinas)
        self.assertNotIn('OF-PERT-B', maquinas)
        tickets = self.url_open('/my/posventa/tickets').text
        self.assertIn(self.ticket_a.name, tickets)
        self.assertNotIn(self.ticket_b.name, tickets)

    # --- Las reglas y la definición base dicen lo mismo ---
    def test_20_reglas_iguales_a_la_pertenencia_base(self):
        """Para cada usuario, las ir.rule dejan ver exactamente lo de res.users._concesionarios()."""
        sin_nada = self._crear_usuario('sin_concesionario', [self.group_internal, self.group_concesionario])
        # Un equipo interno (sin concesionario) no da pertenencia
        interno = self.env['crm.team'].create({'name': 'Equipo interno', 'user_id': sin_nada.id})
        self.assertFalse(interno.concesionario_id)
        # Miembro archivado de A y activo de B
        archivado = self._crear_usuario('miembro_archivado', [self.group_internal, self.group_concesionario])
        self._sumar_al_equipo(self.equipo_a, archivado).active = False
        self._sumar_al_equipo(self.equipo_b, archivado)
        esperados = {
            self.user_concesionario_a: self.concesionario_a,
            self.user_concesionario_b: self.concesionario_b,
            self.vendedor_b: self.concesionario_b,
            self.lider_b: self.concesionario_b,
            self.doble: self.concesionario_a | self.concesionario_b,
            sin_nada: self.env['res.partner'],
            archivado: self.concesionario_b,
        }
        for usuario, concesionarios in esperados.items():
            with self.subTest(usuario=usuario.login):
                self.assertEqual(usuario._concesionarios(), concesionarios)
                self.assertEqual(self._concesionarios_segun_reglas(usuario), concesionarios)
                tickets = self.env['pv.ticket'].with_user(usuario).search([])
                self.assertEqual(tickets, (self.ticket_a | self.ticket_b).filtered(
                    lambda t: t.concesionario_id in concesionarios))
                # La verificación registro por registro (lectura y escritura) dice lo mismo que la búsqueda
                for ticket in self.ticket_a | self.ticket_b:
                    for operacion in ('read', 'write'):
                        self.assertEqual(ticket.with_user(usuario).has_access(operacion),
                                         ticket.concesionario_id in concesionarios)

    def test_21_empresa_que_deja_de_ser_concesionario(self):
        self.assertEqual(self._concesionarios_segun_reglas(self.user_concesionario_b), self.concesionario_b)
        self.concesionario_b.es_concesionario = False
        for usuario in (self.user_concesionario_b, self.vendedor_b, self.lider_b):
            self.assertFalse(usuario._concesionarios())
            self.assertFalse(self._concesionarios_segun_reglas(usuario))
            self.assertFalse(self._actual(usuario))
        self.assertEqual(self._concesionarios_segun_reglas(self.doble), self.concesionario_a)

    def test_22_contacto_que_cambia_de_empresa(self):
        """Al pasar el contacto a otra empresa, las reglas dejan de mostrar lo de la anterior en el momento.

        Con un usuario portal, que pertenece solo por su contacto (uno interno pertenece además por el equipo de
        ventas del concesionario)."""
        portal = self._crear_usuario_concesionario_portal('portal_cambia', self.concesionario_a)
        Maquina = self.env['pv.maquina'].with_user(portal)
        self.assertEqual(Maquina.search([]), self.maquina_a)
        portal.partner_id.parent_id = self.concesionario_b
        self.assertEqual(Maquina.search([]), self.maquina_b)
        with self.assertRaises(AccessError):
            self.maquina_a.with_user(portal).read(['of'])
        portal.partner_id.parent_id = False
        self.assertFalse(Maquina.search([]))

    # --- El concesionario es una empresa marcada como tal ---
    def test_30_no_se_traslada_a_una_empresa_que_no_es_concesionario(self):
        estado = self.env['res.country.state'].search([('country_id.code', '=', 'AR')], limit=1)
        self.maquina_a.estado = 'stock'
        empresa = self.env['res.partner'].create({'name': 'Empresa cualquiera', 'is_company': True})
        for destino in (empresa, self.user_concesionario_b.partner_id, self.env['res.partner']):
            with self.assertRaises(UserError):
                self.maquina_a.with_user(self.user_concesionario_a)._iniciar_transferencia(destino, estado, 'Rosario')
        catalogo = self.env['pv.maquina'].with_user(self.user_concesionario_a).get_transfer_catalog_data()
        ids = [c['id'] for c in catalogo['concesionarios']]
        self.assertIn(self.concesionario_b.id, ids)
        self.assertNotIn(empresa.id, ids)

    def test_33_nombre_de_otro_concesionario(self):
        """Un usuario portal no lee la empresa de otro concesionario: ve solo su nombre, donde corresponde. (Uno
        interno lee contactos según las reglas de Odoo; con el cotizador, según las de usuarios externos.)"""
        portal_a = self._crear_usuario_concesionario_portal('portal_nombre_a', self.concesionario_a)
        portal_b = self._crear_usuario_concesionario_portal('portal_nombre_b', self.concesionario_b)
        estado = self.env['res.country.state'].search([('country_id.code', '=', 'AR')], limit=1)
        self.maquina_b.estado = 'stock'
        self.maquina_b.with_user(portal_b)._iniciar_transferencia(self.concesionario_a, estado, 'Rosario')
        with self.assertRaises(AccessError):
            self.concesionario_b.with_user(portal_a).read(['name'])
        # El destino ve quién le propone el traslado; el origen, a quién
        self.authenticate('portal_nombre_a', 'portal_nombre_a')
        self.assertIn('Concesionario B (Córdoba)', self.url_open('/my/posventa').text)
        self.authenticate('portal_nombre_b', 'portal_nombre_b')
        self.assertIn('Concesionario A (Rosario)', self.url_open('/my/posventa/maquinas?estado=pendiente').text)
        self.assertIn('Concesionario A (Rosario)', self.url_open(f'/my/posventa/maquina/{self.maquina_b.id}').text)
        self.logout()
        # Tras el traslado, A ve el certificado que cargó B, con el nombre del emisor, y lo encuentra por ese nombre
        self.maquina_b.with_user(self.user_concesionario_a).action_aceptar_transferencia()
        Certificado = self.env['pv.certificado'].with_user(self.user_concesionario_a)
        encontrados = Certificado.get_portal_list_data(search_term='Concesionario B')
        self.assertEqual([c['id'] for c in encontrados], self.maquina_b.certificado_ids.ids)
        self.assertEqual(encontrados[0]['concesionario_name'], 'Concesionario B (Córdoba)')
        self.assertFalse(Certificado.get_portal_list_data(search_term='Concesionario Inexistente'))

    def test_31_el_admin_de_posventa_administra_concesionarios(self):
        self.assertTrue(self.user_admin.has_group('concesionarios.group_concesionarios_admin'))
        self.assertFalse(self.user_staff.has_group('concesionarios.group_concesionarios_admin'))
        nuevo = self.env['res.partner'].with_user(self.user_admin).create({
            'name': 'Concesionario Nuevo', 'is_company': True, 'es_concesionario': True, 'codigo_sap': '30000999'})
        self.assertTrue(nuevo.concesionario_equipo_id)
        self.assertEqual(nuevo.with_user(self.user_admin).pv_maquina_count, 0)
        with self.assertRaises(AccessError):
            self.env['res.partner'].with_user(self.user_staff).create({
                'name': 'Otro', 'is_company': True, 'es_concesionario': True})

    def test_32_contadores_y_ficha(self):
        concesionario = self.concesionario_a.with_user(self.user_admin)
        self.assertEqual(concesionario.pv_maquina_count, 1)
        self.assertEqual(concesionario.pv_ticket_count, 1)
        # El Staff no ve los reclamos en borrador
        self.assertEqual(self.concesionario_a.with_user(self.user_staff).pv_ticket_count, 0)
        self.assertEqual(concesionario.action_pv_view_maquinas()['domain'], [('concesionario_id', '=', concesionario.id)])
        self.assertEqual(self.env['pv.ticket'].search(concesionario.action_pv_view_tickets()['domain']), self.ticket_a)
        # La ficha de la empresa se abre con los botones de posventa
        vista = self.env['res.partner'].with_user(self.user_admin).get_view(view_type='form')['arch']
        for boton in ('action_pv_gestionar_acceso_portal', 'action_pv_sumar_usuario_interno',
                      'action_pv_generar_clave_api', 'action_pv_view_maquinas', 'pv_api_clave_ids'):
            self.assertIn(boton, vista)
        # Quien no es de posventa abre la ficha sin esos campos
        ajeno = self._crear_usuario('interno_sin_posventa', [self.group_internal])
        self.assertNotIn('pv_maquina_count', self.env['res.partner'].with_user(ajeno).get_view(view_type='form')['arch'])
