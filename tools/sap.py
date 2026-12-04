# Part of Crucianelli Posventa Module
"""Cliente de solo lectura del servicio OData V4 de posventa en SAP (binding ZAPI_POSVENTA_O4).

Solo arma la consulta HTTP y devuelve las filas. Las reglas de acceso (qué concesionario puede ver qué)
están en el modelo pv.sap.consulta: este módulo no decide nada sobre permisos.
"""
import re
from datetime import date

import requests

PARAM_URL = 'posventa.sap_url'
PARAM_MANDANTE = 'posventa.sap_client'
PARAM_USUARIO = 'posventa.sap_user'
PARAM_CLAVE = 'posventa.sap_password'

RUTA_SERVICIO = '/sap/opu/odata4/sap/zapi_posventa_o4/srvd/sap/zsd_posventa/0001/'
ENTIDADES = ('Aviso', 'Pedido', 'PedidoPosicion', 'Remito', 'RemitoPosicion', 'Orden', 'OrdenComponente')
TIMEOUT = 20  # segundos: la consulta la espera una persona en pantalla
_CAMPO = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


class SapError(Exception):
    """SAP no configurado o inaccesible. El mensaje es apto para mostrar al usuario (no incluye credenciales)."""


def literal(valor):
    """Literal OData de un valor de Python: texto entre comillas simples (duplicando las propias) o fecha ISO."""
    if isinstance(valor, date):
        return valor.isoformat()
    return "'%s'" % str(valor).replace("'", "''")


def filtro(condiciones):
    """Expresión $filter a partir de [(campo, operador, valor)], unidas con `and`.

    @param condiciones operadores `eq`, `ge` o `le`. El nombre del campo se valida; el valor se escapa.
    """
    partes = []
    for campo, operador, valor in condiciones:
        if not _CAMPO.match(campo) or operador not in ('eq', 'ge', 'le'):
            raise ValueError(f'Condición no permitida: {campo} {operador}')
        partes.append(f'{campo} {operador} {literal(valor)}')
    return ' and '.join(partes)


class SapPosventa:

    def __init__(self, url, mandante, usuario, clave):
        self.url = (url or '').strip().rstrip('/')
        self.mandante = (mandante or '').strip()
        self.usuario = (usuario or '').strip()
        self.clave = clave or ''

    @classmethod
    def desde_ajustes(cls, env):
        get = env['ir.config_parameter'].sudo().get_param
        return cls(get(PARAM_URL), get(PARAM_MANDANTE), get(PARAM_USUARIO), get(PARAM_CLAVE))

    def verificar(self):
        """Comprueba configuración, conexión y permisos del usuario técnico (no devuelve datos)."""
        self.consultar('Aviso', [], campos=['Aviso'], limite=1)

    def consultar(self, entidad, condiciones, campos=None, expandir=None, orden=None, limite=100):
        """Filas de una entidad del servicio.

        @param entidad una de ENTIDADES.
        @param condiciones [(campo, operador, valor)] para el $filter.
        @param expandir asociaciones a traer con cada fila (por ejemplo ['_Posicion']).
        @return lista de diccionarios {campo: valor}.
        """
        if entidad not in ENTIDADES:
            raise ValueError(f'Entidad desconocida: {entidad}')
        if not (self.url and self.usuario and self.clave):
            raise SapError("Falta configurar la conexión con SAP en Ajustes de Posventa.")
        if not self.url.lower().startswith('https://'):
            raise SapError("La dirección de SAP debe empezar con https://.")
        parametros = {'$top': str(int(limite))}
        if condiciones:
            parametros['$filter'] = filtro(condiciones)
        if campos:
            parametros['$select'] = ','.join(campos)
        if expandir:
            parametros['$expand'] = ','.join(expandir)
        if orden:
            parametros['$orderby'] = orden
        if self.mandante:
            parametros['sap-client'] = self.mandante
        try:
            # El certificado del servidor se verifica siempre (verify por defecto): no desactivarlo
            respuesta = requests.get(self.url + RUTA_SERVICIO + entidad, params=parametros,
                                     auth=(self.usuario, self.clave), headers={'Accept': 'application/json'},
                                     timeout=TIMEOUT, allow_redirects=False)
        except requests.exceptions.SSLError:
            raise SapError("No se pudo verificar el certificado del servidor de SAP.") from None
        except requests.exceptions.Timeout:
            raise SapError(f"SAP no respondió en {TIMEOUT} segundos.") from None
        except requests.exceptions.RequestException:
            raise SapError("No se pudo conectar con SAP.") from None
        if respuesta.status_code in (401, 403):
            raise SapError("SAP rechazó el usuario de conexión o le faltan permisos para esta consulta.")
        if respuesta.status_code != 200:
            raise SapError(f"SAP respondió con el código {respuesta.status_code}.")
        try:
            return respuesta.json()['value']
        except (ValueError, KeyError, TypeError):
            raise SapError("La respuesta de SAP no tiene el formato esperado.") from None
