# Part of Crucianelli Posventa Module
"""API de posventa (/posventa/api/v1): autenticación por clave y administración de las claves.

Probado desde afuera, por HTTP: lo que importa es qué responde el servidor a cada clave.
"""
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged

from ..controllers.api import LIMITE_MAXIMO, LIMITE_POR_DEFECTO, paginacion
from ..models.pv_api_clave import AMBITO_API
from .common import TestPosventaCommon

URL = '/posventa/api/v1/concesionario'


@tagged('post_install', '-at_install')
class TestApiPosventa(TestPosventaCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Clave = cls.env['pv.api.clave'].with_user(cls.user_admin)
        cls.clave_a = cls.Clave._generar(cls.concesionario_a, cls.user_concesionario_a, 'Sistema de A', 90)
        cls.clave_b = cls.Clave._generar(cls.concesionario_b, cls.user_concesionario_b, 'Sistema de B', 90)

    def _get(self, clave=None, url=URL, **kwargs):
        headers = {'Authorization': f'Bearer {clave}'} if clave else {}
        return self.url_open(url, headers=headers, **kwargs)

    def _assert_error(self, respuesta, status, codigo):
        self.assertEqual(respuesta.status_code, status)
        self.assertEqual(respuesta.json()['error']['codigo'], codigo)

    def _registro(self, clave):
        return self.env['pv.api.clave'].search([('indice', '=', clave[:8])])

    # --- Autenticación ---
    def test_01_clave_valida_devuelve_su_concesionario(self):
        respuesta = self._get(self.clave_a)
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()['datos']
        self.assertEqual(datos['nombre'], 'Concesionario A (Rosario)')
        self.assertEqual(datos['clave']['descripcion'], 'Sistema de A')
        self.assertTrue(datos['clave']['vence'].endswith('Z'))
        self.assertEqual(self._get(self.clave_b).json()['datos']['nombre'], 'Concesionario B (Córdoba)')

    def test_02_sin_clave_o_clave_inventada(self):
        self._assert_error(self._get(), 401, 'no_autenticado')
        self._assert_error(self._get('0' * 40), 401, 'no_autenticado')
        self._assert_error(self._get(self.clave_a[:-1] + ('0' if self.clave_a[-1] != '0' else '1')), 401, 'no_autenticado')
        self._assert_error(self.url_open(URL, headers={'Authorization': 'Basic abc'}), 401, 'no_autenticado')

    def test_03_la_sesion_del_navegador_no_alcanza(self):
        """Un usuario con sesión abierta no entra a la API sin clave: no hay token CSRF que la proteja."""
        self.authenticate('concesionario_a', 'concesionario_a')
        self._assert_error(self._get(), 401, 'no_autenticado')

    def test_04_clave_vencida(self):
        self.env.cr.execute("UPDATE res_users_apikeys SET expiration_date = now() - interval '1 day' WHERE index = %s",
                            [self.clave_a[:8]])
        self._assert_error(self._get(self.clave_a), 401, 'no_autenticado')
        self.assertEqual(self._get(self.clave_b).status_code, 200)

    def test_05_clave_revocada(self):
        self._registro(self.clave_a).with_user(self.user_admin).action_revocar()
        self._assert_error(self._get(self.clave_a), 401, 'no_autenticado')
        self.env.cr.execute('SELECT count(*) FROM res_users_apikeys WHERE index = %s', [self.clave_a[:8]])
        self.assertEqual(self.env.cr.fetchone()[0], 0, 'Revocar borra también la clave de Odoo')

    def test_06_usuario_desactivado(self):
        self.user_concesionario_a.active = False
        self._assert_error(self._get(self.clave_a), 401, 'no_autenticado')

    def test_07_usuario_que_cambio_de_concesionario(self):
        """La clave se generó para el concesionario A: si el usuario pasa al B, deja de servir."""
        self.user_concesionario_a.partner_id.parent_id = self.partner_conc_b
        self._assert_error(self._get(self.clave_a), 403, 'sin_concesionario')

    def test_08_clave_de_odoo_sin_ambito_no_entra(self):
        """Solo entran las claves generadas desde Posventa, no una clave general del usuario."""
        general = self.env['res.users.apikeys'].with_user(self.user_concesionario_a).sudo()._generate(None, 'general', None)
        self._assert_error(self._get(general), 401, 'no_autenticado')

    def test_09_la_clave_no_sirve_en_la_api_generica_de_odoo(self):
        Apikeys = self.env['res.users.apikeys']
        self.assertEqual(Apikeys._check_credentials(scope=AMBITO_API, key=self.clave_a), self.user_concesionario_a.id)
        # 'rpc' es lo que piden /json/2 (auth='bearer') y el login por XML-RPC
        self.assertFalse(Apikeys._check_credentials(scope='rpc', key=self.clave_a))
        if self.env['ir.module.module'].search([('name', '=', 'rpc'), ('state', '=', 'installed')]):
            respuesta = self.url_open('/json/2/pv.maquina/search', data='{}', headers={
                'Authorization': f'Bearer {self.clave_a}', 'Content-Type': 'application/json'})
            self.assertEqual(respuesta.status_code, 401)

    def test_10_usuario_interno_del_concesionario(self):
        """La API no depende del tipo de usuario: sirve igual con un usuario interno del concesionario."""
        contacto = self.env['res.partner'].create({'name': 'Interno A', 'parent_id': self.partner_conc_a.id})
        interno = self._crear_usuario('interno_a', [self.group_internal, self.group_concesionario], partner_id=contacto.id)
        clave = self.Clave._generar(self.concesionario_a, interno, 'Usuario interno', 30)
        respuesta = self._get(clave)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['datos']['nombre'], 'Concesionario A (Rosario)')

    # --- Administración de las claves ---
    def test_20_solo_el_admin_genera_y_revoca(self):
        for usuario in (self.user_staff, self.user_concesionario_a):
            with self.assertRaises(AccessError):
                self.env['pv.api.clave'].with_user(usuario)._generar(
                    self.concesionario_a, self.user_concesionario_a, 'x', 30)
            with self.assertRaises(AccessError):
                self._registro(self.clave_a).with_user(usuario).unlink()
        self.assertEqual(self._get(self.clave_a).status_code, 200)

    def test_21_validaciones_al_generar(self):
        generar = self.Clave._generar
        with self.assertRaises(UserError):  # usuario de otro concesionario
            generar(self.concesionario_a, self.user_concesionario_b, 'x', 30)
        with self.assertRaises(UserError):  # personal de Crucianelli
            generar(self.concesionario_a, self.user_staff, 'x', 30)
        for dias in (0, -1, 366):
            with self.assertRaises(UserError):
                generar(self.concesionario_a, self.user_concesionario_a, 'x', dias)
        with self.assertRaises(UserError):  # sin descripción
            generar(self.concesionario_a, self.user_concesionario_a, '  ', 30)
        self.user_concesionario_a.group_ids = [(3, self.group_concesionario.id)]
        with self.assertRaises(UserError):  # sin el rol Concesionario
            generar(self.concesionario_a, self.user_concesionario_a, 'x', 30)

    def test_22_asistente_y_ficha_del_concesionario(self):
        accion = self.concesionario_a.with_user(self.user_admin).action_pv_generar_clave_api()
        asistente = self.env['pv.api.clave.wizard'].with_user(self.user_admin).with_context(accion['context']).create({
            'usuario_id': self.user_concesionario_a.id, 'name': 'Desde el asistente', 'dias': 10,
        })
        resultado = asistente.action_generar()
        clave = resultado['context']['default_key']
        self.assertEqual(self._get(clave).status_code, 200)
        claves = self.concesionario_a.with_user(self.user_admin).pv_api_clave_ids
        self.assertEqual(set(claves.mapped('name')), {'Sistema de A', 'Desde el asistente'})
        self.assertFalse(any(claves.mapped('vencida')))
        # El Staff lee el concesionario pero no sus claves
        with self.assertRaises(AccessError):
            self.concesionario_a.with_user(self.user_staff).pv_api_clave_ids.mapped('name')

    def test_23_la_clave_no_queda_guardada(self):
        registro = self._registro(self.clave_a)
        self.assertEqual(registro.indice, self.clave_a[:8])
        self.assertNotIn(self.clave_a, str(registro.read()[0]))

    # --- Paginación ---
    def test_30_paginacion(self):
        self.assertEqual(paginacion(self.env, {}), (LIMITE_POR_DEFECTO, 0))
        self.assertEqual(paginacion(self.env, {'limite': '20', 'desde': '40'}), (20, 40))
        for parametros in ({'limite': 'x'}, {'limite': '0'}, {'limite': str(LIMITE_MAXIMO + 1)}, {'desde': '-1'}):
            with self.assertRaises(ValidationError):
                paginacion(self.env, parametros)
