# Part of Crucianelli Posventa Module
"""API de posventa para los sistemas de los concesionarios (/posventa/api/v1).

Mismas reglas que el portal: se lee como el usuario de la clave (ACL + reglas de registro, sin `sudo()`) y se
escribe solo a través de los métodos del modelo. El controller traduce JSON y errores, nada más.

Autenticación: `auth='posventa_api'` (models/pv_api_clave.py). Formato de las respuestas:

- bien: `{"datos": ...}`; las listas agregan `"paginacion": {"total", "limite", "desde"}`.
- error: `{"error": {"codigo": ..., "mensaje": ...}}` con estado 401, 403, 404 o 422.
"""
import base64
import binascii
import functools
import json
import logging

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from ..models.pv_api_clave import error_api
from ..models.pv_maquina import ESTADO_MAQUINA, TIPO_MAQUINA
from ..models.pv_ticket import ESTADO_TICKET, TIPO_TICKET
from ..models.pv_ticket_multimedia import MAX_ADJUNTO_MB
from . import api_formato as formato
from .api_formato import RAIZ, fecha_hora

_logger = logging.getLogger(__name__)

LIMITE_POR_DEFECTO = 50
LIMITE_MAXIMO = 200

# Opciones comunes de las rutas: sin sesión ni token CSRF (no hay navegador, la clave va en cada pedido)
RUTA = {'type': 'http', 'auth': 'posventa_api', 'csrf': False, 'save_session': False}


def paginacion(env, parametros):
    """Límite y desplazamiento de una lista, de los parámetros `limite` y `desde`."""
    try:
        limite = int(parametros.get('limite', LIMITE_POR_DEFECTO))
        desde = int(parametros.get('desde', 0))
    except (TypeError, ValueError):
        raise ValidationError(env._('Los parámetros "limite" y "desde" deben ser números enteros.'))
    if not 1 <= limite <= LIMITE_MAXIMO or desde < 0:
        raise ValidationError(env._(
            '"limite" va de 1 a %(maximo)s y "desde" no puede ser negativo.', maximo=LIMITE_MAXIMO))
    return limite, desde


def cuerpo():
    """Cuerpo JSON de un pedido de escritura: siempre un objeto."""
    # Un archivo en base64 ocupa un tercio más que el original; el resto del pedido es chico
    if (request.httprequest.content_length or 0) > MAX_ADJUNTO_MB * 1024 * 1024 * 3 // 2:
        raise ValidationError(_('El pedido es demasiado grande: cada archivo puede tener hasta %s MB.', MAX_ADJUNTO_MB))
    try:
        datos = json.loads(request.httprequest.get_data(as_text=True))
    except ValueError:
        raise ValidationError(_('El cuerpo del pedido debe ser JSON válido.'))
    if not isinstance(datos, dict):
        raise ValidationError(_('El cuerpo del pedido debe ser un objeto JSON.'))
    return datos


def campo_texto(datos, nombre, obligatorio=False):
    valor = datos.get(nombre)
    if valor is None and not obligatorio:
        return False
    if not isinstance(valor, str) or (obligatorio and not valor.strip()):
        raise ValidationError(_('"%s" debe ser un texto.', nombre) if not obligatorio
                              else _('"%s" es obligatorio y debe ser un texto.', nombre))
    return valor.strip()


def campo_fecha(datos, nombre):
    """Fecha AAAA-MM-DD, o False si no vino."""
    valor = datos.get(nombre)
    if valor is None:
        return False
    try:
        if not isinstance(valor, str):
            raise ValueError
        return fields.Date.to_date(valor)
    except ValueError:
        raise ValidationError(_('"%s" debe ser una fecha con el formato AAAA-MM-DD.', nombre))


def campo_archivo(datos, nombre='archivo'):
    """Archivo de un pedido: `{"nombre": ..., "contenido": <base64>}`. Devuelve (nombre, contenido en base64)."""
    archivo = datos.get(nombre)
    if not isinstance(archivo, dict):
        raise ValidationError(_('"%s" es obligatorio: un objeto con "nombre" y "contenido" (en base64).', nombre))
    nombre_archivo = campo_texto(archivo, 'nombre', obligatorio=True)
    contenido = archivo.get('contenido')
    try:
        if not isinstance(contenido, str) or not contenido:
            raise ValueError
        decodificado = base64.b64decode(contenido, validate=True)
    except (ValueError, binascii.Error):
        raise ValidationError(_('El "contenido" del archivo debe estar en base64.'))
    if not decodificado:
        raise ValidationError(_('El archivo está vacío.'))
    if len(decodificado) > MAX_ADJUNTO_MB * 1024 * 1024:
        raise ValidationError(_('El archivo supera %s MB.', MAX_ADJUNTO_MB))
    return nombre_archivo, contenido


def respuesta(datos, status=200, **extra):
    return request.make_json_response(dict(datos=datos, **extra), status=status)


def respuesta_lista(datos, total, limite, desde):
    return respuesta(datos, paginacion={'total': total, 'limite': limite, 'desde': desde})


def endpoint(funcion):
    """Traduce los errores de negocio al formato de la API y registra la llamada.

    Un registro que no existe y uno de otro concesionario responden igual (404): la API no revela qué existe.
    """
    @functools.wraps(funcion)
    def envoltura(self, *args, **kwargs):
        try:
            resultado = funcion(self, *args, **kwargs)
        except MissingError:
            resultado = self._error(404, 'no_encontrado', _('El recurso no existe.'))
        except AccessError:
            resultado = self._error(403, 'sin_permiso', _('La clave no tiene permiso para esta operación.'))
        except (UserError, ValidationError) as e:
            resultado = self._error(422, 'datos_invalidos', e.args[0] if e.args else str(e))
        _logger.info('API posventa: %s %s usuario=%s concesionario=%s estado=%s',
                     request.httprequest.method, request.httprequest.path, request.env.uid,
                     self._concesionario().id, resultado.status_code)
        return resultado
    return envoltura


class PosventaApi(http.Controller):

    def _concesionario(self):
        """Concesionario del usuario de la clave (la autenticación ya verificó que existe)."""
        return request.env['pv.concesionario']._get_concesionario_for_user()

    def _error(self, status, codigo, mensaje):
        request.env.cr.rollback()
        return error_api(status, codigo, mensaje)

    @http.route(f'{RAIZ}/concesionario', methods=['GET'], **RUTA)
    @endpoint
    def concesionario(self, **kw):
        """Concesionario de la clave y vencimiento de la clave: sirve para probar la conexión."""
        concesionario = self._concesionario()
        clave = request.env['pv.api.clave'].sudo().browse(request.pv_api_clave_id)
        return respuesta({
            'nombre': concesionario.name,
            'ciudad': concesionario.city or None,
            'provincia': concesionario.state_id.name or None,
            'clave': {'descripcion': clave.name, 'vence': fecha_hora(clave.vencimiento)},
        })

    # --- Lectura (etapa 2). Todo se busca como el usuario de la clave: lo ajeno no aparece y responde 404. ---
    def _buscar(self, modelo, dominio):
        registro = request.env[modelo].search(dominio, limit=1)
        if not registro:
            raise MissingError(_('El recurso no existe.'))
        return registro

    def _maquina(self, of):
        return self._buscar('pv.maquina', [('of', '=', of)])

    def _reclamo(self, numero):
        return self._buscar('pv.ticket', [('name', '=', numero)])

    def _lista(self, modelo, dominio, formato, parametros, orden):
        limite, desde = paginacion(request.env, parametros)
        Modelo = request.env[modelo]
        registros = Modelo.search(dominio, limit=limite, offset=desde, order=orden)
        return respuesta_lista([formato(rec) for rec in registros], Modelo.search_count(dominio), limite, desde)

    def _filtro(self, parametros, nombre, campo, opciones):
        """Condición de dominio para un parámetro de filtro con valores fijos, o [] si no vino."""
        valor = parametros.get(nombre)
        if not valor:
            return []
        if valor not in dict(opciones):
            raise ValidationError(_('"%(parametro)s" debe ser uno de: %(opciones)s.',
                                    parametro=nombre, opciones=', '.join(dict(opciones))))
        return [(campo, '=', valor)]

    @http.route(f'{RAIZ}/maquinas', methods=['GET'], **RUTA)
    @endpoint
    def maquinas(self, **kw):
        """Máquinas del concesionario y las que le proponen trasladar. Filtros: estado, buscar (OF o cliente)."""
        dominio = self._filtro(kw, 'estado', 'estado', ESTADO_MAQUINA)
        if kw.get('buscar'):
            dominio += ['|', ('of', 'ilike', kw['buscar']), ('cliente_nombre', 'ilike', kw['buscar'])]
        return self._lista('pv.maquina', dominio, formato.maquina, kw, 'create_date desc, id desc')

    @http.route(f'{RAIZ}/maquinas/<string:of>', methods=['GET'], **RUTA)
    @endpoint
    def maquina(self, of, **kw):
        return respuesta(formato.maquina_detalle(self._maquina(of)))

    @http.route(f'{RAIZ}/maquinas/<string:of>/certificados', methods=['POST'], **RUTA)
    @endpoint
    def certificado_cargar(self, of, **kw):
        """Carga un certificado (FRU, FEU, CPM...) de una máquina. Las reglas las aplica el modelo, como en el portal:
        orden FRU → FEU → CPM, uno de cada tipo, fecha, tipo de archivo y que la máquina sea del concesionario."""
        maquina = self._maquina(of)
        datos = cuerpo()
        Certificado = request.env['pv.certificado']
        tipo = campo_texto(datos, 'tipo', obligatorio=True)
        if tipo not in dict(Certificado._fields['tipo'].selection):
            raise ValidationError(_('"tipo" debe ser uno de: %s.', ', '.join(dict(Certificado._fields['tipo'].selection))))
        nombre, contenido = campo_archivo(datos)
        certificado = Certificado.create({
            'maquina_id': maquina.id,
            'tipo': tipo,
            'fecha': campo_fecha(datos, 'fecha') or fields.Date.context_today(Certificado),
            'archivo': contenido,
            'archivo_nombre': nombre,
            'notas': campo_texto(datos, 'observaciones'),
        })
        return respuesta(formato.certificado(certificado), status=201)

    @http.route(f'{RAIZ}/certificados', methods=['GET'], **RUTA)
    @endpoint
    def certificados(self, **kw):
        """Certificados que cargó el concesionario y los de sus máquinas. Filtros: tipo, estado, of."""
        Certificado = request.env['pv.certificado']
        dominio = (self._filtro(kw, 'tipo', 'tipo', Certificado._fields['tipo'].selection)
                   + self._filtro(kw, 'estado', 'estado_certificado', Certificado._fields['estado_certificado'].selection))
        if kw.get('of'):
            dominio.append(('maquina_id.of', '=', kw['of']))
        return self._lista('pv.certificado', dominio, formato.certificado, kw, 'fecha desc, id desc')

    @http.route(f'{RAIZ}/certificados/<int:certificado_id>', methods=['GET'], **RUTA)
    @endpoint
    def certificado(self, certificado_id, **kw):
        return respuesta(formato.certificado(self._buscar('pv.certificado', [('id', '=', certificado_id)])))

    @http.route(f'{RAIZ}/certificados/<int:certificado_id>/archivo', methods=['GET'], **RUTA)
    @endpoint
    def certificado_archivo(self, certificado_id, **kw):
        certificado = self._buscar('pv.certificado', [('id', '=', certificado_id)])
        return request.env['ir.binary']._get_stream_from(
            certificado, 'archivo', filename=certificado.archivo_nombre).get_response(as_attachment=True)

    @http.route(f'{RAIZ}/reclamos', methods=['GET'], **RUTA)
    @endpoint
    def reclamos(self, **kw):
        """Reclamos del concesionario. Filtros: estado, tipo, of, buscar (número o descripción)."""
        dominio = self._filtro(kw, 'estado', 'estado', ESTADO_TICKET) + self._filtro(kw, 'tipo', 'tipo_ticket', TIPO_TICKET)
        if kw.get('of'):
            dominio.append(('of', '=', kw['of']))
        if kw.get('buscar'):
            dominio += ['|', ('name', 'ilike', kw['buscar']), ('descripcion', 'ilike', kw['buscar'])]
        return self._lista('pv.ticket', dominio, formato.reclamo, kw, 'create_date desc, id desc')

    @http.route(f'{RAIZ}/reclamos/<string:numero>', methods=['GET'], **RUTA)
    @endpoint
    def reclamo(self, numero, **kw):
        return respuesta(formato.reclamo_detalle(self._reclamo(numero)))

    @http.route(f'{RAIZ}/reclamos/<string:numero>/archivos/<int:archivo_id>', methods=['GET'], **RUTA)
    @endpoint
    def reclamo_archivo(self, numero, archivo_id, **kw):
        """Descarga un adjunto del reclamo. Con sudo, como el portal: el adjunto tiene que ser de ese reclamo."""
        reclamo = self._reclamo(numero)
        adjunto = request.env['ir.attachment'].sudo().search([
            ('id', '=', archivo_id), ('res_model', '=', 'pv.ticket'), ('res_id', '=', reclamo.id), ('type', '=', 'binary'),
            ('res_field', '=', False)])
        if not adjunto:
            raise MissingError(_('El recurso no existe.'))
        return request.env['ir.binary']._get_stream_from(adjunto).get_response(as_attachment=True)

    @http.route(f'{RAIZ}/catalogos', methods=['GET'], **RUTA)
    @endpoint
    def catalogos(self, **kw):
        """Catálogos para clasificar un reclamo y valores posibles de los campos con opciones fijas."""
        Certificado = request.env['pv.certificado']
        return respuesta({
            'sistemas': [formato.sistema(rec) for rec in request.env['pv.sistema'].search([])],
            'tipos_desvio': [formato.codigo_nombre(rec) for rec in request.env['pv.tipo.desvio'].search([])],
            'tipos_maquina': dict(TIPO_MAQUINA),
            'estados_maquina': dict(ESTADO_MAQUINA),
            'tipos_certificado': dict(Certificado._fields['tipo'].selection),
            'estados_certificado': dict(Certificado._fields['estado_certificado'].selection),
            'tipos_reclamo': dict(TIPO_TICKET),
            'estados_reclamo': dict(ESTADO_TICKET),
        })
