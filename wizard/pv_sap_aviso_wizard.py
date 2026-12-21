# Part of Crucianelli Posventa Module
from odoo import Command, fields, models, _
from odoo.exceptions import UserError

from odoo.addons.sap_conexion.models.sap_consulta import MAX_FILAS

from ..models.pv_ticket import ESTADOS_CARGA_SAP


class PvSapAvisoWizard(models.TransientModel):
    """Ayuda de búsqueda de los números de SAP de un reclamo.

    Lee de SAP los avisos de servicio del concesionario del ticket (cada uno con su orden y su pedido) y copia
    al ticket los del aviso elegido. Los resultados viven solo en este asistente: no se guardan en Odoo.
    """
    _name = 'pv.sap.aviso.wizard'
    _description = 'Búsqueda de avisos en SAP'

    ticket_id = fields.Many2one('pv.ticket', string='Ticket', required=True, readonly=True, ondelete='cascade')
    concesionario_id = fields.Many2one(related='ticket_id.concesionario_id')
    numero = fields.Char(string='Nro. de aviso',
                         help='Alcanza con una parte del número. Si se completa, se ignoran las fechas.')
    desde = fields.Date(string='Creado desde')
    hasta = fields.Date(string='Creado hasta')
    buscado = fields.Boolean()
    incompleto = fields.Boolean(help='SAP devolvió el máximo de avisos por consulta: puede haber más.')
    linea_ids = fields.One2many('pv.sap.aviso.wizard.linea', 'wizard_id', string='Avisos')

    def action_buscar(self):
        self.ensure_one()
        self.ticket_id._check_staff()
        # El concesionario no se elige: es siempre el del ticket
        filas = self.env['pv.sap']._buscar_avisos(
            desde=self.desde, hasta=self.hasta, numero=self.numero, concesionario=self.concesionario_id)
        Consulta = self.env['pv.sap']
        lineas = [Command.clear()]
        for fila in map(Consulta._presentar, filas):
            lineas.append(Command.create({
                'aviso': fila.get('Aviso'), 'orden': fila.get('Orden'), 'pedido': fila.get('Pedido'),
                'material': fila.get('Material'), 'numero_serie': fila.get('NumeroSerie'),
                'fecha': fila.get('FechaCreacion'),
            }))
        self.write({'linea_ids': lineas, 'buscado': True, 'incompleto': len(filas) >= MAX_FILAS})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Buscar aviso en SAP'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


class PvSapAvisoWizardLinea(models.TransientModel):
    _name = 'pv.sap.aviso.wizard.linea'
    _description = 'Aviso de SAP encontrado'
    _order = 'fecha desc, aviso desc'

    wizard_id = fields.Many2one('pv.sap.aviso.wizard', required=True, ondelete='cascade')
    aviso = fields.Char(string='Aviso', readonly=True)
    orden = fields.Char(string='Orden', readonly=True)
    pedido = fields.Char(string='Pedido', readonly=True)
    material = fields.Char(string='Material', readonly=True)
    numero_serie = fields.Char(string='Nro. de serie', readonly=True)
    fecha = fields.Date(string='Creado el', readonly=True)

    def action_usar(self):
        """Copia al ticket el aviso, la orden y el pedido de esta línea."""
        self.ensure_one()
        ticket = self.wizard_id.ticket_id
        ticket._check_staff()
        if ticket.estado not in ESTADOS_CARGA_SAP:
            raise UserError(_('Los datos de SAP se cargan con el ticket EN PROCESO o ACEPTADO.'))
        ticket.write({
            'sap_numero_aviso': self.aviso,
            'sap_numero_orden': self.orden or False,
            'sap_numero_pedido': self.pedido or False,
        })
        return {'type': 'ir.actions.act_window_close'}
