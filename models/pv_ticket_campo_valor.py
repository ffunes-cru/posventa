# Part of Crucianelli Posventa Module
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class PvTicketCampoValor(models.Model):
    _name = 'pv.ticket.campo.valor'
    _description = 'Valor de Campo Adicional en Ticket'
    _order = 'campo_sequence, id'

    ticket_id = fields.Many2one(
        'pv.ticket',
        string='Ticket',
        required=True,
        ondelete='cascade',
    )
    campo_id = fields.Many2one(
        'pv.subsistema.campo',
        string='Campo',
        required=True,
        ondelete='cascade',
    )
    campo_nombre = fields.Char(
        related='campo_id.name',
        string='Etiqueta',
    )
    campo_tipo = fields.Selection(
        related='campo_id.tipo_campo',
        string='Tipo',
    )
    campo_obligatorio = fields.Boolean(
        related='campo_id.obligatorio',
    )
    campo_opciones = fields.Text(
        related='campo_id.opciones',
    )
    campo_sequence = fields.Integer(
        related='campo_id.sequence',
        store=True,
    )
    valor = fields.Char(
        string='Valor',
    )

    @api.constrains('valor', 'campo_id')
    def _check_valor_es_una_opcion(self):
        """En un campo de tipo Selección el valor es una de sus opciones (el asistente del portal solo deja elegirlas)."""
        for rec in self:
            if rec.campo_tipo != 'seleccion' or not rec.valor:
                continue
            opciones = [o.strip() for o in (rec.campo_opciones or '').split('|') if o.strip()]
            if rec.valor not in opciones:
                raise ValidationError(_('"%(valor)s" no es una opción del campo %(campo)s. Opciones: %(opciones)s.',
                                        valor=rec.valor, campo=rec.campo_nombre, opciones=', '.join(opciones)))

    @api.model_create_multi
    def create(self, vals_list):
        """Crea valores; un concesionario, solo en sus tickets en Borrador (_check_ticket_editable()).

        @param vals_list Lista de diccionarios de valores.
        @return Los valores creados.
        """
        self._check_ticket_editable(self.env['pv.ticket'].browse(
            [vals['ticket_id'] for vals in vals_list if vals.get('ticket_id')]))
        return super().create(vals_list)

    def write(self, vals):
        """Escribe; un concesionario, solo en sus tickets en Borrador y sin pasar el valor a otro ticket.

        @param vals Valores a escribir.
        @return True.
        """
        nuevo = self.env['pv.ticket'].browse(vals['ticket_id']) if vals.get('ticket_id') else self.env['pv.ticket']
        self._check_ticket_editable(self.ticket_id | nuevo)
        return super().write(vals)

    def _check_ticket_editable(self, tickets):
        """La información adicional la carga el concesionario con el ticket en Borrador: enviado, queda fija (como
        el resto de lo que cargó, pv.ticket._check_write_permitido()). Sin esto la cambiaba por RPC después de enviar,
        o pasaba un valor suyo al ticket de otro concesionario.

        @param tickets pv.ticket afectados.
        @throws AccessError Si no puede modificar alguno de los tickets.
        @throws UserError Si alguno ya fue enviado.
        """
        if self.env.su or self.env.user.has_group('posventa.group_pv_staff'):
            return
        tickets.check_access('write')
        if any(ticket.estado != 'borrador' for ticket in tickets):
            raise UserError(_("La información adicional no se puede modificar una vez enviado el ticket."))
