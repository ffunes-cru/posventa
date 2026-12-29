# Part of Crucianelli Posventa Module
import importlib.util
from pathlib import Path

from odoo.tests import tagged

from .common import TestPosventaCommon


@tagged('post_install', '-at_install')
class TestCatalogoSap(TestPosventaCommon):
    """El catálogo de sistemas y subsistemas lleva los códigos del catálogo de avisos de SAP."""

    def _del_modulo(self, modelo):
        ids = self.env['ir.model.data'].search([('module', '=', 'posventa'), ('model', '=', modelo)]).mapped('res_id')
        return self.env[modelo].with_context(active_test=False).browse(ids)

    def test_01_codigos(self):
        sistemas = self._del_modulo('pv.sistema')
        self.assertEqual(sorted(sistemas.mapped('codigo')), [f'ZCS-{n:04d}' for n in range(1, 20)])
        self.assertEqual(self.env.ref('posventa.sistema_cuerpo_siembra').codigo, 'ZCS-0011')

        subsistemas = self._del_modulo('pv.subsistema')
        self.assertEqual(len(subsistemas), 224)
        self.assertEqual(len({(s.sistema_id, s.codigo) for s in subsistemas}), 224, 'el código se repite solo entre sistemas')
        self.assertEqual(subsistemas.sistema_id, sistemas, 'ningún sistema queda sin subsistemas')

    def test_02_migracion_respeta_lo_cambiado_a_mano(self):
        ruta = Path(__file__).parent.parent / 'migrations' / '19.0.2.4.0' / 'pre-migrate.py'
        spec = importlib.util.spec_from_file_location('pv_pre_migrate_2_4', ruta)
        migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migracion)

        leaf = self.env.ref('posventa.sistema_leaf')
        siembra = self.env.ref('posventa.sistema_cuerpo_siembra')
        lanza = self.env.ref('posventa.sistema_lanza')
        leaf.write({'codigo': 'SIS-15', 'sequence': 15})
        siembra.write({'codigo': 'SIS-10', 'sequence': 99})
        lanza.write({'codigo': 'PROPIO', 'sequence': 2})
        self.env.flush_all()
        migracion.migrate(self.env.cr, '19.0.2.1.0')
        self.env.invalidate_all()
        self.assertEqual((leaf.codigo, leaf.sequence), ('ZCS-0016', 16))
        self.assertEqual((siembra.codigo, siembra.sequence), ('ZCS-0011', 99))
        self.assertEqual(lanza.codigo, 'PROPIO')
