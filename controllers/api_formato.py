# Part of Crucianelli Posventa Module
"""Formato JSON de la API de posventa: qué campos de cada registro se publican y con qué nombre.

Estos nombres son el contrato con los sistemas de los concesionarios: no cambian aunque cambie el modelo. Se
publica lo mismo que el concesionario ve en el portal, nunca los datos internos del Staff (notas SAP, prioridad,
KPIs, notas internas). Los números de aviso, orden y pedido de SAP sí: el portal también se los muestra.

Los registros llegan leídos como el usuario de la clave. Los `sudo()` que quedan son los mismos del portal: datos
de otro modelo que el usuario no lee directamente (nombre del autor de un mensaje, adjuntos, OF de una máquina
que ya trasladó) sobre un registro al que sí tiene acceso.
"""
from odoo.tools import html2plaintext

from ..models.pv_maquina import CAMPOS_OF_MODULOS, TIPO_MAQUINA

RAIZ = '/posventa/api/v1'


def fecha(valor):
    """Fecha en ISO 8601 (AAAA-MM-DD)."""
    return valor.isoformat() if valor else None


def fecha_hora(valor):
    """Fecha y hora en ISO 8601, UTC (Odoo las guarda en UTC)."""
    return f'{valor.isoformat(timespec="seconds")}Z' if valor else None


def texto(valor):
    return valor or None


def codigo_nombre(registro):
    """Elemento de un catálogo (sistema, problema, tipo de desvío...) o None."""
    return {'id': registro.id, 'codigo': texto(registro.codigo), 'nombre': registro.name} if registro else None


# --- Máquinas ---
def maquina(rec):
    pendiente = rec.estado == 'pendiente'
    return {
        'of': rec.of,
        'of_modulos': [rec[campo] for campo in CAMPOS_OF_MODULOS if rec[campo]],
        'numero_maquina': texto(rec.numero_maquina),
        'tipo': rec.tipo,
        'tipo_nombre': dict(TIPO_MAQUINA).get(rec.tipo),
        'estado': rec.estado,
        'concesionario': rec.concesionario_nombre,
        'cliente': texto(rec.cliente_nombre),
        'ciudad': texto(rec.ciudad),
        'provincia': texto(rec.provincia_id.name),
        'fecha_liberacion': fecha(rec.fecha_liberacion),
        'fecha_salida_fabrica': fecha(rec.fecha_salida_fabrica),
        'garantia_vence': fecha(rec.garantia_vence),
        'fecha_venta': fecha_hora(rec.fecha_venta),
        'tiene': {'fru': rec.tiene_fru, 'feu': rec.tiene_feu, 'cpm': rec.tiene_cpm},
        'liberacion_solicitada': rec.liberacion_solicitada,
        'traslado_pendiente': {
            'destino': rec.concesionario_destino_nombre,
            'ciudad': texto(rec.ciudad_destino),
            'provincia': texto(rec.provincia_destino_id.name),
            'soy_destino': rec.es_concesionario_destino,
        } if pendiente else None,
    }


def maquina_detalle(rec):
    detalle = rec.get_portal_detail_data()
    proximo = detalle['proximo_certificado']
    return dict(
        maquina(rec),
        proximo_certificado={
            'tipo': proximo['tipo'] or None,
            'fecha_limite': proximo['fecha_limite'] or None,
            'dias_restantes': proximo['dias_restantes'] if proximo['fecha_limite'] else None,
            'estado': proximo['estado'],
        },
        certificados=[certificado(c) for c in rec.certificado_ids.filtered('active').sorted('fecha', reverse=True)],
        reclamos=[{'numero': t.name, 'estado': t.estado, 'tipo': t.tipo_ticket}
                  for t in rec.ticket_ids.sorted('create_date', reverse=True)],
        puede={
            'crear_reclamo': detalle['puede_crear_ticket'],
            'cargar_certificado': detalle['puede_crear_certificado'],
            'trasladar': detalle['puede_transferir'],
            'solicitar_liberacion': detalle['puede_solicitar_liberacion'],
        },
    )


# --- Certificados ---
def certificado(rec):
    return {
        'id': rec.id,
        'tipo': rec.tipo,
        # La máquina pudo haberse trasladado: el certificado que cargó sigue siendo suyo, la máquina ya no
        'of': rec.maquina_id.sudo().of,
        'fecha': fecha(rec.fecha),
        'estado': rec.estado_certificado,
        'concesionario': texto(rec.concesionario_nombre),
        'fecha_limite_carga': fecha(rec.fecha_limite_carga),
        'dias_retraso_carga': rec.dias_retraso_carga,
        'fecha_vencimiento': fecha(rec.fecha_vencimiento),
        'observaciones': texto(rec.notas),
        'archivo': {'nombre': rec.archivo_nombre, 'url': f'{RAIZ}/certificados/{rec.id}/archivo'},
    }


# --- Reclamos ---
def reclamo(rec):
    return {
        'numero': rec.name,
        'estado': rec.estado,
        'tipo': rec.tipo_ticket,
        'of': rec.of,
        'descripcion': texto(rec.descripcion),
        'fecha_creacion': fecha_hora(rec.fecha_creacion),
        'responsable': texto(rec.responsable_nombre),
    }


def reclamo_detalle(rec):
    adjuntos = rec._adjuntos_del_concesionario()
    mensajes = rec.env['mail.message'].search(
        [('model', '=', 'pv.ticket'), ('res_id', '=', rec.id), ('message_type', '=', 'comment'),
         ('is_internal', '=', False), ('subtype_id.internal', '=', False)], order='date, id')
    return dict(
        reclamo(rec),
        certificado_id=rec.certificado_id.id or None,
        cargado_por=texto(rec.operador_nombre),
        tipo_desvio=codigo_nombre(rec.desvio_tipo_id),
        sistema=codigo_nombre(rec.sistema_id),
        subsistema=codigo_nombre(rec.subsistema_id),
        problema=codigo_nombre(rec.problema_id),
        problema_no_listado=rec.problema_no_listado,
        campos_adicionales=[{'id': c.campo_id.id, 'nombre': c.campo_nombre, 'valor': texto(c.valor)}
                            for c in rec.campo_extra_ids],
        acciones_realizadas=texto(rec.acciones_realizadas),
        ubicacion_actual=texto(rec.ubicacion_actual),
        hectareas=rec.hectareas,
        en_garantia_al_reclamar=rec.garantia_vigente,
        cargado_con_plazo_vencido=rec.cargado_con_plazo_vencido,
        dias_atraso_carga=rec.dias_atraso_carga,
        motivos_rechazo=rec.rechazo_tag_ids.mapped('name'),
        garantia_aceptada=rec.garantia_aceptada if rec.estado == 'cerrado' else None,
        motivos_sin_cobertura=rec.garantia_rechazo_tag_ids.mapped('name'),
        solucion_aplicada=texto(rec.solucion_aplicada),
        cerrado_por_liberacion=rec.cerrado_por_liberacion,
        enlace_multimedia=texto(rec.multimedia_url),
        sap={'aviso': texto(rec.sap_numero_aviso), 'orden': texto(rec.sap_numero_orden),
             'pedido': texto(rec.sap_numero_pedido)},
        archivos=[archivo_reclamo(rec, a) for a in adjuntos],
        archivos_pesados=[archivo_pesado(m) for m in rec.multimedia_ids],
        medidas=[medida(m) for m in rec.medida_ids],
        mensajes=[{'fecha': fecha_hora(m.date), 'autor': texto(m.sudo().author_id.name),
                   'texto': html2plaintext(m.body or '').strip()} for m in mensajes],
    )


def archivo_reclamo(reclamo_rec, adjunto):
    return {'id': adjunto.id, 'nombre': adjunto.name, 'tipo': adjunto.mimetype, 'bytes': adjunto.file_size,
            'url': f'{RAIZ}/reclamos/{reclamo_rec.name}/archivos/{adjunto.id}'}


def archivo_pesado(rec):
    """Archivo subido por fragmentos. `estado`: procesando (todavía no está en Drive), disponible o error."""
    return {'id': rec.id, 'nombre': rec.name, 'bytes': rec.file_size, 'estado': rec.estado_sync,
            'url': texto(rec.drive_url)}


def medida(rec):
    return {
        'titulo': rec.name,
        'tipo': rec.tipo,
        'estado': rec.estado,
        'fecha_vencimiento': fecha(rec.fecha_vencimiento),
        'fecha_creacion': fecha_hora(rec.fecha_creacion),
        'fecha_completada': fecha_hora(rec.fecha_completada),
    }


# --- Catálogos ---
def campo_adicional(rec):
    return {
        'id': rec.id,
        'nombre': rec.name,
        'tipo': rec.tipo_campo,
        'obligatorio': rec.obligatorio,
        'opciones': [o.strip() for o in (rec.opciones or '').split('|') if o.strip()],
    }


def sistema(rec):
    """Sistema con sus subsistemas, y cada subsistema con sus problemas y campos adicionales (solo los activos)."""
    return dict(codigo_nombre(rec), subsistemas=[dict(
        codigo_nombre(sub),
        ayuda_descripcion=texto(sub.placeholder_descripcion),
        problemas=[codigo_nombre(p) for p in sub.problema_ids],
        campos_adicionales=[campo_adicional(c) for c in sub.campo_extra_ids],
    ) for sub in rec.subsistema_ids])
