# Part of Crucianelli Posventa Module
"""La conexión con SAP pasa al módulo sap_conexion: se conservan los ajustes ya cargados."""

PARAMETROS = {
    'posventa.sap_url': 'sap_conexion.url',
    'posventa.sap_client': 'sap_conexion.mandante',
    'posventa.sap_user': 'sap_conexion.usuario',
    'posventa.sap_password': 'sap_conexion.clave',
}


def migrate(cr, version):
    for anterior, nuevo in PARAMETROS.items():
        cr.execute("""
            UPDATE ir_config_parameter SET key = %s
             WHERE key = %s AND NOT EXISTS (SELECT 1 FROM ir_config_parameter WHERE key = %s)
        """, (nuevo, anterior, nuevo))
        cr.execute("DELETE FROM ir_config_parameter WHERE key = %s", (anterior,))
