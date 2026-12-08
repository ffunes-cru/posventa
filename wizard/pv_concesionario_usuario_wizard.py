# Part of Crucianelli Posventa Module
from odoo import fields, models


class PvConcesionarioUsuarioWizard(models.TransientModel):
    _name = 'pv.concesionario.usuario.wizard'
    _description = 'Asistente para Sumar un Usuario Interno a un Concesionario'

    concesionario_id = fields.Many2one('res.partner', string='Concesionario', required=True, readonly=True,
                                       domain=[('es_concesionario', '=', True)])
    usuario_id = fields.Many2one(
        'res.users', string='Usuario', required=True, domain=[('share', '=', False)],
        help='Usuario interno que ya existe (por ejemplo, el que el concesionario usa para cotizar).')

    def action_agregar(self):
        self.ensure_one()
        self.concesionario_id._pv_agregar_usuario_interno(self.usuario_id)
        return {'type': 'ir.actions.act_window_close'}
