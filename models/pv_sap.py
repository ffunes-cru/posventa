# Part of Crucianelli Posventa Module
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

ORIGEN = 'posventa'
# Servicio OData V4 de posventa en SAP (binding ZAPI_POSVENTA_O4)
SERVICIO = '/sap/opu/odata4/sap/zapi_posventa_o4/srvd/sap/zsd_posventa/0001/'
ENTIDADES = ('Aviso', 'Pedido', 'PedidoPosicion', 'Remito', 'RemitoPosicion', 'Orden', 'OrdenComponente')
MAX_DIAS_RANGO = 366
DIAS_POR_DEFECTO = 90
# Largo con ceros a la izquierda de cada número de documento en SAP
LARGO_NUMERO = {'Pedido': 10, 'Entrega': 10, 'Aviso': 12, 'Orden': 12}
# Piezas a devolver de una orden de servicio: componentes con este almacén y esta clase de movimiento
ALMACEN_DEVOLUCION = 'GTIA'
MOVIMIENTO_DEVOLUCION = '262'
# Campos que SAP guarda con ceros a la izquierda (el servicio los puede devolver con o sin ellos) y se muestran
# sin ellos
CAMPOS_NUMERO = {'Pedido', 'Entrega', 'Aviso', 'Orden', 'Concesionario', 'Cliente', 'Posicion', 'PedidoPosicion',
                 'Material'}
# Estados de SAP (A, B, C) de cada campo de estado, en palabras
ESTADOS = {
    'EstadoGlobal': {'A': 'Pendiente', 'B': 'En proceso', 'C': 'Completo'},
    'EstadoEntrega': {'A': 'Sin entregar', 'B': 'Entrega parcial', 'C': 'Entregado'},
    'EstadoSalida': {'A': 'Sin despachar', 'B': 'Despacho parcial', 'C': 'Despachado'},
    'EstadoRechazo': {'B': 'Rechazo parcial', 'C': 'Rechazada'},
}


class SapConsulta(models.Model):
    _inherit = 'sap.consulta'

    concesionario_id = fields.Many2one('res.partner', string='Concesionario', readonly=True, ondelete='set null',
                                       domain=[('es_concesionario', '=', True)],
                                       help='Vacío si la consulta la hizo el Staff sin filtrar por concesionario.')

    @api.model
    def _pruebas_de_conexion(self):
        return super()._pruebas_de_conexion() + [(_('Posventa'), SERVICIO, 'Aviso')]


class PvSap(models.AbstractModel):
    """Consultas de solo lectura de posventa a SAP.

    Es el único camino del módulo hacia SAP. La regla de acceso está acá y no en las vistas: el código de
    cliente con el que se filtra sale del concesionario del usuario, nunca de un parámetro que mande el
    navegador. La consulta en sí (filtro, verificación de cada fila y registro) la hace sap.consulta, del
    módulo sap_conexion.

    Los métodos de consulta empiezan con guion bajo a propósito: no se pueden llamar por RPC.
    """
    _name = 'pv.sap'
    _description = 'Consultas de Posventa a SAP'

    # --- Regla de acceso ---
    @api.model
    def _concesionario_de_la_consulta(self, concesionario=None):
        """Concesionario por el que se filtra la consulta del usuario actual.

        @param concesionario solo lo puede elegir el Staff (vacío = todos); al resto se le ignora.
        @return el concesionario (vacío solo para el Staff) y su código de cliente SAP.
        """
        Concesionario = self.env['res.partner']
        if self.env.su or self.env.user.has_group('posventa.group_pv_staff'):
            concesionario = concesionario or Concesionario
        else:
            concesionario = Concesionario._pv_concesionario_del_usuario()
            if not concesionario:
                raise AccessError(_('Su usuario no pertenece a ningún concesionario.'))
        codigo = concesionario.sudo()._codigo_sap_completo() if concesionario else False
        if concesionario and not codigo:
            raise UserError(_('El concesionario %s no tiene cargado el código de cliente SAP. '
                              'Lo carga el Administrador de Posventa.', concesionario.name))
        return concesionario, codigo

    @api.model
    def _consultar(self, entidad, condiciones, concesionario=None, **opciones):
        """Consulta una entidad del servicio de posventa, restringida al concesionario del usuario.

        @return las filas que son del concesionario (todas, si el Staff consulta sin concesionario).
        """
        if entidad not in ENTIDADES:
            raise ValueError(f'Entidad desconocida: {entidad}')
        concesionario, codigo = self._concesionario_de_la_consulta(concesionario)
        return self.env['sap.consulta']._consultar_odata(
            ORIGEN, SERVICIO, entidad, condiciones, clave=('Concesionario', codigo) if codigo else None,
            registro={'concesionario_id': concesionario.id}, **opciones)

    # --- Criterios ---
    @api.model
    def _numero(self, tipo, valor):
        """Número de documento como lo guarda SAP (con ceros a la izquierda)."""
        valor = (valor or '').strip()
        if not valor.isdigit() or len(valor) > LARGO_NUMERO[tipo]:
            raise UserError(_('El número %s no es válido.', valor))
        return valor.zfill(LARGO_NUMERO[tipo])

    @api.model
    def _rango(self, desde, hasta):
        """Rango de fechas de creación, con valores por defecto y tope de días."""
        hasta = hasta or fields.Date.context_today(self)
        desde = desde or hasta - timedelta(days=DIAS_POR_DEFECTO)
        if desde > hasta:
            raise UserError(_('La fecha desde es posterior a la fecha hasta.'))
        if (hasta - desde).days > MAX_DIAS_RANGO:
            raise UserError(_('El rango de fechas no puede superar %s días.', MAX_DIAS_RANGO))
        return [('FechaCreacion', 'ge', desde), ('FechaCreacion', 'le', hasta)]

    # --- Consultas ---
    @api.model
    def _buscar_pedidos(self, desde=None, hasta=None, numero=None, concesionario=None):
        """Pedidos de posventa por número o, si no hay, por rango de fechas (los más nuevos primero)."""
        condiciones = [('Pedido', 'eq', self._numero('Pedido', numero))] if numero else self._rango(desde, hasta)
        return self._consultar('Pedido', condiciones, concesionario, orden='FechaCreacion desc,Pedido desc')

    @api.model
    def _leer_pedido(self, numero, concesionario=None):
        """Pedido con sus posiciones y las posiciones de sus remitos.

        @return el pedido, o False si no existe o no es del concesionario (no se distingue un caso del otro).
        """
        filas = self._consultar('Pedido', [('Pedido', 'eq', self._numero('Pedido', numero))], concesionario,
                                expandir=['_Posicion', '_RemitoPosicion'], limite=1)
        return filas[0] if filas else False

    @api.model
    def _leer_remito(self, entrega, concesionario=None):
        """Remito (cabecera y posiciones), o False si no existe o no es del concesionario."""
        filas = self._consultar('Remito', [('Entrega', 'eq', self._numero('Entrega', entrega))], concesionario,
                                expandir=['_Posicion'], limite=1)
        return filas[0] if filas else False

    @api.model
    def _buscar_avisos(self, desde=None, hasta=None, numero=None, concesionario=None):
        """Avisos de servicio con su orden y su pedido: ayuda de búsqueda de los números SAP de un reclamo.

        - Con `numero`: los avisos cuyo número lo contiene (alcanza con una parte); las fechas se ignoran.
        - Con alguna fecha: los creados en ese rango.
        - Sin nada: todos los del concesionario, los más nuevos primero (hasta el tope de filas de sap.consulta).
          El Staff que consulta sin concesionario recibe los de los últimos días (DIAS_POR_DEFECTO).
        """
        numero = (numero or '').strip()
        if numero:
            if not numero.isdigit() or len(numero) > LARGO_NUMERO['Aviso']:
                raise UserError(_('El número %s no es válido.', numero))
            condiciones = [('Aviso', 'contains', numero.lstrip('0') or '0')]
        elif desde or hasta or not self._concesionario_de_la_consulta(concesionario)[0]:
            condiciones = self._rango(desde, hasta)
        else:
            condiciones = []
        return self._consultar('Aviso', condiciones, concesionario, orden='FechaCreacion desc,Aviso desc')

    @api.model
    def _leer_componentes(self, orden, concesionario=None):
        """Componentes de una orden de servicio."""
        return self._consultar('OrdenComponente', [('Orden', 'eq', self._numero('Orden', orden))], concesionario)

    @api.model
    def _leer_piezas_a_devolver(self, orden, concesionario=None):
        """Componentes de una orden de servicio que el concesionario tiene que devolver a fábrica.

        La regla la definió Posventa (issue 16): los de movimiento 262 en el almacén GTIA.
        """
        condiciones = [('Orden', 'eq', self._numero('Orden', orden)), ('Almacen', 'eq', ALMACEN_DEVOLUCION),
                       ('ClaseMovimiento', 'eq', MOVIMIENTO_DEVOLUCION)]
        return self._consultar('OrdenComponente', condiciones, concesionario)

    # --- Presentación ---
    @api.model
    def _presentar(self, fila):
        """Copia de una fila de SAP lista para mostrar: números sin ceros, fechas como fecha y estados en palabras.

        Los estados quedan en `<Campo>Texto`; el código original se conserva en el campo.
        """
        resultado = {}
        for campo, valor in fila.items():
            if isinstance(valor, list):
                valor = [self._presentar(hija) for hija in valor]
            elif isinstance(valor, dict):
                valor = self._presentar(valor)
            elif campo in CAMPOS_NUMERO and isinstance(valor, str) and valor.isdigit():
                valor = valor.lstrip('0')
            elif campo.startswith('Fecha'):
                try:
                    valor = fields.Date.to_date(valor) if valor else False
                except ValueError:
                    valor = False
            elif campo in ESTADOS:
                resultado[campo + 'Texto'] = ESTADOS[campo].get(valor or '', '')
            resultado[campo] = valor
        return resultado
