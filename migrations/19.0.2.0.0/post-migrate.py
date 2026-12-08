# Part of Crucianelli Posventa Module
"""Después de pasar el concesionario a la empresa: cada concesionario migrado queda con su equipo de ventas.

El pre-migrate marcó las empresas por SQL, así que no corrió lo que el módulo `concesionarios` hace al marcar
una: crear su equipo de ventas y sumarle los usuarios internos cuyo contacto cuelga de la empresa.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Crea los equipos de ventas que falten y suma a sus usuarios internos.

    @param cr Cursor de la base.
    @param version Versión instalada antes de actualizar.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    concesionarios = env['res.partner'].with_context(active_test=False).search([('es_concesionario', '=', True)])
    concesionarios._concesionario_crear_equipo()
    (concesionarios | concesionarios.child_ids).user_ids._concesionario_sumar_al_equipo()
