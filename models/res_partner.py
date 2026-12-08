# Part of Crucianelli Posventa Module
"""El concesionario en posventa: la empresa (`res.partner`) marcada como tal por el módulo `concesionarios`.

Posventa no tiene un modelo propio de concesionario. Acá va lo que posventa le agrega a esa empresa: sus
máquinas, reclamos y claves de API, el resumen del portal y los botones de la ficha.

La pertenencia es la del módulo base (res.users._concesionarios()) y las ir.rule (security/pv_security.xml)
la repiten como dominio. Donde posventa necesita **un** concesionario (portal, API, cargar algo en su nombre)
se usa _pv_concesionario_del_usuario().
"""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

## Campos del contacto de los que sale la empresa (commercial_partner_id) que usan las ir.rule.
CAMPOS_EMPRESA = ('parent_id', 'is_company')


class ResPartner(models.Model):
    """Empresa concesionaria vista desde posventa."""
    _inherit = 'res.partner'

    pv_maquina_ids = fields.One2many('pv.maquina', 'concesionario_id', string='Máquinas',
                                     groups='posventa.group_pv_staff')
    pv_maquina_count = fields.Integer(string='Cant. Máquinas', compute='_compute_pv_counts',
                                      groups='posventa.group_pv_staff')
    pv_ticket_count = fields.Integer(string='Cant. Tickets', compute='_compute_pv_counts',
                                     groups='posventa.group_pv_staff')
    pv_api_clave_ids = fields.One2many('pv.api.clave', 'concesionario_id', string='Claves de API',
                                       groups='posventa.group_pv_admin')

    @api.model
    def _pv_concesionario_del_usuario(self, usuario=None):
        """Concesionario con el que opera un usuario en posventa (portal, API, cargas en su nombre).

        Es la empresa de su contacto si es un concesionario; si no, el primero de los concesionarios de sus
        equipos de ventas. Un usuario de dos concesionarios ve los dos (ir.rule) pero opera con este.

        @param usuario res.users; por defecto, el usuario actual.
        @return res.partner (uno o vacío), con el entorno de quien llama.
        """
        usuario = usuario or self.env.user
        concesionarios = usuario._concesionarios()
        empresa = usuario.sudo().partner_id.commercial_partner_id
        return (empresa if empresa in concesionarios else concesionarios[:1]).with_env(self.env)

    def _pv_opera(self, usuario=None):
        """True si el usuario (o el actual) opera en posventa con este concesionario."""
        self.ensure_one()
        return self._pv_concesionario_del_usuario(usuario) == self

    @api.depends('pv_maquina_ids')
    @api.depends_context('uid')
    def _compute_pv_counts(self):
        """Cantidad de máquinas y de reclamos de cada concesionario que ve el usuario (el Staff no ve borradores)."""
        maquinas = dict(self.env['pv.maquina']._read_group(
            [('concesionario_id', 'in', self.ids)], ['concesionario_id'], ['__count']))
        tickets = dict(self.env['pv.ticket']._read_group(
            [('concesionario_id', 'in', self.ids)], ['concesionario_id'], ['__count']))
        for rec in self:
            rec.pv_maquina_count = maquinas.get(rec, 0)
            rec.pv_ticket_count = tickets.get(rec, 0)

    def write(self, vals):
        """Escribe; si cambia la empresa de un contacto, las ir.rule se vuelven a calcular.

        Las reglas de posventa comparan con la empresa del contacto del usuario, y Odoo guarda en caché el
        dominio ya evaluado de cada regla: sin esto, un contacto que pasa de un concesionario a otro seguiría
        viendo lo del anterior hasta que se vacíe la caché.

        @param vals Valores a escribir.
        @return True.
        """
        res = super().write(vals)
        if any(campo in vals for campo in CAMPOS_EMPRESA):
            self.env.registry.clear_cache()
        return res

    def _get_portal_resumen(self):
        """Contadores y tiempos promedio del concesionario para la portada del portal."""
        self.ensure_one()
        Ticket = self.env['pv.ticket']
        counts = dict(Ticket._read_group([('concesionario_id', '=', self.id)], ['estado'], ['__count']))
        Maquina = self.env['pv.maquina']
        return {
            'maquina_count': Maquina.search_count([('concesionario_id', '=', self.id)]),
            'certificado_count': self.env['pv.certificado'].search_count([('active', '=', True)]),
            'transferencias_pendientes': Maquina.search_count([
                ('concesionario_destino_id', '=', self.id), ('estado', '=', 'pendiente')]),
            'counts': counts,
            'kpis': Ticket._get_kpis_promedio([('concesionario_id', '=', self.id)]),
        }

    def action_pv_gestionar_acceso_portal(self):
        """Asistente estándar de acceso al portal para los contactos de la empresa."""
        self.ensure_one()
        wizard = self.env['portal.wizard'].with_context(active_ids=self.ids).create({})
        return wizard._action_open_modal()

    def action_pv_sumar_usuario_interno(self):
        """Asistente para sumar al concesionario a alguien que ya tiene un usuario interno."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sumar Usuario Interno'),
            'res_model': 'pv.concesionario.usuario.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_concesionario_id': self.id},
        }

    def _pv_agregar_usuario_interno(self, usuario):
        """Suma un usuario interno al concesionario: su contacto pasa a depender de la empresa y recibe el rol.

        Es el equivalente, para un usuario interno que ya existe, de *Gestionar acceso al portal*. La pertenencia
        sigue saliendo del módulo base (res.users._concesionarios()): acá solo se cargan los datos que la definen.
        A quien ya pertenece (por ejemplo, por el equipo de ventas) solo se le da el rol.

        @param usuario res.users interno que no es Staff de Posventa.
        @return True.
        @throws AccessError Si no lo hace el Administrador de Posventa.
        @throws UserError Si el usuario es portal o Staff, o ya es de otro concesionario u otra empresa.
        """
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group('posventa.group_pv_admin')):
            raise AccessError(_('Únicamente el Administrador de Posventa suma usuarios a un concesionario.'))
        if not self.es_concesionario:
            raise UserError(_('%s no es un concesionario.', self.name))
        if usuario.share:
            raise UserError(_('%s no es un usuario interno: su acceso se da con "Gestionar Acceso al Portal".', usuario.name))
        if usuario.has_group('posventa.group_pv_staff'):
            raise UserError(_('%s es Staff de Posventa: no puede ser además usuario de un concesionario.', usuario.name))
        contacto = usuario.partner_id
        if self not in usuario._concesionarios():
            actual = self._pv_concesionario_del_usuario(usuario)
            if actual:
                raise UserError(_('%(usuario)s ya pertenece al concesionario %(concesionario)s.',
                                  usuario=usuario.name, concesionario=actual.sudo().name))
            if contacto.parent_id:
                raise UserError(_(
                    'El contacto de %(usuario)s depende de otra empresa (%(empresa)s). Si corresponde, corrija la '
                    'empresa en el contacto y vuelva a intentar.', usuario=usuario.name, empresa=contacto.parent_id.name))
            # Con sudo: Odoo solo deja cambiar el contacto de un usuario interno a quien administra usuarios
            contacto.sudo().write({'parent_id': self.id})
        usuario.sudo().write({'group_ids': [(4, self.env.ref('posventa.group_pv_concesionario').id)]})
        self._message_log(body=_('%(admin)s sumó al usuario interno %(usuario)s.',
                                 admin=self.env.user.name, usuario=usuario.name))
        return True

    def action_pv_generar_clave_api(self):
        """Asistente para generar una clave de la API de posventa para un usuario del concesionario."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generar Clave de API'),
            'res_model': 'pv.api.clave.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_concesionario_id': self.id},
        }

    def action_pv_view_maquinas(self):
        """Máquinas del concesionario."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Máquinas de %s', self.name),
            'res_model': 'pv.maquina',
            'view_mode': 'list,form',
            'domain': [('concesionario_id', '=', self.id)],
            'context': {'default_concesionario_id': self.id},
        }

    def action_pv_view_tickets(self):
        """Reclamos del concesionario."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Tickets de %s', self.name),
            'res_model': 'pv.ticket',
            'view_mode': 'list,form',
            'domain': [('concesionario_id', '=', self.id)],
        }
