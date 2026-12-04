# Part of Crucianelli Posventa Module
"""Garantía desde la salida de fábrica: las máquinas existentes toman la fecha en que se cargaron."""


def migrate(cr, version):
    cr.execute("""
        UPDATE pv_maquina
           SET fecha_salida_fabrica = create_date::date,
               garantia_vence = (create_date::date + INTERVAL '12 months')::date
         WHERE fecha_salida_fabrica IS NULL
    """)
