# Part of Crucianelli Posventa Module
from odoo import fields, models, _


class PvApiClaveWizard(models.TransientModel):
    _name = 'pv.api.clave.wizard'
    _description = 'Asistente para Generar una Clave de API'

    concesionario_id = fields.Many2one('res.partner', string='Concesionario', required=True, readonly=True,
                                       domain=[('es_concesionario', '=', True)])
    usuario_id = fields.Many2one(
        'res.users', string='Usuario', required=True,
        domain="['|', ('partner_id.commercial_partner_id', '=', concesionario_id),"
               "('crm_team_ids.concesionario_id', '=', concesionario_id)]",
        help='Usuario del concesionario con el que corren las llamadas. Conviene uno propio del sistema que se '
             'integra, no el de una persona.')
    name = fields.Char(string='Descripción', required=True)
    dias = fields.Integer(string='Vence en (días)', required=True, default=90)

    def action_generar(self):
        """Genera la clave y la muestra una única vez (pantalla estándar de Odoo para las claves de API)."""
        self.ensure_one()
        clave = self.env['pv.api.clave']._generar(self.concesionario_id, self.usuario_id, self.name, self.dias)
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.users.apikeys.show',
            'name': _('Clave de API generada'),
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_key': clave},
        }
