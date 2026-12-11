# Part of Crucianelli Posventa Module
"""Revisión de seguridad de diciembre 2026: un test por hallazgo, con el caso mínimo.

Cada uno intenta por RPC (o por el ORM, como lo haría el cliente web) algo que un concesionario no tiene que poder
hacer, o mira algo que no tiene que ver.
"""
import base64

from odoo import fields
from odoo.exceptions import UserError

from .common import DUMMY_PDF_BASE64, TestPosventaCommon
from .test_api_lectura import ApiCase

## Un rechazo de negocio: AccessError y ValidationError son UserError.
RECHAZO = UserError


class TestRevisionSeguridad(TestPosventaCommon):

    def setUp(self):
        super().setUp()
        hoy = fields.Date.today()

        def maquina(of, conc):
            m = self.env['pv.maquina'].create({'tipo': 'plantor', 'of': of, 'concesionario_id': conc.id})
            self.env['pv.certificado'].create({'maquina_id': m.id, 'tipo': 'fru', 'fecha': hoy,
                                               'archivo': DUMMY_PDF_BASE64, 'archivo_nombre': 'fru.pdf'})
            return m

        self.maquina_a = maquina('OF-REV-A', self.concesionario_a)
        self.maquina_b = maquina('OF-REV-B', self.concesionario_b)
        self.ticket_a = self.env['pv.ticket'].with_user(self.user_concesionario_a).create({
            'maquina_id': self.maquina_a.id, 'desvio_tipo_id': self.desvio_faltante.id,
            'descripcion': 'Falta manual', 'multimedia_url': 'https://drive.google.com/test-file',
        })
        self.como_a = self.ticket_a.with_user(self.user_concesionario_a)

    # --- 1. Campos calculados del borrador ---
    def test_01_no_escribe_campos_calculados_del_borrador(self):
        for vals in ({'concesionario_id': self.concesionario_b.id}, {'garantia_vigente': True},
                     {'tipo_ticket': 'pre_pm'}, {'of': 'OF-FALSA'}, {'cliente_id': self.cliente_final.id},
                     {'name': 'TK-0000001'}):
            with self.subTest(vals=vals), self.assertRaises(RECHAZO):
                self.como_a.write(vals)
        self.assertEqual(self.ticket_a.concesionario_id, self.concesionario_a)
        self.assertFalse(self.ticket_a.with_user(self.user_concesionario_b).search_count([('id', '=', self.ticket_a.id)]))

    def test_01b_no_elige_el_numero_al_crear(self):
        ticket = self.env['pv.ticket'].with_user(self.user_concesionario_a).create({
            'maquina_id': self.maquina_a.id, 'desvio_tipo_id': self.desvio_faltante.id,
            'descripcion': 'Otro', 'name': self.ticket_a.name})
        self.assertNotEqual(ticket.name, self.ticket_a.name)

    # --- 4. Información adicional después de enviar ---
    def test_04_informacion_adicional_congelada_y_de_su_ticket(self):
        campo = self.env['pv.subsistema.campo'].create({'name': 'Horas', 'subsistema_id': self.subsistema.id, 'tipo_campo': 'texto'})
        linea = self.env['pv.ticket.campo.valor'].with_user(self.user_concesionario_a).create(
            {'ticket_id': self.ticket_a.id, 'campo_id': campo.id, 'valor': '10'})
        ticket_b = self.env['pv.ticket'].with_user(self.user_concesionario_b).create({
            'maquina_id': self.maquina_b.id, 'desvio_tipo_id': self.desvio_faltante.id, 'descripcion': 'B'})
        with self.assertRaises(RECHAZO):
            linea.write({'ticket_id': ticket_b.id})
        self.ticket_a.sudo().with_context(pv_transicion_estado=True).write({'estado': 'abierto'})
        with self.assertRaises(RECHAZO):
            linea.write({'valor': '99'})
        with self.assertRaises(RECHAZO):
            self.env['pv.ticket.campo.valor'].with_user(self.user_concesionario_a).create(
                {'ticket_id': self.ticket_a.id, 'campo_id': campo.id, 'valor': 'nuevo'})
        self.assertEqual(linea.sudo().valor, '10')

    # --- 5. Nombre de cualquier contacto por su id ---
    def test_05_no_lee_contactos_ajenos_por_el_operador(self):
        """Con un usuario portal, que no lee cualquier contacto (uno interno lee contactos según las reglas de Odoo;
        con el cotizador, según las de usuarios externos)."""
        portal = self._crear_usuario_concesionario_portal('portal_operador', self.concesionario_a)
        ticket = self.env['pv.ticket'].with_user(portal).create({
            'maquina_id': self.maquina_a.id, 'desvio_tipo_id': self.desvio_faltante.id, 'descripcion': 'Portal'})
        ajeno = self.env['res.partner'].create({'name': 'Persona ajena'})
        with self.assertRaises(RECHAZO):
            ticket.write({'operador_id': ajeno.id})
        self.assertNotEqual(ticket.operador_id, ajeno)

    # --- 7. Archivos pesados en un reclamo cerrado ---
    def test_07_no_sube_archivos_a_un_reclamo_cerrado(self):
        from ..controllers.multimedia import ErrorDeSubida, recibir_fragmento
        self.ticket_a.sudo().with_context(pv_transicion_estado=True).write({'estado': 'cerrado'})
        try:
            recibir_fragmento(self.como_a, 'uuid-rev', 'video.mp4', 0, 1, 4, lambda f: None)
        except (ErrorDeSubida, UserError):
            return
        self.fail('se aceptó un archivo para un reclamo cerrado')


class TestRevisionSeguridadApi(ApiCase):

    # --- 2. Adjuntos internos del Staff ---
    def test_02_adjuntos_del_staff_no_se_listan(self):
        self.ticket_a.with_user(self.user_concesionario_a).action_enviar_ticket()  # el Staff no ve borradores
        como_staff = self.ticket_a.with_user(self.user_staff)
        como_staff.message_post(body='Nota interna', subtype_xmlid='mail.mt_note', attachments=[
            ('interno.pdf', b'interno')])
        # Como el asistente de cierre: un adjunto suelto del ticket, en una nota registrada por el Staff
        garantia = self.env['ir.attachment'].create({'name': 'garantia.pdf', 'datas': base64.b64encode(b'garantia'),
                                                     'res_model': 'pv.ticket', 'res_id': self.ticket_a.id})
        como_staff._message_log(body='Cierre', attachment_ids=garantia.ids)
        # Lo que sube el concesionario se sigue listando
        self.ticket_a.with_user(self.user_concesionario_a).portal_adjuntar_archivo(
            'foto.png', base64.b64encode(b'foto').decode(), 'image/png')
        nombres = [a['nombre'] for a in self._datos(f'/reclamos/{self.ticket_a.name}')['archivos']]
        self.assertNotIn('interno.pdf', nombres)
        self.assertNotIn('garantia.pdf', nombres)
        self.assertIn('foto.png', nombres)

    # --- 9. Errores de la API que no eran JSON ---
    def test_09_desde_enorme_es_un_error_json(self):
        respuesta = self._get('/reclamos', desde=10 ** 20)
        self.assertIn(respuesta.status_code, (200, 422))
        self.assertTrue(respuesta.headers.get('Content-Type', '').startswith('application/json'))
