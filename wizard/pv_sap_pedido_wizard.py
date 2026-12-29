# Part of Crucianelli Posventa Module
from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError


class PvSapPedidoWizard(models.TransientModel):
    """Pedido de SAP de un reclamo, con sus posiciones y remitos: lo mismo que ve el concesionario en el portal.

    Se lee de SAP al abrirlo y los datos viven solo en este asistente: no se guardan en Odoo.
    """
    _name = 'pv.sap.pedido.wizard'
    _description = 'Pedido de SAP de un reclamo'

    ticket_id = fields.Many2one('pv.ticket', string='Ticket', required=True, readonly=True, ondelete='cascade')
    concesionario_id = fields.Many2one(related='ticket_id.concesionario_id')
    pedido = fields.Char(string='Pedido', readonly=True)
    fecha = fields.Date(string='Creado el', readonly=True)
    aviso = fields.Char(string='Aviso', readonly=True)
    estado_entrega = fields.Char(string='Entrega', readonly=True)
    posicion_ids = fields.One2many('pv.sap.pedido.wizard.linea', 'wizard_id', string='Posiciones', readonly=True,
                                   domain=[('entrega', '=', False)])
    remito_ids = fields.One2many('pv.sap.pedido.wizard.linea', 'wizard_id', string='Remitos', readonly=True,
                                 domain=[('entrega', '!=', False)])

    @api.model
    def _abrir(self, ticket):
        """Lee de SAP el pedido del reclamo y devuelve la acción que lo muestra."""
        ticket._check_staff()
        Consulta = self.env['pv.sap']
        # Filtrado por el concesionario del ticket: un número mal cargado no muestra el pedido de otro
        fila = Consulta._leer_pedido(ticket.sap_numero_pedido, concesionario=ticket.concesionario_id)
        if not fila:
            raise UserError(_('SAP no tiene el pedido %(pedido)s para el concesionario %(concesionario)s.',
                              pedido=ticket.sap_numero_pedido, concesionario=ticket.concesionario_id.name))
        pedido = Consulta._presentar(fila)
        asistente = self.create({
            'ticket_id': ticket.id,
            'pedido': pedido.get('Pedido'),
            'fecha': pedido.get('FechaCreacion'),
            'aviso': pedido.get('Aviso'),
            'estado_entrega': pedido.get('EstadoEntregaTexto'),
            'posicion_ids': [Command.create(self._linea(p)) for p in pedido.get('_Posicion') or []],
            'remito_ids': [Command.create(self._linea(p)) for p in pedido.get('_RemitoPosicion') or []],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pedido %s', asistente.pedido),
            'res_model': self._name,
            'res_id': asistente.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.model
    def _linea(self, posicion):
        return {
            'entrega': posicion.get('Entrega') or False,
            'posicion': posicion.get('Posicion'),
            'material': posicion.get('Material'),
            'descripcion': posicion.get('Descripcion'),
            'cantidad': posicion.get('Cantidad') or 0,
            'unidad': posicion.get('Unidad'),
            'estado': posicion.get('EstadoRechazoTexto') or posicion.get('EstadoEntregaTexto'),
        }


class PvSapPedidoWizardLinea(models.TransientModel):
    _name = 'pv.sap.pedido.wizard.linea'
    _description = 'Posición de un pedido o remito de SAP'
    _order = 'entrega, id'

    wizard_id = fields.Many2one('pv.sap.pedido.wizard', required=True, ondelete='cascade')
    entrega = fields.Char(string='Entrega', readonly=True, help='Vacío en las posiciones del pedido.')
    posicion = fields.Char(string='Pos.', readonly=True)
    material = fields.Char(string='Código', readonly=True)
    descripcion = fields.Char(string='Descripción', readonly=True)
    cantidad = fields.Float(string='Cantidad', readonly=True)
    unidad = fields.Char(string='Unidad', readonly=True)
    estado = fields.Char(string='Estado', readonly=True)
