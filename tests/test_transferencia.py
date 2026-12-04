# Part of Crucianelli Posventa Module
from .common import TestPosventaCommon, DUMMY_PDF_BASE64
from odoo.exceptions import UserError
from odoo import fields


class TestTransferenciaMaquina(TestPosventaCommon):

    def setUp(self):
        super().setUp()
        self.state_cba = self.env['res.country.state'].search([('country_id.code', '=', 'AR'), ('code', '=', 'X')], limit=1)
        if not self.state_cba:
            self.state_cba = self.env['res.country.state'].search([], limit=1)
        self.maquina = self.env['pv.maquina'].create({
            'tipo': 'plantor',
            'of': 'OF-TRANSF-001',
            'concesionario_id': self.concesionario_a.id,
            'ciudad': 'Rosario',
        })
        # Load FRU so it is in STOCK
        self.fru = self.env['pv.certificado'].create({
            'maquina_id': self.maquina.id,
            'tipo': 'fru',
            'fecha': fields.Date.today(),
            'archivo': DUMMY_PDF_BASE64,
            'archivo_nombre': 'fru.pdf',
        })
        self.assertEqual(self.maquina.estado, 'stock')

    def test_01_propose_and_cancel_transfer(self):
        """Concesionario A proposes transfer and cancels it."""
        self.maquina.with_user(self.user_concesionario_a).action_iniciar_transferencia_portal(
            concesionario_destino_id=self.concesionario_b.id,
            provincia_destino_id=self.state_cba.id,
            ciudad_destino='Marcos Juárez'
        )
        self.assertEqual(self.maquina.estado, 'pendiente')
        self.assertEqual(self.maquina.concesionario_destino_id, self.concesionario_b)

        # Cancel transfer
        self.maquina.with_user(self.user_concesionario_a).action_cancelar_transferencia()
        self.assertEqual(self.maquina.estado, 'stock')
        self.assertFalse(self.maquina.concesionario_destino_id)

    def test_02_accept_transfer_workflow(self):
        """Concesionario A proposes transfer and Concesionario B accepts."""
        self.maquina.with_user(self.user_concesionario_a).action_iniciar_transferencia_portal(
            concesionario_destino_id=self.concesionario_b.id,
            provincia_destino_id=self.state_cba.id,
            ciudad_destino='Marcos Juárez'
        )

        # Unauthorized user (Concesionario A or random user) cannot accept
        with self.assertRaises(UserError):
            self.maquina.with_user(self.user_concesionario_a).action_aceptar_transferencia()

        # Destination Concesionario B accepts
        self.maquina.with_user(self.user_concesionario_b).action_aceptar_transferencia()

        self.assertEqual(self.maquina.concesionario_id, self.concesionario_b)
        self.assertEqual(self.maquina.estado, 'liberada')
        self.assertEqual(self.fru.estado_certificado, 'archivado_traslado')
        self.assertEqual(self.fru.concesionario_id, self.concesionario_a)
        self.assertFalse(self.maquina.tiene_fru)

        # Concesionario B can see the archived certificate issued by A on their machine
        certs_b = self.env['pv.certificado'].with_user(self.user_concesionario_b).search([('maquina_id', '=', self.maquina.id)])
        self.assertIn(self.fru, certs_b)

        # Concesionario B can now upload a new FRU from scratch
        new_fru_b = self.env['pv.certificado'].with_user(self.user_concesionario_b).create({
            'maquina_id': self.maquina.id,
            'tipo': 'fru',
            'fecha': fields.Date.today(),
            'archivo': DUMMY_PDF_BASE64,
            'archivo_nombre': 'fru_b.pdf',
        })
        self.assertEqual(new_fru_b.estado_certificado, 'vigente')
        self.assertEqual(new_fru_b.concesionario_id, self.concesionario_b)
        self.assertEqual(self.maquina.estado, 'stock')
        self.assertTrue(self.maquina.tiene_fru)

    def test_03_reject_transfer_workflow(self):
        """Concesionario B rejects transfer; machine returns to A in stock."""
        self.maquina.with_user(self.user_concesionario_a).action_iniciar_transferencia_portal(
            concesionario_destino_id=self.concesionario_b.id,
            provincia_destino_id=self.state_cba.id,
            ciudad_destino='Marcos Juárez'
        )

        self.maquina.with_user(self.user_concesionario_b).action_rechazar_transferencia()
        self.assertEqual(self.maquina.concesionario_id, self.concesionario_a)
        self.assertEqual(self.maquina.estado, 'stock')
        self.assertFalse(self.maquina.concesionario_destino_id)

    def test_04_transfer_archives_previous_certificates(self):
        """Previous certificates are marked as 'archivado_traslado', machine returns to liberada, fecha_liberacion resets."""
        self.fru.sudo().write({'estado_certificado': 'vencido'})

        self.maquina.with_user(self.user_concesionario_a).action_iniciar_transferencia_portal(
            concesionario_destino_id=self.concesionario_b.id,
            provincia_destino_id=self.state_cba.id,
            ciudad_destino='Marcos Juárez'
        )

        self.maquina.with_user(self.user_concesionario_b).action_aceptar_transferencia()

        self.assertEqual(self.maquina.concesionario_id, self.concesionario_b)
        self.assertEqual(self.fru.estado_certificado, 'archivado_traslado')
        self.assertEqual(self.maquina.estado, 'liberada')
        self.assertEqual(self.maquina.fecha_liberacion, fields.Date.today())

    def _reclamo(self, enviar=False):
        ticket = self.env['pv.ticket'].with_user(self.user_concesionario_a).create({
            'maquina_id': self.maquina.id,
            'desvio_tipo_id': self.desvio_rotura.id,
            'descripcion': 'Manguera cortada',
            'acciones_realizadas': 'Se fotografió',
        })
        if enviar:
            ticket.with_user(self.user_concesionario_a).portal_adjuntar_archivo(
                'foto.png', DUMMY_PDF_BASE64, 'image/png')
            ticket.with_user(self.user_concesionario_a).action_enviar_ticket()
        return ticket

    def _trasladar(self):
        self.maquina.with_user(self.user_concesionario_a).action_iniciar_transferencia_portal(
            concesionario_destino_id=self.concesionario_b.id,
            provincia_destino_id=self.state_cba.id,
            ciudad_destino='Marcos Juárez',
        )
        self.maquina.with_user(self.user_concesionario_b).action_aceptar_transferencia()

    def test_05_transfer_deletes_drafts_and_keeps_sent_claims(self):
        """El traslado borra los borradores (con nota) y los reclamos enviados pasan al concesionario nuevo."""
        borrador = self._reclamo()
        numero = borrador.name
        enviado = self._reclamo(enviar=True)
        self.assertEqual(enviado.estado, 'abierto')

        self._trasladar()

        self.assertFalse(borrador.exists())
        self.assertTrue(enviado.exists())
        self.assertEqual(enviado.concesionario_id, self.concesionario_b)
        notas = self.maquina.message_ids.mapped('body')
        self.assertTrue(any(numero in str(n) for n in notas), "falta la nota con el número del borrador borrado")

    def test_06_release_deletes_drafts(self):
        """Liberar la máquina también borra los borradores y deja la nota."""
        borrador = self._reclamo()
        numero = borrador.name

        self.maquina._liberar('Prueba')

        self.assertFalse(borrador.exists())
        self.assertTrue(any(numero in str(n) for n in self.maquina.message_ids.mapped('body')))

    def test_07_release_closes_claims_in_progress(self):
        """Liberar la máquina cierra los reclamos en curso, con marca, y no se pueden reabrir."""
        enviado = self._reclamo(enviar=True)
        tomado = self._reclamo(enviar=True)
        tomado.with_user(self.user_staff).action_tomar_ticket()

        self.maquina._liberar('Canje')

        for ticket in (enviado, tomado):
            self.assertEqual(ticket.estado, 'cerrado')
            self.assertTrue(ticket.cerrado_por_liberacion)
            self.assertTrue(ticket.fecha_cierre)
            self.assertIn('Canje', ticket.solucion_aplicada)
        notas = ' '.join(str(n) for n in self.maquina.message_ids.mapped('body'))
        self.assertIn(enviado.name, notas)
        self.assertIn(tomado.name, notas)
        with self.assertRaises(UserError):
            tomado.with_user(self.user_admin).action_back_to_aceptado()
        self.assertEqual(self.env['pv.ticket']._get_kpis_promedio([('id', 'in', (enviado | tomado).ids)])['avg_t3'], 0)
