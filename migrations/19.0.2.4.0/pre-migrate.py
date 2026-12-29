# Part of Crucianelli Posventa Module
"""Los sistemas pasan a tener el código del catálogo de avisos de SAP.

El catálogo se carga con noupdate, así que los registros que ya existen se corrigen acá. Solo se tocan los que
conservan el código original: uno cambiado a mano queda como está.
"""

# identificador externo → (código anterior, secuencia anterior, número en SAP)
SISTEMAS = {
    'sistema_chasis': ('SIS-01', 1, 1),
    'sistema_lanza': ('SIS-02', 2, 2),
    'sistema_sustentacion': ('SIS-03', 3, 3),
    'sistema_hidraulico': ('SIS-04', 4, 4),
    'sistema_tolvas': ('SIS-05', 5, 5),
    'sistema_mando_siembra': ('SIS-06', 6, 6),
    'sistema_dosificador_semillas': ('SIS-07', 7, 7),
    'sistema_dosificador_fertilizante': ('SIS-08', 8, 8),
    'sistema_marcadores': ('SIS-09', 9, 9),
    # SAP tiene "Medios de acceso a tolvas" en el 10: desde acá se corre un lugar
    'sistema_cuerpo_siembra': ('SIS-10', 10, 11),
    'sistema_cuchillas': ('SIS-11', 11, 12),
    'sistema_transporte': ('SIS-12', 12, 13),
    'sistema_aspiracion': ('SIS-13', 13, 14),
    'sistema_precision_planting': ('SIS-14', 14, 15),
    'sistema_leaf': ('SIS-15', 15, 16),
}


def migrate(cr, version):
    """Cambia el código y, si no se reordenó a mano, la secuencia.

    @param cr Cursor de la base.
    @param version Versión instalada antes de actualizar.
    """
    for nombre, (codigo, secuencia, numero) in SISTEMAS.items():
        cr.execute("""
            UPDATE pv_sistema s
               SET codigo = %s,
                   sequence = CASE WHEN s.sequence = %s THEN %s ELSE s.sequence END
              FROM ir_model_data d
             WHERE d.module = 'posventa' AND d.model = 'pv.sistema' AND d.name = %s
               AND d.res_id = s.id AND s.codigo = %s
        """, (f'ZCS-{numero:04d}', secuencia, numero, nombre, codigo))
