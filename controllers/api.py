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
import mimetypes
import re

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from ..models.pv_api_clave import error_api
from ..models.pv_maquina import ESTADO_MAQUINA, TIPO_MAQUINA
from ..models.pv_ticket import ESTADO_TICKET, TIPO_TICKET
from ..models.pv_ticket_multimedia import MAX_ADJUNTO_MB
from . import api_formato as formato
from .api_formato import RAIZ, fecha_hora
from .multimedia import ErrorDeSubida, _sanitize_filename, recibir_fragmento

_logger = logging.getLogger(__name__)

LIMITE_POR_DEFECTO = 50
LIMITE_MAXIMO = 200

# Campos de un reclamo que acepta la API: nombre en el JSON → campo del modelo (y su catálogo)
CAMPOS_TEXTO_RECLAMO = {
    'descripcion': 'descripcion',
    'acciones_realizadas': 'acciones_realizadas',
    'ubicacion_actual': 'ubicacion_actual',
    'enlace_multimedia': 'multimedia_url',
}
CAMPOS_CATALOGO_RECLAMO = {
    'tipo_desvio_id': ('desvio_tipo_id', 'pv.tipo.desvio'),
    'sistema_id': ('sistema_id', 'pv.sistema'),
    'subsistema_id': ('subsistema_id', 'pv.subsistema'),
    'problema_id': ('problema_id', 'pv.problema'),
}
CAMPOS_CREAR_RECLAMO = {*CAMPOS_TEXTO_RECLAMO, *CAMPOS_CATALOGO_RECLAMO, 'problema_no_listado', 'hectareas',
                        'campos_adicionales', 'archivos', 'enviar'}
# El sistema y el subsistema definen los campos adicionales: para cambiarlos se crea otro reclamo
CAMPOS_MODIFICAR_RECLAMO = CAMPOS_CREAR_RECLAMO - {'sistema_id', 'subsistema_id', 'archivos', 'enviar'}

# Opciones comunes de las rutas: sin sesión ni token CSRF (no hay navegador, la clave va en cada pedido)
RUTA = {'type': 'http', 'auth': 'posventa_api', 'csrf': False, 'save_session': False}


## Tope de `desde`: más allá, PostgreSQL no lo acepta como OFFSET y el error no llegaba como JSON.
DESDE_MAXIMO = 10 ** 9


def paginacion(env, parametros):
    """Límite y desplazamiento de una lista, de los parámetros `limite` y `desde`."""
    try:
        limite = int(parametros.get('limite', LIMITE_POR_DEFECTO))
        desde = int(parametros.get('desde', 0))
    except (TypeError, ValueError):
        raise ValidationError(env._('Los parámetros "limite" y "desde" deben ser números enteros.'))
    if not 1 <= limite <= LIMITE_MAXIMO or not 0 <= desde <= DESDE_MAXIMO:
        raise ValidationError(env._(
            '"limite" va de 1 a %(maximo)s y "desde" de 0 a %(desde)s.', maximo=LIMITE_MAXIMO, desde=DESDE_MAXIMO))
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


def solo_campos(datos, permitidos):
    """Rechaza los campos que la ruta no acepta: un nombre mal escrito no pasa en silencio."""
    sobran = sorted(set(datos) - set(permitidos))
    if sobran:
        raise ValidationError(_('Campos no admitidos: %(sobran)s. Admitidos: %(permitidos)s.',
                                sobran=', '.join(sobran), permitidos=', '.join(sorted(permitidos))))


def campo_entero(datos, nombre):
    """Entero (por ejemplo un id de /catalogos), o False si no vino o vino null."""
    valor = datos.get(nombre)
    if valor is None:
        return False
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ValidationError(_('"%s" debe ser un número entero.', nombre))
    return valor


def campo_numero(datos, nombre):
    valor = datos.get(nombre)
    if valor is None:
        return 0.0
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValidationError(_('"%s" debe ser un número.', nombre))
    return float(valor)


def campo_si_no(datos, nombre):
    valor = datos.get(nombre, False)
    if not isinstance(valor, bool):
        raise ValidationError(_('"%s" debe ser true o false.', nombre))
    return valor


def parametro_entero(parametros, nombre):
    """Entero no negativo de la dirección del pedido (?nombre=...), obligatorio."""
    try:
        valor = int(parametros.get(nombre))
    except (TypeError, ValueError):
        raise ValidationError(_('El parámetro "%s" es obligatorio y debe ser un número entero.', nombre))
    if valor < 0:
        raise ValidationError(_('El parámetro "%s" no puede ser negativo.', nombre))
    return valor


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
        return request.env['res.partner']._pv_concesionario_del_usuario()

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
        return self._buscar('pv.maquina', request.env['pv.maquina']._dominio_of(of))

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
        """Máquinas del concesionario y las que le proponen trasladar. Filtros: estado, buscar (OF, número de máquina o cliente)."""
        dominio = self._filtro(kw, 'estado', 'estado', ESTADO_MAQUINA)
        if kw.get('buscar'):
            dominio += ['|', ('cliente_nombre', 'ilike', kw['buscar']),
                        *request.env['pv.maquina']._dominio_buscar(kw['buscar'])]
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
            dominio += request.env['pv.maquina']._dominio_of(kw['of'], 'maquina_id.')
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

    # --- Reclamos: crear, completar y enviar (etapa 4) ---
    def _catalogo(self, modelo, datos, nombre):
        """Id de un elemento de catálogo que vino en el pedido, verificado (o False)."""
        valor = campo_entero(datos, nombre)
        if valor and not request.env[modelo].search_count([('id', '=', valor)]):
            raise ValidationError(_('"%s" no es un id de /catalogos.', nombre))
        return valor

    def _valores_reclamo(self, datos):
        """Valores del modelo para los campos del pedido que vinieron (los que no vinieron no se tocan)."""
        vals = {}
        for nombre, campo in CAMPOS_TEXTO_RECLAMO.items():
            if nombre in datos:
                vals[campo] = campo_texto(datos, nombre)
        for nombre, (campo, modelo) in CAMPOS_CATALOGO_RECLAMO.items():
            if nombre in datos:
                vals[campo] = self._catalogo(modelo, datos, nombre)
        if 'problema_no_listado' in datos:
            vals['problema_no_listado'] = campo_si_no(datos, 'problema_no_listado')
        if 'hectareas' in datos:
            vals['hectareas'] = campo_numero(datos, 'hectareas')
        return vals

    def _campos_adicionales(self, datos, subsistema, reclamo=None):
        """Comandos para `campo_extra_ids`: una línea por cada campo adicional del subsistema, como arma el asistente
        del portal. Si falta un obligatorio o el valor no es una opción, lo rechaza el modelo."""
        dados = datos.get('campos_adicionales') or []
        if not isinstance(dados, list) or not all(isinstance(d, dict) for d in dados):
            raise ValidationError(_('"campos_adicionales" debe ser una lista de objetos {"id", "valor"}.'))
        valores = {}
        for dado in dados:
            solo_campos(dado, ('id', 'valor'))
            valor = dado.get('valor')
            if isinstance(valor, bool):
                valor = 'true' if valor else ''
            elif valor is not None and not isinstance(valor, (str, int, float)):
                raise ValidationError(_('El "valor" de un campo adicional debe ser texto, número, true o false.'))
            valores[campo_entero(dado, 'id')] = '' if valor is None else str(valor).strip()
        campos = subsistema.campo_extra_ids
        ajenos = set(valores) - set(campos.ids)
        if ajenos:
            raise ValidationError(_('Campos adicionales que no son del subsistema del reclamo: %s.',
                                    ', '.join(str(a) for a in sorted(ajenos, key=str))))
        existentes = {linea.campo_id.id: linea for linea in reclamo.campo_extra_ids} if reclamo else {}
        comandos = []
        for campo in campos:
            if campo.id not in existentes:
                comandos.append((0, 0, {'campo_id': campo.id, 'valor': valores.get(campo.id, '')}))
            elif campo.id in valores:
                comandos.append((1, existentes[campo.id].id, {'valor': valores[campo.id]}))
        return comandos

    def _adjuntar(self, reclamo, datos):
        """Adjunta un archivo liviano al reclamo. El tipo sale del nombre, no de lo que diga el pedido."""
        solo_campos(datos, ('nombre', 'contenido'))
        nombre, contenido = campo_archivo({'archivo': datos})
        adjunto_id = reclamo.portal_adjuntar_archivo(
            nombre, contenido, mimetypes.guess_type(nombre)[0] or 'application/octet-stream')
        return request.env['ir.attachment'].sudo().browse(adjunto_id)

    def _idempotencia(self):
        """Clave del encabezado `Idempotency-Key`, con el concesionario adelante (las claves no chocan entre
        concesionarios), o False si no vino."""
        clave = (request.httprequest.headers.get('Idempotency-Key') or '').strip()
        if not clave:
            return False
        if len(clave) > 100 or not clave.isprintable():
            raise ValidationError(_('El encabezado Idempotency-Key admite hasta 100 caracteres imprimibles.'))
        return f'{self._concesionario().id}:{clave}'

    @http.route(f'{RAIZ}/maquinas/<string:of>/reclamos', methods=['POST'], **RUTA)
    @endpoint
    def reclamo_crear(self, of, **kw):
        """Crea un reclamo de la máquina, en borrador o ya enviado (`"enviar": true`). El tipo (Pre o Post-PM) sale
        de la máquina. Todo el pedido es una sola operación: si algo falla, no queda nada creado."""
        maquina = self._maquina(of)
        datos = cuerpo()
        solo_campos(datos, CAMPOS_CREAR_RECLAMO)
        Reclamo = request.env['pv.ticket']
        idempotencia = self._idempotencia()
        if idempotencia:
            existente = Reclamo.search([('api_idempotencia', '=', idempotencia)], limit=1)
            if existente:
                return respuesta(formato.reclamo_detalle(existente))
            if Reclamo.sudo().search_count([('api_idempotencia', '=', idempotencia)]):
                raise ValidationError(_('Esa clave de idempotencia ya se usó en un reclamo que ya no es de su concesionario.'))
        archivos = datos.get('archivos') or []
        if not isinstance(archivos, list) or not all(isinstance(a, dict) for a in archivos):
            raise ValidationError(_('"archivos" debe ser una lista de objetos {"nombre", "contenido"}.'))

        vals = dict(self._valores_reclamo(datos), maquina_id=maquina.id, api_idempotencia=idempotencia)
        subsistema = request.env['pv.subsistema'].browse(vals.get('subsistema_id'))
        if subsistema:
            vals['campo_extra_ids'] = self._campos_adicionales(datos, subsistema)
        elif datos.get('campos_adicionales'):
            raise ValidationError(_('"campos_adicionales" necesita un "subsistema_id".'))
        reclamo = Reclamo.create(vals)
        for archivo in archivos:
            self._adjuntar(reclamo, archivo)
        if campo_si_no(datos, 'enviar'):
            reclamo.action_enviar_ticket()
        return respuesta(formato.reclamo_detalle(reclamo), status=201)

    @http.route(f'{RAIZ}/reclamos/<string:numero>', methods=['PATCH'], **RUTA)
    @endpoint
    def reclamo_modificar(self, numero, **kw):
        """Modifica un reclamo en borrador. Solo cambian los campos que vienen en el pedido."""
        reclamo = self._reclamo(numero)
        datos = cuerpo()
        solo_campos(datos, CAMPOS_MODIFICAR_RECLAMO)
        vals = self._valores_reclamo(datos)
        if 'campos_adicionales' in datos:
            vals['campo_extra_ids'] = self._campos_adicionales(datos, reclamo.subsistema_id, reclamo)
        if vals:
            reclamo.write(vals)
        return respuesta(formato.reclamo_detalle(reclamo))

    @http.route(f'{RAIZ}/reclamos/<string:numero>/archivos', methods=['POST'], **RUTA)
    @endpoint
    def reclamo_adjuntar(self, numero, **kw):
        """Agrega un archivo liviano (foto, PDF) al reclamo, también después de enviado."""
        reclamo = self._reclamo(numero)
        return respuesta(formato.archivo_reclamo(reclamo, self._adjuntar(reclamo, cuerpo())), status=201)

    # --- Traslados y liberación (etapa 6): los mismos métodos del modelo que usa el portal ---
    @http.route(f'{RAIZ}/concesionarios', methods=['GET'], **RUTA)
    @endpoint
    def concesionarios(self, **kw):
        """Concesionarios de la red, para elegir el destino de un traslado."""
        propio = self._concesionario()
        # Con sudo: el usuario de la clave solo lee su propia empresa; del resto se publican el id y el nombre
        red = request.env['res.partner'].sudo().search([('es_concesionario', '=', True)], order='name, id')
        return respuesta([{'id': rec.id, 'nombre': rec.name, 'propio': rec == propio} for rec in red])

    @http.route(f'{RAIZ}/provincias', methods=['GET'], **RUTA)
    @endpoint
    def provincias(self, **kw):
        return respuesta([{'id': rec.id, 'codigo': rec.code, 'nombre': rec.name}
                          for rec in request.env['res.country.state'].search([('country_id.code', '=', 'AR')])])

    @http.route(f'{RAIZ}/maquinas/<string:of>/traslado', methods=['POST'], **RUTA)
    @endpoint
    def traslado_proponer(self, of, **kw):
        """Propone trasladar una máquina en STOCK a otro concesionario; queda pendiente hasta que el destino acepte."""
        maquina = self._maquina(of)
        datos = cuerpo()
        solo_campos(datos, ('concesionario_id', 'provincia_id', 'ciudad'))
        maquina._iniciar_transferencia(
            request.env['res.partner'].browse(campo_entero(datos, 'concesionario_id') or []),
            request.env['res.country.state'].browse(campo_entero(datos, 'provincia_id') or []),
            campo_texto(datos, 'ciudad') or '')
        return respuesta(formato.maquina_detalle(maquina))

    @http.route(f'{RAIZ}/maquinas/<string:of>/traslado/<string:accion>', methods=['POST'], **RUTA)
    @endpoint
    def traslado_resolver(self, of, accion, **kw):
        """`aceptar` o `rechazar` (el concesionario destino) o `cancelar` (el de origen) un traslado pendiente."""
        maquina = self._maquina(of)
        acciones = {'aceptar': maquina.action_aceptar_transferencia, 'rechazar': maquina.action_rechazar_transferencia,
                    'cancelar': maquina.action_cancelar_transferencia}
        if accion not in acciones:
            raise MissingError(_('El recurso no existe.'))
        acciones[accion]()
        if accion == 'rechazar':  # el destino deja de ver la máquina
            return respuesta({'of': of, 'traslado': 'rechazado'})
        return respuesta(formato.maquina_detalle(maquina))

    @http.route(f'{RAIZ}/maquinas/<string:of>/liberacion', methods=['POST'], **RUTA)
    @endpoint
    def liberacion_solicitar(self, of, **kw):
        """Pide liberar la máquina (canje o reinicio). La aprueba el Administrador de Posventa."""
        maquina = self._maquina(of)
        datos = cuerpo()
        solo_campos(datos, ('motivo',))
        maquina.action_solicitar_liberacion(campo_texto(datos, 'motivo') or '')
        return respuesta(formato.maquina_detalle(maquina))

    # --- Archivos pesados por fragmentos (etapa 5): la misma subida del portal, controllers/multimedia.py ---
    @http.route(f'{RAIZ}/limites', methods=['GET'], **RUTA)
    @endpoint
    def limites(self, **kw):
        """Tamaños que acepta la API. Un archivo más grande que `archivo_bytes` se sube por fragmentos."""
        config = request.env['pv.ticket.multimedia'].get_upload_config()
        return respuesta({
            'archivo_bytes': config['max_adjunto_bytes'],
            'fragmento_bytes': config['chunk_size_bytes'],
            'archivo_pesado_bytes': config['max_file_size_bytes'],
            'almacenamiento': config['storage_mode'],
        })

    @http.route(f'{RAIZ}/reclamos/<string:numero>/archivos_pesados', methods=['POST'], **RUTA)
    @endpoint
    def reclamo_fragmento(self, numero, **kw):
        """Recibe un fragmento de un archivo pesado: los bytes en el cuerpo del pedido y los datos en la dirección
        (`subida`, `nombre`, `fragmento`, `fragmentos`, `bytes`). Con el último fragmento se arma el archivo."""
        reclamo = self._reclamo(numero)
        if reclamo.estado in ('rechazado', 'cerrado'):
            raise UserError(_('No se pueden agregar archivos a un reclamo %s.', dict(ESTADO_TICKET)[reclamo.estado]))
        subida = kw.get('subida') or ''
        if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', subida):
            raise ValidationError(_('"subida" identifica el archivo que se está subiendo: de 8 a 64 letras, números, '
                                    'guiones o guiones bajos, el mismo en todos sus fragmentos.'))
        nombre = (kw.get('nombre') or '').strip()
        if not nombre:
            raise ValidationError(_('El parámetro "nombre" (nombre del archivo) es obligatorio.'))
        fragmento, fragmentos, tamano = (parametro_entero(kw, p) for p in ('fragmento', 'fragmentos', 'bytes'))
        limite = request.env['pv.ticket.multimedia']._get_chunk_size_bytes()
        if (request.httprequest.content_length or 0) > limite:
            raise ValidationError(_('El fragmento supera el tamaño máximo (%s bytes).', limite))
        datos = request.httprequest.get_data()
        try:
            # La carpeta de staging lleva el reclamo: una subida no puede pisar la de otro reclamo
            resultado = recibir_fragmento(reclamo, f'api-{reclamo.id}-{subida}', _sanitize_filename(nombre),
                                          fragmento, fragmentos, tamano, lambda archivo: archivo.write(datos))
        except ErrorDeSubida as e:
            if e.status == 404:
                raise MissingError(e.mensaje)
            if e.status == 403:
                raise AccessError(e.mensaje)
            raise ValidationError(e.mensaje)
        if resultado['status'] != 'completed':
            return respuesta({'estado': 'fragmento_recibido', 'fragmento': fragmento, 'fragmentos': fragmentos})
        if resultado['storage_mode'] == 'odoo':
            adjunto = request.env['ir.attachment'].sudo().browse(resultado['attachment_id'])
            archivo = formato.archivo_reclamo(reclamo, adjunto)
        else:
            archivo = formato.archivo_pesado(request.env['pv.ticket.multimedia'].browse(resultado['multimedia_id']))
        return respuesta({'estado': 'completo', 'almacenamiento': resultado['storage_mode'], 'archivo': archivo}, status=201)

    @http.route(f'{RAIZ}/reclamos/<string:numero>/enviar', methods=['POST'], **RUTA)
    @endpoint
    def reclamo_enviar(self, numero, **kw):
        """Envía el reclamo al Staff (BORRADOR → ABIERTO). Necesita al menos un archivo o el enlace de multimedia."""
        reclamo = self._reclamo(numero)
        reclamo.action_enviar_ticket()
        return respuesta(formato.reclamo_detalle(reclamo))

    @http.route(f'{RAIZ}/reclamos/<string:numero>/mensajes', methods=['POST'], **RUTA)
    @endpoint
    def reclamo_mensaje(self, numero, **kw):
        """Deja un mensaje para el Staff en el reclamo."""
        reclamo = self._reclamo(numero)
        datos = cuerpo()
        solo_campos(datos, ('texto',))
        reclamo.message_post(body=campo_texto(datos, 'texto', obligatorio=True), message_type='comment',
                             subtype_xmlid='mail.mt_comment')
        return respuesta(formato.reclamo_detalle(reclamo)['mensajes'][-1], status=201)

    @http.route(f'{RAIZ}/reclamos', methods=['GET'], **RUTA)
    @endpoint
    def reclamos(self, **kw):
        """Reclamos del concesionario. Filtros: estado, tipo, of, buscar (número o descripción)."""
        dominio = self._filtro(kw, 'estado', 'estado', ESTADO_TICKET) + self._filtro(kw, 'tipo', 'tipo_ticket', TIPO_TICKET)
        if kw.get('of'):
            dominio += ['|', ('of', '=', kw['of']), *request.env['pv.maquina']._dominio_of(kw['of'], 'maquina_id.')]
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
        adjunto = reclamo._adjuntos_del_concesionario().filtered(lambda a: a.id == archivo_id)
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
