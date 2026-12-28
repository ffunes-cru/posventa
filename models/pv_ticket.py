# Part of Crucianelli Posventa Module
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .pv_maquina import ESTADO_MAQUINA, ESTADOS_MAQUINA_SIN_TICKETS
from .pv_ticket_multimedia import MAX_ADJUNTO_MB


ESTADO_TICKET = [
    ('borrador', 'BORRADOR'),
    ('abierto', 'ABIERTO'),
    ('en_proceso', 'EN PROCESO'),
    ('aceptado', 'ACEPTADO'),
    ('rechazado', 'RECHAZADO'),
    ('cerrado', 'CERRADO'),
]

# Reclamos enviados que todavía no terminaron
ESTADOS_EN_CURSO = ('abierto', 'en_proceso', 'aceptado')

# Estados en los que el Staff carga los números de SAP
ESTADOS_CARGA_SAP = ('en_proceso', 'aceptado')

TIPO_TICKET = [
    ('pre_pm', 'Pre Puesta en Marcha'),
    ('post_pm', 'Post Puesta en Marcha'),
]

PRIORIDAD = [
    ('baja', 'Baja'),
    ('media', 'Media'),
    ('alta', 'Alta'),
    ('critica', 'Crítica'),
]

# Certificado que respalda el reclamo según el tipo de ticket, en orden de preferencia
TIPOS_CERTIFICADO_POR_TICKET = {'post_pm': ['cpm'], 'pre_pm': ['feu', 'fru']}

# Datos que carga el concesionario: no se modifican una vez enviado el ticket (salvo admin)
CAMPOS_CARGA_CONCESIONARIO = {
    'maquina_id', 'certificado_id', 'operador_id', 'desvio_tipo_id',
    'sistema_id', 'subsistema_id', 'problema_id', 'problema_no_listado', 'campo_extra_ids',
    'descripcion', 'acciones_realizadas', 'ubicacion_actual', 'hectareas', 'api_idempotencia',
}

# Lo único que el concesionario puede modificar una vez enviado: adjuntos y chatter
CAMPOS_POST_ENVIO_CONCESIONARIO = {
    'message_main_attachment_id', 'activity_ids', 'message_ids', 'message_follower_ids',
    'multimedia_ids', 'multimedia_url', 'drive_folder_url',
}

# Lo único que escribe un concesionario en un ticket (en Borrador, lo que carga; después, adjuntos y chatter). Los
# campos calculados (concesionario, OF, cliente, tipo, garantía vigente) salen de la máquina: escribirlos por RPC
# movía el ticket a otro concesionario o lo marcaba en garantía.
CAMPOS_CONCESIONARIO = CAMPOS_CARGA_CONCESIONARIO | CAMPOS_POST_ENVIO_CONCESIONARIO | {'color'}

# Datos que solo carga el Staff (resolución, garantía, SAP, KPIs)
CAMPOS_SOLO_STAFF = {
    'responsable_id', 'rechazo_tag_ids', 'tipo_garantia', 'prioridad',
    'garantia_aceptada', 'garantia_rechazo_tag_ids', 'garantia_observaciones',
    'garantia_adjunto', 'garantia_adjunto_name', 'solucion_aplicada',
    'sap_numero_aviso', 'sap_numero_orden', 'sap_numero_pedido', 'sap_centro', 'sap_material', 'sap_notas',
    'fecha_creacion', 'fecha_primera_atencion', 'fecha_solucion', 'fecha_cierre', 'cerrado_por_liberacion',
}


def _campos_cargados(vals, campos):
    """Campos de `campos` presentes en vals con un valor no vacío (ignora False, '' y comandos x2many vacíos)."""
    def cargado(value):
        if isinstance(value, (list, tuple)):
            return any(
                not (isinstance(cmd, (list, tuple)) and cmd and (cmd[0] == 5 or (cmd[0] == 6 and not cmd[2])))
                for cmd in value
            )
        return bool(value)
    return {k for k in campos.intersection(vals) if cargado(vals[k])}


def _horas_entre(desde, hasta):
    return round((hasta - desde).total_seconds() / 3600, 2) if desde and hasta else 0


class PvTicket(models.Model):
    _name = 'pv.ticket'
    _description = 'Ticket de Reclamo Posventa'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    # --- Identificación ---
    name = fields.Char(string='Número', readonly=True, default=lambda self: _('Nuevo'), copy=False, tracking=True)
    tipo_ticket = fields.Selection(TIPO_TICKET, string='Tipo de Ticket', compute='_compute_tipo_ticket',
                                   store=True, tracking=True)
    desvio_tipo_id = fields.Many2one('pv.tipo.desvio', string='Tipo de Desvío', tracking=True)
    color = fields.Integer(string='Color')
    api_idempotencia = fields.Char(
        string='Clave de Idempotencia (API)', readonly=True, copy=False, index='btree_not_null',
        help='La manda el sistema del concesionario al crear el reclamo por la API: si reintenta el mismo pedido, '
             'recibe este reclamo en lugar de crear otro. Lleva adelante el id del concesionario.')

    _api_idempotencia_unique = models.Constraint(
        'UNIQUE(api_idempotencia)', 'Ya existe un reclamo creado con esa clave de idempotencia.')

    # --- Máquina y certificado ---
    maquina_id = fields.Many2one('pv.maquina', string='Máquina', required=True, tracking=True,
                                 domain="[('estado', 'not in', ('liberada', 'pendiente'))]")
    of = fields.Char(string='Orden de Fabricación', related='maquina_id.of', store=True)
    tipo_maquina = fields.Selection(related='maquina_id.tipo', store=True, string='Tipo de Máquina')
    cliente_id = fields.Many2one(related='maquina_id.cliente_id', store=True, string='Cliente')
    concesionario_id = fields.Many2one(related='maquina_id.concesionario_id', store=True, string='Concesionario')
    garantia_vigente = fields.Boolean(
        string='En garantía al reclamar', compute='_compute_garantia_vigente', store=True,
        help='La máquina estaba dentro del año de garantía cuando se creó el reclamo. Es informativo: no bloquea.')
    cargado_con_plazo_vencido = fields.Boolean(
        string='Cargado con plazo vencido', readonly=True, copy=False,
        help='El reclamo se envió cuando la vigencia del certificado para reclamos ya había vencido.')
    dias_atraso_carga = fields.Integer(
        string='Días de atraso', readonly=True, copy=False,
        help='Días entre el vencimiento del certificado y el envío del reclamo.')
    certificado_id = fields.Many2one(
        'pv.certificado',
        string='Certificado Asociado',
        compute='_compute_certificado_id',
        store=True,
        readonly=False,
        tracking=True,
        ondelete='restrict',
        help='Certificado vigente asociado al momento de la creación del ticket.'
    )

    # --- Operador (contacto del concesionario) ---
    operador_id = fields.Many2one('res.partner', string='Cargado por', tracking=True,
                                  default=lambda self: self.env.user.partner_id)
    # Los related se leen como superusuario: el portal muestra el nombre sin dar acceso al contacto
    operador_nombre = fields.Char(related='operador_id.name', string='Nombre del Operador')

    # --- Clasificación del desvío ---
    sistema_id = fields.Many2one('pv.sistema', string='Sistema involucrado', tracking=True)
    subsistema_id = fields.Many2one('pv.subsistema', string='Subsistema', tracking=True,
                                    domain="[('sistema_id', '=', sistema_id)]")
    problema_id = fields.Many2one('pv.problema', string='Problema', tracking=True,
                                  domain="[('subsistema_id', '=', subsistema_id)]")
    problema_no_listado = fields.Boolean(
        string='Problema no listado',
        tracking=True,
        help='El problema no figura en el catálogo del subsistema; se detalla en la descripción.',
    )
    campo_extra_ids = fields.One2many('pv.ticket.campo.valor', 'ticket_id', string='Información adicional')
    placeholder_descripcion = fields.Text(related='subsistema_id.placeholder_descripcion',
                                          string='Guía para descripción')

    # --- Descripción del reclamo y multimedia ---
    descripcion = fields.Text(string='Descripción del reclamo', tracking=True)
    acciones_realizadas = fields.Text(string='Acciones realizadas', tracking=True)
    ubicacion_actual = fields.Char(string='Ubicación actual')
    hectareas = fields.Float(
        string='Hectáreas',
        help='Hectáreas trabajadas por la máquina al momento de la falla (obligatorio en reclamos Post-PM).',
    )
    multimedia_url = fields.Char(string='Multimedia (link Google Drive)')
    drive_folder_url = fields.Char(string='Carpeta en Google Drive')
    multimedia_ids = fields.One2many('pv.ticket.multimedia', 'ticket_id', string='Archivos Multimedia Pesados')
    multimedia_count = fields.Integer(string='Cantidad de Archivos Multimedia', compute='_compute_multimedia_count')
    storage_mode = fields.Selection([('drive', 'Google Drive'), ('odoo', 'Odoo')], string='Modo de Almacenamiento',
                                    compute='_compute_storage_mode')

    # --- Estado y asignación ---
    estado = fields.Selection(ESTADO_TICKET, string='Estado', default='borrador', required=True, tracking=True,
                              group_expand='_group_expand_estados')
    responsable_id = fields.Many2one('res.users', string='Responsable', tracking=True)
    responsable_nombre = fields.Char(related='responsable_id.name', string='Nombre del Responsable')
    rechazo_tag_ids = fields.Many2many(
        'pv.tipo.rechazo',
        string='Motivos de Rechazo del Reclamo',
        domain=[('aplica_a', '=', 'reclamo')],
        tracking=True,
        help='Errores de carga por los que se rechaza el reclamo. El concesionario debe crear un ticket nuevo.',
    )
    tipo_garantia = fields.Selection([('tecnica', 'Técnica'), ('comercial', 'Comercial')],
                                     string='Tipo de Garantía', tracking=True)
    prioridad = fields.Selection(PRIORIDAD, groups='posventa.group_pv_staff', string='Prioridad', default='alta', tracking=True)

    # --- SAP (se carga una vez aceptado) ---
    sap_numero_aviso = fields.Char(string='Nro. Aviso SAP', tracking=True)
    sap_numero_orden = fields.Char(string='Nro. Orden SAP', tracking=True)
    sap_numero_pedido = fields.Char(string='Nro. Pedido SAP', tracking=True,
                                    help='Número de pedido registrado en SAP para repuestos o insumos.')
    sap_centro = fields.Char(string='Centro SAP')
    sap_material = fields.Char(string='Material SAP')
    sap_notas = fields.Text(groups='posventa.group_pv_staff', string='Notas SAP')

    # --- Garantía (se carga al cerrar) ---
    garantia_aceptada = fields.Boolean(string='Garantía Aceptada', tracking=True)
    garantia_rechazo_tag_ids = fields.Many2many(
        'pv.tipo.rechazo',
        'pv_ticket_garantia_rechazo_rel',
        'ticket_id',
        'tipo_rechazo_id',
        string='Motivos sin Cobertura',
        domain=[('aplica_a', '=', 'garantia')],
        tracking=True,
        help='Motivos por los que la garantía no cubre la pieza (la abona el concesionario/cliente).',
    )
    garantia_observaciones = fields.Text(groups='posventa.group_pv_staff', string='Observaciones de Garantía', tracking=True)
    solucion_aplicada = fields.Text(
        string='Solución Aplicada',
        tracking=True,
        help='Qué se hizo para resolver la falla. Se carga al cerrar y alimenta el historial de casos similares.',
    )
    garantia_adjunto = fields.Binary(string='Adjunto de Garantía')
    garantia_adjunto_name = fields.Char(string='Nombre del adjunto de garantía')

    # --- Medidas y seguimiento ---
    medida_ids = fields.One2many('pv.ticket.medida', 'ticket_id', string='Medidas / Seguimiento')
    medida_count = fields.Integer(compute='_compute_medida_count', store=True)
    medidas_vencidas_count = fields.Integer(compute='_compute_medida_count', store=True)

    # --- KPIs: horas desde la creación hasta cada etapa ---
    fecha_creacion = fields.Datetime(string='Fecha de creación', default=fields.Datetime.now, readonly=True)
    fecha_primera_atencion = fields.Datetime(string='Primera atención', readonly=True)
    fecha_solucion = fields.Datetime(string='Fecha de solución', readonly=True)
    fecha_cierre = fields.Datetime(string='Fecha de cierre', readonly=True)
    cerrado_por_liberacion = fields.Boolean(
        string='Cerrado por Liberación', readonly=True, copy=False, tracking=True,
        help='El reclamo estaba en curso cuando se liberó la máquina y se cerró solo, sin resolución del Staff. '
             'No cuenta para el T3 promedio y no se puede reabrir.')
    t1_horas = fields.Float(string='T1 (horas)', compute='_compute_kpis', store=True,
                            help='Tiempo de primera atención: desde creación hasta primera asignación')
    t2_horas = fields.Float(string='T2 (horas)', compute='_compute_kpis', store=True,
                            help='Tiempo de solución: desde creación hasta contención/solución')
    t3_horas = fields.Float(string='T3 (horas)', compute='_compute_kpis', store=True,
                            help='Tiempo de cierre definitivo: desde creación hasta cierre (interno)')

    # --- Computes ---
    def _compute_access_url(self):
        super()._compute_access_url()
        for rec in self:
            rec.access_url = f'/my/posventa/ticket/{rec.id}'

    def _compute_storage_mode(self):
        self.storage_mode = self.env['pv.ticket.multimedia']._get_storage_mode()

    @api.model
    def _group_expand_estados(self, states, domain):
        """Muestra todas las columnas del kanban aunque estén vacías."""
        return [key for key, _label in ESTADO_TICKET]

    @api.depends('multimedia_ids')
    def _compute_multimedia_count(self):
        for rec in self:
            rec.multimedia_count = len(rec.multimedia_ids)

    @api.depends('medida_ids', 'medida_ids.estado')
    def _compute_medida_count(self):
        for rec in self:
            rec.medida_count = len(rec.medida_ids)
            rec.medidas_vencidas_count = len(rec.medida_ids.filtered(lambda m: m.estado == 'vencida'))

    @api.depends('fecha_creacion', 'fecha_primera_atencion', 'fecha_solucion', 'fecha_cierre')
    def _compute_kpis(self):
        for rec in self:
            rec.t1_horas = _horas_entre(rec.fecha_creacion, rec.fecha_primera_atencion)
            rec.t2_horas = _horas_entre(rec.fecha_creacion, rec.fecha_solucion)
            rec.t3_horas = _horas_entre(rec.fecha_creacion, rec.fecha_cierre)

    @api.model
    def _get_kpis_promedio(self, domain=()):
        """T1/T2/T3 promedio (horas) de los tickets que alcanzaron cada etapa (los pendientes tienen 0)."""
        def promedio(campo_horas, campo_fecha, extra=()):
            [(valor,)] = self._read_group(
                list(domain) + [(campo_fecha, '!=', False), *extra], [], [f'{campo_horas}:avg'])
            return round(valor or 0.0, 1)
        return {
            'avg_t1': promedio('t1_horas', 'fecha_primera_atencion'),
            'avg_t2': promedio('t2_horas', 'fecha_solucion'),
            # Un cierre por liberación de la máquina no es una resolución: no cuenta
            'avg_t3': promedio('t3_horas', 'fecha_cierre', [('cerrado_por_liberacion', '=', False)]),
        }

    @api.depends('maquina_id.garantia_vence')
    def _compute_garantia_vigente(self):
        for rec in self:
            fecha = fields.Date.to_date(rec.create_date) or fields.Date.today()
            vence = rec.maquina_id.garantia_vence
            rec.garantia_vigente = bool(vence) and fecha <= vence

    @api.depends('maquina_id')
    def _compute_tipo_ticket(self):
        for rec in self:
            rec.tipo_ticket = 'post_pm' if rec.maquina_id.tiene_cpm else 'pre_pm'

    @api.depends('maquina_id', 'maquina_id.certificado_ids', 'maquina_id.certificado_ids.estado_certificado',
                 'maquina_id.certificado_ids.active', 'tipo_ticket')
    def _compute_certificado_id(self):
        """Certificado vigente que respalda el reclamo: CPM en Post-PM; FEU (o, si no hay, FRU) en Pre-PM."""
        for rec in self:
            if rec.certificado_id:
                continue
            respaldan = rec.maquina_id._get_certificados_para_reclamo()
            candidatos = [c for tipo in TIPOS_CERTIFICADO_POR_TICKET[rec.tipo_ticket] for c in respaldan if c.tipo == tipo]
            rec.certificado_id = candidatos[0] if candidatos else False

    # --- Restricciones ---
    @api.constrains('certificado_id', 'maquina_id')
    def _check_certificado_de_la_maquina(self):
        for rec in self:
            if not rec.certificado_id:
                raise ValidationError(_('Todo ticket de reclamo debe estar asociado a un certificado vigente de la máquina.'))
            if rec.certificado_id.maquina_id != rec.maquina_id:
                raise ValidationError(_('El certificado seleccionado (%s) no pertenece a la máquina %s.',
                                        rec.certificado_id.name, rec.maquina_id.name))

    @api.constrains('rechazo_tag_ids', 'garantia_rechazo_tag_ids')
    def _check_rechazo_tags_aplica_a(self):
        for rec in self:
            if any(t.aplica_a != 'reclamo' for t in rec.rechazo_tag_ids):
                raise ValidationError(_('Los motivos de rechazo del reclamo solo pueden ser de tipo "Rechazo de Reclamo".'))
            if any(t.aplica_a != 'garantia' for t in rec.garantia_rechazo_tag_ids):
                raise ValidationError(_('Los motivos sin cobertura solo pueden ser de tipo "Sin Cobertura de Garantía".'))

    @api.constrains('tipo_ticket', 'sistema_id', 'subsistema_id', 'problema_id', 'problema_no_listado', 'hectareas')
    def _check_clasificacion(self):
        for rec in self:
            if rec.hectareas < 0:
                raise ValidationError(_('Las hectáreas no pueden ser negativas.'))
            if rec.subsistema_id and rec.subsistema_id.sistema_id != rec.sistema_id:
                raise ValidationError(_('El subsistema %s no pertenece al sistema seleccionado.', rec.subsistema_id.name))
            if rec.problema_id and rec.problema_id.subsistema_id != rec.subsistema_id:
                raise ValidationError(_('El problema %s no pertenece al subsistema seleccionado.', rec.problema_id.name))
            if rec.problema_id and rec.problema_no_listado:
                raise ValidationError(_('Seleccione un problema del catálogo o márquelo como no listado, no ambos.'))
            if rec.tipo_ticket != 'post_pm':
                continue
            if not rec.sistema_id or not rec.subsistema_id:
                raise ValidationError(_('En reclamos Post-PM debe indicar el sistema y subsistema involucrado.'))
            if not rec.problema_id and not rec.problema_no_listado:
                raise ValidationError(_('Seleccione el problema catalogado o indique que no está en la lista.'))
            if rec.hectareas <= 0:
                raise ValidationError(_('En reclamos Post-PM debe indicar las hectáreas trabajadas.'))

    @api.constrains('multimedia_url')
    def _check_multimedia_url(self):
        """El enlace se muestra como un link al Staff y al concesionario: solo direcciones web."""
        for rec in self:
            if rec.multimedia_url and not rec.multimedia_url.strip().lower().startswith(('https://', 'http://')):
                raise ValidationError(_('El enlace de multimedia debe ser una dirección web (https://...).'))

    @api.constrains('campo_extra_ids')
    def _check_campos_extra_obligatorios(self):
        for campo in self.campo_extra_ids:
            if campo.campo_obligatorio and not campo.valor:
                raise ValidationError(_('El campo %s es obligatorio.', campo.campo_nombre))

    @api.constrains('maquina_id')
    def _check_maquina_admite_tickets(self):
        # Solo al asignar la máquina (y al enviar): un traslado o liberación posterior no traba tickets en curso
        for rec in self:
            if rec.maquina_id.estado in ESTADOS_MAQUINA_SIN_TICKETS:
                raise ValidationError(_('La máquina %(maquina)s está en estado "%(estado)s" y no admite reclamos.',
                                        maquina=rec.maquina_id.name or rec.maquina_id.of,
                                        estado=dict(ESTADO_MAQUINA)[rec.maquina_id.estado]))

    @api.constrains('responsable_id', 'estado')
    def _check_responsable_coherence(self):
        for rec in self:
            if rec.responsable_id and rec.estado in ('borrador', 'abierto'):
                raise ValidationError(_("Un ticket no puede tener un responsable asignado en estado Borrador o Abierto."))

    def _check_certificado_vigente(self):
        """Se exige al crear y al enviar, no como constraint: el certificado puede vencer durante el trámite.

        Un certificado vencido no bloquea: el reclamo se carga igual y queda marcado (ver `_atraso_de_carga`).
        Solo se rechaza el archivado (por liberación o traslado).
        """
        for rec in self:
            if not rec.certificado_id or not rec.certificado_id._respalda_reclamos():
                raise ValidationError(_('El certificado %s ya no respalda reclamos (está archivado).',
                                        rec.certificado_id.name or ''))

    def _atraso_de_carga(self):
        """Valores de trazabilidad al enviar: días pasados desde que venció la vigencia del certificado."""
        self.ensure_one()
        vencimiento = self.certificado_id.fecha_vencimiento
        dias = max((fields.Date.context_today(self) - vencimiento).days, 0) if vencimiento else 0
        return {'cargado_con_plazo_vencido': dias > 0, 'dias_atraso_carga': dias}

    # --- CRUD: permisos por grupo y estado ---
    @api.model_create_multi
    def create(self, vals_list):
        es_staff = self.env.su or self.env.user.has_group('posventa.group_pv_staff')
        for vals in vals_list:
            if not self.env.su and vals.get('estado', 'borrador') != 'borrador':
                raise UserError(_('Los tickets se crean en estado Borrador.'))
            if not es_staff and _campos_cargados(vals, CAMPOS_SOLO_STAFF):
                raise UserError(_('Acción denegada: hay datos del ticket que solo puede cargar el Staff de Posventa.'))
            vals.pop('tipo_ticket', None)  # siempre se deduce de la máquina
            if not es_staff:
                vals.pop('name', None)  # el número lo pone la secuencia: un concesionario no copia el de otro
                self._check_valores_concesionario(vals)
            if vals.get('name', _('Nuevo')) == _('Nuevo'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pv.ticket') or _('Nuevo')
        tickets = super().create(vals_list)
        tickets._check_certificado_vigente()
        return tickets

    def write(self, vals):
        if not self.env.su:
            self._check_write_permitido(vals)
        res = super().write(vals)
        if 'maquina_id' in vals and not self.env.su and not self.env.user.has_group('posventa.group_pv_staff'):
            # Odoo controla las reglas antes de escribir, no después: cambiarle la máquina por una que ve pero no es
            # suya (la de un traslado pendiente hacia él) dejaba el ticket en otro concesionario
            self.check_access('write')
        return res

    def _check_valores_concesionario(self, vals):
        """Lo que escribe un concesionario: solo sus campos, y contactos y máquinas que puede ver.

        @param vals Valores de create() o write().
        @throws UserError Si escribe un campo que no le corresponde.
        @throws AccessError Si pone un operador o una máquina que no puede leer (el nombre de un many2one se lee con
                sudo: sin esto leía el de cualquier contacto).
        """
        if ajenos := set(vals) - CAMPOS_CONCESIONARIO:
            raise UserError(_("Acción denegada: un concesionario no modifica %s del ticket.", ', '.join(sorted(ajenos))))
        if vals.get('operador_id'):
            self.env['res.partner'].browse(vals['operador_id']).check_access('read')
        if vals.get('maquina_id'):
            self.env['pv.maquina'].browse(vals['maquina_id']).check_access('read')

    def _check_write_permitido(self, vals):
        if 'estado' in vals and not self.env.context.get('pv_transicion_estado'):
            raise UserError(_("El estado del ticket solo puede cambiarse mediante los botones de acción."))
        user = self.env.user
        if user.has_group('posventa.group_pv_admin'):
            return
        es_staff = user.has_group('posventa.group_pv_staff')
        if not es_staff and _campos_cargados(vals, CAMPOS_SOLO_STAFF):
            raise UserError(_("Acción denegada: hay datos del ticket que solo puede cargar el Staff de Posventa."))
        if not es_staff and not self.env.context.get('pv_transicion_estado'):
            # Las transiciones (enviar, etc.) escriben el estado y sus datos con el usuario que las hace
            self._check_valores_concesionario(vals)
        if all(rec.estado == 'borrador' for rec in self):
            return
        if es_staff and CAMPOS_CARGA_CONCESIONARIO.intersection(vals):
            raise UserError(_("Los datos cargados por el concesionario no se pueden modificar una vez enviado el ticket."))
        if not es_staff and set(vals) - CAMPOS_POST_ENVIO_CONCESIONARIO:
            raise UserError(_("Acción denegada: No tienes permisos para modificar este documento una vez creado y enviado."))

    # --- Formulario del backend ---
    @api.onchange('sistema_id')
    def _onchange_sistema_id(self):
        self.subsistema_id = False
        self.problema_id = False

    @api.onchange('problema_id')
    def _onchange_problema_id(self):
        if self.problema_id:
            self.problema_no_listado = False

    @api.onchange('problema_no_listado')
    def _onchange_problema_no_listado(self):
        if self.problema_no_listado:
            self.problema_id = False

    @api.onchange('subsistema_id')
    def _onchange_subsistema_id(self):
        """Limpia el problema y regenera los campos adicionales del nuevo subsistema."""
        self.problema_id = False
        self.problema_no_listado = False
        self.campo_extra_ids = [(5, 0, 0)] + [(0, 0, {'campo_id': campo.id, 'valor': ''})
                                              for campo in self.subsistema_id.campo_extra_ids]

    # --- Permisos ---
    def _check_pv_group(self, group_xmlid, mensaje):
        if not self.env.su and not self.env.user.has_group(group_xmlid):
            raise AccessError(mensaje)

    def _check_staff(self):
        self._check_pv_group('posventa.group_pv_staff', _('Solo el Staff de Posventa puede realizar esta acción.'))

    def _check_admin(self):
        self._check_pv_group('posventa.group_pv_admin', _('Solo el Administrador de Posventa puede realizar esta acción.'))

    def _check_estado(self, estados, mensaje):
        if any(rec.estado not in estados for rec in self):
            raise UserError(mensaje)

    # --- Flujo: BORRADOR -> ABIERTO -> EN PROCESO -> ACEPTADO -> CERRADO (o RECHAZADO) ---
    def _write_estado(self, vals):
        """Único camino para cambiar el estado: write() rechaza 'estado' sin este contexto."""
        return self.with_context(pv_transicion_estado=True).write(vals)

    def _tiene_multimedia(self):
        self.ensure_one()
        return bool(self.multimedia_ids or self.multimedia_url or self.env['ir.attachment'].sudo().search_count(
            [('res_model', '=', self._name), ('res_id', '=', self.id)], limit=1))

    def action_enviar_ticket(self):
        """El concesionario envía el ticket al Staff (BORRADOR -> ABIERTO)."""
        es_admin = self.env.su or self.env.user.has_group('posventa.group_pv_admin')
        if not es_admin and not all(rec.concesionario_id._pv_opera() for rec in self):
            raise AccessError(_('Solo el concesionario dueño del ticket puede enviarlo.'))
        self._check_estado(('borrador',), _('Solo se pueden enviar tickets en estado Borrador.'))
        for rec in self:
            if not rec._tiene_multimedia():
                raise UserError(_('Es obligatorio adjuntar al menos una imagen o video donde se observe la problemática '
                                  'antes de enviar el ticket a revisión.'))
            rec._check_maquina_admite_tickets()
            rec._check_certificado_vigente()
            atraso = rec._atraso_de_carga()
            rec._write_estado({'estado': 'abierto', **atraso})
            rec._message_log(body=_('Ticket enviado a revisión técnica por el concesionario.'))
            if atraso['cargado_con_plazo_vencido']:
                rec._message_log(body=_(
                    'Reclamo cargado con la vigencia del certificado vencida: %s días de atraso.',
                    atraso['dias_atraso_carga']))
            rec._send_notification_to_staff()

    def action_tomar_ticket(self):
        """El Staff toma el ticket (ABIERTO -> EN PROCESO) y queda como responsable."""
        self._check_staff()
        self._check_estado(('abierto',), _('Solo se pueden tomar tickets en estado ABIERTO.'))
        for rec in self:
            rec._write_estado({
                'estado': 'en_proceso',
                'responsable_id': self.env.user.id,
                'fecha_primera_atencion': rec.fecha_primera_atencion or fields.Datetime.now(),
            })
            rec._message_log(body=_('Ticket tomado por %s', self.env.user.name))

    def action_aceptar_ticket(self):
        """Acepta el reclamo (EN PROCESO -> ACEPTADO): es válido y queda en evaluación de garantía."""
        self._check_staff()
        self._check_estado(('en_proceso',), _('Solo se pueden aceptar tickets EN PROCESO.'))
        template = self.env.ref('posventa.mail_template_ticket_aceptado', raise_if_not_found=False)
        for rec in self:
            rec._write_estado({'estado': 'aceptado', 'fecha_solucion': fields.Datetime.now()})
            rec._message_log(body=_('Reclamo aceptado y validado.'))
            if template:
                template.send_mail(rec.id, force_send=True)

    def action_buscar_aviso_sap(self):
        """Abre la búsqueda de avisos de SAP del concesionario para completar aviso, orden y pedido."""
        self.ensure_one()
        self._check_staff()
        self._check_estado(ESTADOS_CARGA_SAP, _('Los datos de SAP se cargan con el ticket EN PROCESO o ACEPTADO.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Buscar aviso en SAP'),
            'res_model': 'pv.sap.aviso.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_ticket_id': self.id},
        }

    def action_ver_pedido_sap(self):
        """Muestra el pedido del reclamo, con sus posiciones y remitos, leído de SAP en el momento."""
        self.ensure_one()
        self._check_staff()
        if not self.sap_numero_pedido:
            raise UserError(_('El ticket %s no tiene cargado el número de pedido.', self.name))
        return self.env['pv.sap.pedido.wizard']._abrir(self)

    def action_enviar_datos_sap(self):
        """Envía al concesionario el mail con los números de SAP del reclamo y las piezas a devolver de la orden."""
        self._check_staff()
        self._check_estado(('aceptado', 'cerrado'), _('Los datos de SAP se envían con el reclamo ya aceptado.'))
        template = self.env.ref('posventa.mail_template_ticket_datos_sap')
        for rec in self:
            if not rec._tiene_datos_sap():
                raise UserError(_('El ticket %s no tiene cargado ningún número de SAP.', rec.name))
            piezas = rec._piezas_a_devolver()
            template.with_context(pv_piezas=piezas).send_mail(rec.id, force_send=True)
            rec._message_log(body=_('Datos de SAP enviados al concesionario (%s piezas a devolver).', len(piezas)))

    def _piezas_a_devolver(self):
        """Piezas a devolver de la orden de servicio del reclamo, leídas de SAP en el momento.

        Si SAP no responde se propaga el error: el mail no sale sin la lista para no dar a entender que no
        hay nada que devolver.
        """
        self.ensure_one()
        orden = (self.sap_numero_orden or '').strip()
        if not orden.isdigit():
            return []
        Consulta = self.env['pv.sap']
        return [Consulta._presentar(fila)
                for fila in Consulta._leer_piezas_a_devolver(orden, concesionario=self.concesionario_id)]

    def _tiene_datos_sap(self):
        self.ensure_one()
        return bool(self.sap_numero_aviso or self.sap_numero_orden or self.sap_numero_pedido)

    def action_rechazar_ticket(self):
        """Rechaza el reclamo por error de carga (EN PROCESO -> RECHAZADO) y abre el correo al concesionario."""
        self.ensure_one()
        self._check_staff()
        self._check_estado(('en_proceso',), _('Solo se pueden rechazar tickets EN PROCESO.'))
        if not self.rechazo_tag_ids:
            raise UserError(_('Debe indicar al menos un motivo de rechazo del reclamo.'))
        self._write_estado({'estado': 'rechazado', 'fecha_cierre': fields.Datetime.now()})
        self._message_log(body=_('Reclamo rechazado. Motivos: %s', ", ".join(self.rechazo_tag_ids.mapped('name'))))

        template = self.env.ref('posventa.mail_template_ticket_rechazado', raise_if_not_found=False)
        return {
            'name': _('Enviar correo'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'mail.compose.message',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_model': 'pv.ticket',
                'default_res_ids': self.ids,
                'default_composition_mode': 'comment',
                'default_template_id': template.id if template else False,
                'default_partner_ids': self.concesionario_id.ids,
                'force_email': True,
            },
        }

    def action_cerrar_ticket(self):
        """Abre el asistente de cierre (ACEPTADO -> CERRADO): solución aplicada, cobertura de garantía y datos SAP."""
        self.ensure_one()
        self._check_staff()
        self._check_estado(('aceptado',), _('Solo se pueden cerrar tickets ACEPTADOS.'))
        return {
            'name': _('Cierre de Reclamo / Garantía y Devolución'),
            'type': 'ir.actions.act_window',
            'res_model': 'pv.cerrar.ticket.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_ticket_id': self.id,
                'default_sap_numero_orden': self.sap_numero_orden or '',
                'default_tipo_garantia': self.tipo_garantia or 'tecnica',
            },
        }

    def _cerrar(self, vals):
        """Usado por el asistente de cierre (ACEPTADO -> CERRADO)."""
        self._check_staff()
        self._check_estado(('aceptado',), _("Solo se pueden cerrar tickets en estado 'Aceptado'."))
        return self._write_estado(dict(vals, estado='cerrado', fecha_cierre=fields.Datetime.now()))

    def _cerrar_por_liberacion(self, motivo):
        """Cierra los reclamos en curso de una máquina que se libera (ABIERTO, EN PROCESO o ACEPTADO -> CERRADO).

        La máquina vuelve a su estado inicial y sus certificados se archivan: el reclamo ya no tiene respaldo.
        Lo llama pv.maquina._liberar con sudo; no pasa por el asistente de cierre ni carga datos de garantía.

        @return los reclamos que se cerraron.
        """
        ahora = fields.Datetime.now()
        en_curso = self.filtered(lambda t: t.estado in ESTADOS_EN_CURSO)
        for rec in en_curso:
            nota = _('Cerrado automáticamente: la máquina fue liberada. Motivo: %s', motivo)
            rec._write_estado({
                'estado': 'cerrado',
                'fecha_cierre': ahora,
                'cerrado_por_liberacion': True,
                'solucion_aplicada': '\n'.join(filter(None, [rec.solucion_aplicada, nota])),
            })
            rec._message_log(body=nota)
        return en_curso

    # --- Retrocesos de estado ---
    def _retroceder(self, desde, vals, mensaje):
        for rec in self:
            if rec.cerrado_por_liberacion:
                raise UserError(_('El ticket %s se cerró al liberar la máquina y no se puede reabrir.', rec.name))
            if rec.estado not in desde:
                raise UserError(_('El ticket %s no se puede devolver desde su estado actual.', rec.name))
            rec._write_estado(vals)
            rec._message_log(body=mensaje % self.env.user.name)

    def action_back_to_borrador(self):
        self._check_admin()
        self._retroceder(('abierto',), {'estado': 'borrador'}, _('Ticket devuelto a Borrador por %s.'))

    def action_back_to_abierto(self):
        self._check_staff()
        self._retroceder(('en_proceso',), {'estado': 'abierto', 'responsable_id': False},
                         _('Ticket devuelto a Abierto por %s.'))

    def action_back_to_en_proceso(self):
        self._check_staff()
        self._retroceder(('aceptado', 'rechazado'), {'estado': 'en_proceso', 'fecha_solucion': False, 'fecha_cierre': False},
                         _('Ticket devuelto a En Proceso por %s.'))

    def action_back_to_aceptado(self):
        self._check_admin()
        self._retroceder(('cerrado',), {'estado': 'aceptado', 'fecha_cierre': False},
                         _('Ticket devuelto a Aceptado por %s.'))

    # --- Notificaciones ---
    def _send_notification_to_staff(self):
        self.ensure_one()
        emails = self.env.ref('posventa.group_pv_staff').sudo().all_user_ids.filtered('email').mapped('email')
        if emails:
            self.env.ref('posventa.mail_template_ticket_creado').sudo().send_mail(
                self.id, force_send=True, email_values={'email_to': ','.join(emails)})

    def _message_get_default_recipients(self, with_cc=False, all_tos=False):
        res = super()._message_get_default_recipients(with_cc=with_cc, all_tos=all_tos)
        for rec in self:
            if rec.concesionario_id:
                res[rec.id].update({'partner_ids': [rec.concesionario_id.id], 'email_to': ''})
        return res

    # --- Portal y asistentes ---
    def _adjuntos_del_concesionario(self):
        """Adjuntos del ticket que ve el concesionario (portal y API): los archivos del reclamo, no los del Staff.

        Quedan afuera los campos binarios (el adjunto de garantía) y lo adjuntado en notas internas escritas por el
        Staff: el archivo del cierre (pv.cerrar.ticket.wizard lo deja en una nota) y lo que el Staff sube en una nota
        del chatter. Lo que sube el concesionario también queda en una nota (la subida de archivos pesados), pero a
        su nombre. Con sudo, como el portal, que no lee ir.attachment.

        @return ir.attachment (sudo).
        """
        self.ensure_one()
        notas = self.env['mail.message'].sudo().search([
            ('model', '=', self._name), ('res_id', '=', self.id),
            '|', ('is_internal', '=', True), ('subtype_id.internal', '=', True),
        ])
        del_staff = notas.filtered(lambda m: any(u.has_group('posventa.group_pv_staff') for u in m.author_id.user_ids))
        internos = del_staff.attachment_ids
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', self._name), ('res_id', '=', self.id), ('type', '=', 'binary'), ('res_field', '=', False),
        ]) - internos

    def portal_adjuntar_archivo(self, nombre, datas, mimetype=None):
        """Adjunta una foto/archivo chico al ticket (los usuarios portal no crean ir.attachment directamente)."""
        self.ensure_one()
        self.check_access('write')
        if self.estado in ('rechazado', 'cerrado'):
            raise UserError(_('No se pueden agregar archivos a un reclamo %s.', dict(ESTADO_TICKET)[self.estado]))
        if len(datas or '') * 3 // 4 > MAX_ADJUNTO_MB * 1024 * 1024:
            raise UserError(_('El archivo supera %s MB: súbalo como archivo pesado.', MAX_ADJUNTO_MB))
        return self.env['ir.attachment'].sudo().create({
            'name': nombre,
            'datas': datas,
            'mimetype': mimetype or 'application/octet-stream',
            'res_model': self._name,
            'res_id': self.id,
        }).id

    @api.model
    def get_wizard_catalog_data(self, sistema_id=None, subsistema_id=None):
        """Catálogo para el asistente de reclamo: desplegables en cascada, campos adicionales y límites de subida."""
        activos = [('active', '=', True)]
        return {
            **self.env['pv.ticket.multimedia'].get_upload_config(),
            'sistemas': self.env['pv.sistema'].search_read(activos, ['id', 'name', 'codigo']),
            'subsistemas': self.env['pv.subsistema'].search_read(
                activos + [('sistema_id', '=', sistema_id)], ['id', 'name', 'codigo', 'placeholder_descripcion']
            ) if sistema_id else [],
            'problemas': self.env['pv.problema'].search_read(
                activos + [('subsistema_id', '=', subsistema_id)], ['id', 'name', 'codigo']
            ) if subsistema_id else [],
            'campos_extras': [{
                'id': c.id,
                'name': c.name,
                'tipo_campo': c.tipo_campo,
                'obligatorio': c.obligatorio,
                'opciones': [o.strip() for o in (c.opciones or '').split('|') if o.strip()],
            } for c in self.env['pv.subsistema.campo'].search([('subsistema_id', '=', subsistema_id)])] if subsistema_id else [],
            'tipos_desvio': self.env['pv.tipo.desvio'].search_read(activos, ['id', 'name', 'codigo']),
        }

    # --- Acciones del backend ---
    def action_view_medidas(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Medidas de %s', self.name),
            'res_model': 'pv.ticket.medida',
            'view_mode': 'list,form',
            'domain': [('ticket_id', '=', self.id)],
            'context': {'default_ticket_id': self.id},
        }

    def action_abrir_carpeta_drive(self):
        """Abre la carpeta de Google Drive del ticket o, si no hay, el primer enlace multimedia disponible."""
        self.ensure_one()
        url = self.drive_folder_url or self.multimedia_url or next(
            (m.drive_folder_url or m.drive_url for m in self.multimedia_ids if m.drive_folder_url or m.drive_url), False)
        if url:
            return {'type': 'ir.actions.act_url', 'url': url, 'target': 'new'}
        if self.multimedia_ids.filtered(lambda m: m.estado_sync == 'procesando'):
            raise UserError(_(
                "Los archivos multimedia se están transfiriendo actualmente a Google Drive. "
                "Por favor aguarde unos instantes mientras finaliza la sincronización (puede consultar el estado en la pestaña Multimedia)."
            ))
        raise UserError(_("No hay una carpeta o archivo de Google Drive asociado a este ticket todavía."))

    def action_adjuntar_multimedia(self):
        """Abre el asistente para adjuntar un archivo multimedia o enlace de Google Drive."""
        self.ensure_one()
        return {
            'name': _('Adjuntar Video / Archivo Multimedia'),
            'type': 'ir.actions.act_window',
            'res_model': 'pv.ticket.multimedia.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_ticket_id': self.id},
        }
