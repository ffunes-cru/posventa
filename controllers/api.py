# Part of Crucianelli Posventa Module
"""API de posventa para los sistemas de los concesionarios (/posventa/api/v1).

Mismas reglas que el portal: se lee como el usuario de la clave (ACL + reglas de registro, sin `sudo()`) y se
escribe solo a través de los métodos del modelo. El controller traduce JSON y errores, nada más.

Autenticación: `auth='posventa_api'` (models/pv_api_clave.py). Formato de las respuestas:

- bien: `{"datos": ...}`; las listas agregan `"paginacion": {"total", "limite", "desde"}`.
- error: `{"error": {"codigo": ..., "mensaje": ...}}` con estado 401, 403, 404 o 422.
"""
import functools
import logging

from odoo import _, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from ..models.pv_api_clave import error_api

_logger = logging.getLogger(__name__)

RAIZ = '/posventa/api/v1'
LIMITE_POR_DEFECTO = 50
LIMITE_MAXIMO = 200

# Opciones comunes de las rutas: sin sesión ni token CSRF (no hay navegador, la clave va en cada pedido)
RUTA = {'type': 'http', 'auth': 'posventa_api', 'csrf': False, 'save_session': False}


def fecha_hora(valor):
    """Fecha y hora en ISO 8601, UTC (Odoo las guarda en UTC)."""
    return f'{valor.isoformat(timespec="seconds")}Z' if valor else None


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
