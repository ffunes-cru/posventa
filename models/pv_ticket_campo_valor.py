# Part of Crucianelli Posventa Module
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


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
