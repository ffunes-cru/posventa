# Part of Crucianelli Posventa Module
"""El concesionario pasa a ser la empresa (`res.partner`): se va el modelo `pv.concesionario`.

Corre antes de que el ORM cargue los campos nuevos. El módulo `concesionarios` es una dependencia, así que
sus columnas (`res_partner.es_concesionario` y `codigo_sap`) ya existen.

1. Toda columna que apuntaba a `pv_concesionario` pasa a guardar la empresa (`partner_id`) de esa fila.
2. La empresa de cada concesionario activo queda marcada como concesionario, con su código de cliente SAP.
3. Chatter, seguidores, adjuntos y actividades del concesionario pasan a la empresa.
4. La clave de idempotencia de los reclamos lleva adelante el id del concesionario: pasa a llevar el de la empresa.

Dos filas de `pv_concesionario` con la misma empresa terminan en esa empresa. La empresa de un concesionario
archivado no se marca ni se toca: sus máquinas y reclamos quedan apuntando a ella.

La tabla `pv_concesionario` no se borra: Odoo la deja sin modelo y queda como registro de qué empresa
correspondía a cada id viejo.
"""
import logging

from odoo.tools.sql import column_exists, table_exists

_logger = logging.getLogger(__name__)

## Tablas con (modelo, id) que guardaban registros de pv.concesionario: tabla, columna del modelo, columna del id.
TABLAS_POR_MODELO = [
    ('mail_message', 'model', 'res_id'),
    ('mail_followers', 'res_model', 'res_id'),
    ('mail_activity', 'res_model', 'res_id'),
    ('mail_scheduled_message', 'model', 'res_id'),
    ('ir_attachment', 'res_model', 'res_id'),
]


def migrate(cr, version):
    """Pasa a la empresa todo lo que colgaba de `pv_concesionario`.

    @param cr Cursor de la base.
    @param version Versión instalada antes de actualizar.
    """
    if not table_exists(cr, 'pv_concesionario'):
        return
    if not column_exists(cr, 'res_partner', 'es_concesionario'):
        raise RuntimeError("Posventa: falta el módulo 'concesionarios' (res_partner.es_concesionario).")
    _repuntar_columnas(cr)
    _marcar_empresas(cr)
    _repuntar_por_modelo(cr)
    _repuntar_idempotencia(cr)


def _repuntar_columnas(cr):
    """Cada columna con clave foránea a `pv_concesionario` pasa a guardar el id de la empresa."""
    cr.execute("""
        SELECT con.conname, tabla.relname, col.attname
          FROM pg_constraint con
          JOIN pg_class tabla ON tabla.oid = con.conrelid
          JOIN pg_attribute col ON col.attrelid = con.conrelid AND col.attnum = con.conkey[1]
         WHERE con.contype = 'f' AND con.confrelid = 'pv_concesionario'::regclass
           AND array_length(con.conkey, 1) = 1
    """)
    for restriccion, tabla, columna in cr.fetchall():
        cr.execute(f'ALTER TABLE "{tabla}" DROP CONSTRAINT "{restriccion}"')
        cr.execute(f"""
            UPDATE "{tabla}" t SET "{columna}" = c.partner_id
              FROM pv_concesionario c WHERE t."{columna}" = c.id
        """)
        _logger.info("Posventa: %s.%s pasa a la empresa del concesionario (%s filas).", tabla, columna, cr.rowcount)


def _marcar_empresas(cr):
    """Marca como concesionario la empresa de cada concesionario activo y le copia el código de cliente SAP."""
    # Un concesionario es una empresa sin empresa madre (restricción del módulo concesionarios)
    cr.execute("""
        SELECT p.id FROM res_partner p
         WHERE p.parent_id IS NOT NULL
           AND p.id IN (SELECT partner_id FROM pv_concesionario WHERE active)
    """)
    contactos = [fila[0] for fila in cr.fetchall()]
    if contactos:
        _logger.warning(
            "Posventa: los contactos %s eran la empresa de un concesionario pero dependen de otra empresa. No se "
            "marcan como concesionario: hay que corregirlos a mano (sus usuarios no ven nada hasta entonces).", contactos)
    cr.execute("""
        UPDATE res_partner p SET es_concesionario = TRUE, is_company = TRUE
         WHERE p.parent_id IS NULL
           AND p.id IN (SELECT partner_id FROM pv_concesionario WHERE active)
     RETURNING p.id
    """)
    _logger.info("Posventa: %s empresas marcadas como concesionario.", cr.rowcount)
    # El nombre que se muestra pasa a ser el de la empresa (API, portal, importador de máquinas)
    cr.execute("""
        SELECT c.id, c.partner_id FROM pv_concesionario c JOIN res_partner p ON p.id = c.partner_id
         WHERE c.active AND c.name IS DISTINCT FROM p.name ORDER BY c.id
    """)
    if cr.rowcount:
        _logger.warning("Posventa: estos concesionarios tenían un nombre distinto al de su empresa; desde ahora se "
                        "muestra el de la empresa (concesionario, empresa): %s", cr.fetchall())
    # Con dos filas para la misma empresa vale el código de la más vieja; el que la empresa ya tenía no se pisa
    cr.execute("""
        UPDATE res_partner p SET codigo_sap = c.codigo_sap
          FROM (SELECT DISTINCT ON (partner_id) partner_id, codigo_sap
                  FROM pv_concesionario
                 WHERE active AND codigo_sap IS NOT NULL AND codigo_sap != ''
                 ORDER BY partner_id, id) c
         WHERE p.id = c.partner_id AND p.es_concesionario AND (p.codigo_sap IS NULL OR p.codigo_sap = '')
    """)
    cr.execute("""
        SELECT c.id, c.partner_id FROM pv_concesionario c JOIN res_partner p ON p.id = c.partner_id
         WHERE c.active AND c.codigo_sap IS NOT NULL AND c.codigo_sap != ''
           AND ltrim(c.codigo_sap, '0 ') IS DISTINCT FROM ltrim(p.codigo_sap, '0 ')
    """)
    if cr.rowcount:
        _logger.warning("Posventa: el código SAP de estos concesionarios no quedó en su empresa, que tiene otro "
                        "(concesionario, empresa): %s", cr.fetchall())


def _repuntar_por_modelo(cr):
    """Mensajes, seguidores, actividades y adjuntos del concesionario pasan a su empresa."""
    # Un seguidor no se repite por documento: los que la empresa ya tiene (o traen dos filas) se descartan
    cr.execute("""
        DELETE FROM mail_followers f USING pv_concesionario c
         WHERE f.res_model = 'pv.concesionario' AND f.res_id = c.id
           AND (EXISTS (SELECT 1 FROM mail_followers e
                         WHERE e.res_model = 'res.partner' AND e.res_id = c.partner_id AND e.partner_id = f.partner_id)
                OR EXISTS (SELECT 1 FROM mail_followers e JOIN pv_concesionario c2 ON c2.id = e.res_id
                            WHERE e.res_model = 'pv.concesionario' AND c2.partner_id = c.partner_id
                              AND e.partner_id = f.partner_id AND e.id < f.id))
    """)
    for tabla, col_modelo, col_id in TABLAS_POR_MODELO:
        if not table_exists(cr, tabla):
            continue
        cr.execute(f"""
            UPDATE "{tabla}" t SET "{col_modelo}" = 'res.partner', "{col_id}" = c.partner_id
              FROM pv_concesionario c WHERE t."{col_modelo}" = 'pv.concesionario' AND t."{col_id}" = c.id
        """)
        _logger.info("Posventa: %s filas de %s pasan del concesionario a su empresa.", cr.rowcount, tabla)
    cr.execute("""
        UPDATE mail_activity a SET res_model_id = m.id, res_name = p.name
          FROM ir_model m, res_partner p
         WHERE m.model = 'res.partner' AND a.res_model = 'res.partner' AND p.id = a.res_id
           AND a.res_model_id = (SELECT id FROM ir_model WHERE model = 'pv.concesionario')
    """)
    # Identificadores externos de concesionarios exportados o importados: su registro ya no existe
    cr.execute("DELETE FROM ir_model_data WHERE model = 'pv.concesionario'")


def _repuntar_idempotencia(cr):
    """La clave de idempotencia de los reclamos (`<id del concesionario>:<clave>`) pasa a llevar el id de la empresa.

    En dos pasos, con una marca (`#`) adelante, para que la clave única no choque a mitad de camino. Si dos filas
    de la misma empresa usaron la misma clave, la segunda queda marcada como repetida: no vuelve a coincidir con
    ningún pedido.
    """
    if not column_exists(cr, 'pv_ticket', 'api_idempotencia'):
        return
    cr.execute("""
        WITH nuevas AS (
            SELECT t.id, c.partner_id || substr(t.api_idempotencia, strpos(t.api_idempotencia, ':')) AS clave
              FROM pv_ticket t
              JOIN pv_concesionario c ON split_part(t.api_idempotencia, ':', 1) = c.id::text
        ), numeradas AS (
            SELECT id, clave, row_number() OVER (PARTITION BY clave ORDER BY id) AS orden FROM nuevas
        )
        UPDATE pv_ticket t
           SET api_idempotencia = CASE WHEN n.orden = 1 THEN '#' ELSE 'repetida-' || t.id || '#' END || n.clave
          FROM numeradas n WHERE n.id = t.id
    """)
    cr.execute("""
        UPDATE pv_ticket t SET api_idempotencia = substr(t.api_idempotencia, 2)
         WHERE t.api_idempotencia LIKE '#%'
           AND NOT EXISTS (SELECT 1 FROM pv_ticket o WHERE o.api_idempotencia = substr(t.api_idempotencia, 2))
    """)
