# Part of Crucianelli Posventa Module
"""Claves de la API de posventa (/posventa/api/v1) y su autenticación.

Cada clave es una clave de API de Odoo (`res.users.apikeys`) con el ámbito `posventa.api`, de un usuario
que pertenece al concesionario. Con ese ámbito la clave no sirve en la API genérica de Odoo (`/json/2`)
ni en XML-RPC, que exigen una clave sin ámbito.

`pv.api.clave` es el registro que ve el Administrador de Posventa: de qué concesionario y usuario es cada
clave y cuándo vence. La clave en sí no se guarda (Odoo guarda solo su hash): se muestra una vez al generarla.
"""
import re
from datetime import timedelta

from werkzeug.exceptions import Forbidden, Unauthorized

from odoo import api, fields, models, _
from odoo.addons.base.models.res_users import INDEX_SIZE
from odoo.exceptions import AccessError, UserError
from odoo.http import request

AMBITO_API = 'posventa.api'

# Vencimiento máximo de una clave, en días
DIAS_MAXIMOS = 365


def error_api(status, codigo, mensaje):
    """Respuesta de error de la API: siempre el mismo formato, sin detalles internos."""
    return request.make_json_response({'error': {'codigo': codigo, 'mensaje': mensaje}}, status=status)


class PvApiClave(models.Model):
    _name = 'pv.api.clave'
    _description = 'Clave de API de un Concesionario'
    _order = 'create_date desc, id desc'

    name = fields.Char(string='Descripción', required=True, readonly=True)
    concesionario_id = fields.Many2one('res.partner', string='Concesionario', required=True, readonly=True,
                                       ondelete='cascade', index=True, domain=[('es_concesionario', '=', True)])
    usuario_id = fields.Many2one('res.users', string='Usuario', required=True, readonly=True, ondelete='cascade',
                                 help='Las llamadas hechas con la clave corren con los permisos de este usuario.')
    indice = fields.Char(string='Comienzo de la Clave', required=True, readonly=True, index=True,
                         help='Primeros caracteres de la clave, para reconocerla. La clave completa no se guarda.')
    vencimiento = fields.Datetime(string='Vence', required=True, readonly=True)
    vencida = fields.Boolean(string='Vencida', compute='_compute_vencida')

    @api.depends('vencimiento')
    def _compute_vencida(self):
        ahora = fields.Datetime.now()
        for rec in self:
            rec.vencida = bool(rec.vencimiento) and rec.vencimiento < ahora

    def _check_pv_admin(self):
        if not (self.env.su or self.env.user.has_group('posventa.group_pv_admin')):
            raise AccessError(_('Únicamente el Administrador de Posventa administra las claves de la API.'))

    @api.model
    def _generar(self, concesionario, usuario, descripcion, dias):
        """Genera una clave para un usuario del concesionario y devuelve su texto, que no se vuelve a mostrar."""
        self._check_pv_admin()
        descripcion = (descripcion or '').strip()
        if not descripcion:
            raise UserError(_('Indique una descripción para reconocer la clave (por ejemplo, el sistema que la usa).'))
        if not 1 <= dias <= DIAS_MAXIMOS:
            raise UserError(_('La clave debe vencer en un plazo de entre 1 y %s días.', DIAS_MAXIMOS))
        if not usuario.active or not concesionario._pv_opera(usuario):
            raise UserError(_('El usuario debe estar activo y pertenecer al concesionario %s.', concesionario.name))
        if not usuario.has_group('posventa.group_pv_concesionario'):
            raise UserError(_('El usuario %s no tiene el rol Concesionario de Posventa: sin ese rol la clave no '
                              'puede leer ni cargar nada.', usuario.name))
        vencimiento = fields.Datetime.now() + timedelta(days=dias)
        clave = self.env['res.users.apikeys'].with_user(usuario).sudo()._generate(AMBITO_API, descripcion, vencimiento)
        self.sudo().create({
            'name': descripcion,
            'concesionario_id': concesionario.id,
            'usuario_id': usuario.id,
            'indice': clave[:INDEX_SIZE],
            'vencimiento': vencimiento,
        })
        return clave

    def action_revocar(self):
        self.unlink()
        return True

    def unlink(self):
        """Revocar: borra también la clave de Odoo, que deja de funcionar en el momento."""
        self._check_pv_admin()
        for rec in self:
            self.env.cr.execute(
                'SELECT id FROM res_users_apikeys WHERE index = %s AND user_id = %s AND scope = %s',
                [rec.indice, rec.usuario_id.id, AMBITO_API])
            self.env['res.users.apikeys'].sudo().browse([fila[0] for fila in self.env.cr.fetchall()])._remove()
        return super().unlink()

    @api.model
    def _autenticar(self, encabezado):
        """Clave registrada y vigente del encabezado `Authorization: Bearer <clave>`, o vacío."""
        coincide = re.match(r'^bearer\s+(\S+)$', (encabezado or '').strip(), re.IGNORECASE)
        if not coincide:
            return self.browse()
        clave = coincide.group(1)
        uid = self.env['res.users.apikeys']._check_credentials(scope=AMBITO_API, key=clave)
        if not uid:
            return self.browse()
        # Solo las claves generadas desde Posventa: una clave sin ámbito de Odoo no entra por acá
        return self.sudo().search([('indice', '=', clave[:INDEX_SIZE]), ('usuario_id', '=', uid)], limit=1)


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _auth_method_posventa_api(cls):
        """Autenticación de las rutas `auth='posventa_api'`: solo por clave, nunca por la sesión del navegador.

        La petición corre como el usuario de la clave (sin sudo), así que aplican sus permisos y reglas de registro.
        """
        clave = request.env['pv.api.clave']._autenticar(request.httprequest.headers.get('Authorization'))
        if not clave:
            raise Unauthorized(response=error_api(
                401, 'no_autenticado', 'Clave de API inválida, vencida o revocada. Se envía en el encabezado '
                                       '"Authorization: Bearer <clave>".'))
        request.update_env(user=clave.usuario_id.id)
        request.session.can_save = False  # sin estado: no se crea sesión
        concesionario = request.env['res.partner']._pv_concesionario_del_usuario()
        if not concesionario or concesionario != clave.concesionario_id:
            raise Forbidden(response=error_api(
                403, 'sin_concesionario', 'El usuario de la clave ya no pertenece al concesionario para el que se generó.'))
        request.pv_api_clave_id = clave.id
