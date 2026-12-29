# Part of Crucianelli Posventa Module
"""API de posventa, lectura (/posventa/api/v1): máquinas, certificados, reclamos y catálogos.

Por HTTP, con las claves de dos concesionarios: cada uno ve lo suyo y lo ajeno responde 404.
"""
import base64
import json

from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import TestPosventaCommon, DUMMY_PDF_BASE64

RAIZ = '/posventa/api/v1'


class ApiCase(TestPosventaCommon, HttpCase):
    """Base de los tests de la API: una clave por concesionario, máquinas con FRU y un reclamo de cada uno."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Clave = cls.env['pv.api.clave'].with_user(cls.user_admin)
        cls.clave_a = Clave._generar(cls.concesionario_a, cls.user_concesionario_a, 'Sistema de A', 90)
        cls.clave_b = Clave._generar(cls.concesionario_b, cls.user_concesionario_b, 'Sistema de B', 90)
        cls.maquina_a = cls._crear_maquina('OF-API-A', cls.concesionario_a, cliente_id=cls.cliente_final.id)
        cls.maquina_b = cls._crear_maquina('OF-API-B', cls.concesionario_b)
        cls.ticket_a = cls.env['pv.ticket'].with_user(cls.user_concesionario_a).create({
            'maquina_id': cls.maquina_a.id, 'desvio_tipo_id': cls.desvio_faltante.id, 'descripcion': 'Falta manual A',
            'multimedia_url': 'https://drive.google.com/test-a',
        })
        cls.ticket_b = cls.env['pv.ticket'].with_user(cls.user_concesionario_b).create({
            'maquina_id': cls.maquina_b.id, 'desvio_tipo_id': cls.desvio_faltante.id, 'descripcion': 'Falta manual B',
        })

    @classmethod
    def _crear_maquina(cls, of, concesionario, **vals):
        maquina = cls.env['pv.maquina'].create(dict({'tipo': 'plantor', 'of': of, 'concesionario_id': concesionario.id}, **vals))
        cls.env['pv.certificado'].create({
            'maquina_id': maquina.id, 'tipo': 'fru', 'fecha': fields.Date.today(),
            'archivo': DUMMY_PDF_BASE64, 'archivo_nombre': 'fru.pdf',
        })
        return maquina

    def _get(self, ruta, clave=None, **parametros):
        consulta = '&'.join(f'{k}={v}' for k, v in parametros.items())
        return self.url_open(f'{RAIZ}{ruta}' + (f'?{consulta}' if consulta else ''),
                             headers={'Authorization': f'Bearer {clave or self.clave_a}'})

    def _post(self, ruta, datos=None, clave=None, cabeceras=None):
        return self.url_open(f'{RAIZ}{ruta}', data=json.dumps(datos or {}), headers=dict(
            {'Authorization': f'Bearer {clave or self.clave_a}', 'Content-Type': 'application/json'}, **(cabeceras or {})))

    def _patch(self, ruta, datos, clave=None):
        return self.opener.patch(self.base_url() + f'{RAIZ}{ruta}', data=json.dumps(datos), headers={
            'Authorization': f'Bearer {clave or self.clave_a}', 'Content-Type': 'application/json'})

    def _datos(self, ruta, clave=None, **parametros):
        respuesta = self._get(ruta, clave, **parametros)
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        return respuesta.json()['datos']

    def _assert_error(self, respuesta, status, codigo):
        self.assertEqual(respuesta.status_code, status, respuesta.text)
        self.assertEqual(respuesta.json()['error']['codigo'], codigo)


@tagged('post_install', '-at_install')
class TestApiLectura(ApiCase):

    # --- Máquinas ---
    def test_01_maquinas_propias(self):
        respuesta = self._get('/maquinas').json()
        self.assertEqual([m['of'] for m in respuesta['datos']], ['OF-API-A'])
        self.assertEqual(respuesta['paginacion'], {'total': 1, 'limite': 50, 'desde': 0})
        maquina = respuesta['datos'][0]
        self.assertEqual((maquina['tipo'], maquina['tipo_nombre'], maquina['estado']), ('plantor', 'PLANTOR', 'stock'))
        self.assertEqual(maquina['tiene'], {'fru': True, 'feu': False, 'cpm': False})
        self.assertEqual(maquina['cliente'], 'Productor Juan Perez')
        self.assertNotIn('id', maquina, 'La máquina se identifica por la OF, no por el id interno')
        self.assertEqual([m['of'] for m in self._datos('/maquinas', self.clave_b)], ['OF-API-B'])

    def test_02_del_cliente_solo_el_nombre(self):
        texto = self._get('/maquinas/OF-API-A').text
        self.assertIn('Productor Juan Perez', texto)
        self.assertNotIn('juanperez@campo.com', texto)

    def test_03_filtros_y_paginacion(self):
        self._crear_maquina('OF-API-A2', self.concesionario_a)
        liberada = self.env['pv.maquina'].create({'tipo': 'drilor', 'of': 'OF-API-A3', 'concesionario_id': self.concesionario_a.id})
        self.assertEqual({m['of'] for m in self._datos('/maquinas', estado='liberada')}, {liberada.of})
        self.assertEqual({m['of'] for m in self._datos('/maquinas', buscar='Juan')}, {'OF-API-A'})
        self.assertEqual({m['of'] for m in self._datos('/maquinas', buscar='API-A2')}, {'OF-API-A2'})
        pagina = self._get('/maquinas', limite=2, desde=2).json()
        self.assertEqual(len(pagina['datos']), 1)
        self.assertEqual(pagina['paginacion'], {'total': 3, 'limite': 2, 'desde': 2})
        self._assert_error(self._get('/maquinas', estado='inventado'), 422, 'datos_invalidos')
        self._assert_error(self._get('/maquinas', limite=0), 422, 'datos_invalidos')
        self._assert_error(self._get('/maquinas', limite=100000), 422, 'datos_invalidos')

    def test_04_detalle_de_maquina(self):
        maquina = self._datos('/maquinas/OF-API-A')
        self.assertEqual(maquina['proximo_certificado']['tipo'], 'feu')
        self.assertEqual([c['tipo'] for c in maquina['certificados']], ['fru'])
        self.assertEqual(maquina['reclamos'], [{'numero': self.ticket_a.name, 'estado': 'borrador', 'tipo': 'pre_pm'}])
        self.assertEqual(maquina['puede'], {
            'crear_reclamo': True, 'cargar_certificado': True, 'trasladar': True, 'solicitar_liberacion': True})

    def test_05_maquina_ajena_o_inexistente(self):
        self._assert_error(self._get('/maquinas/OF-API-B'), 404, 'no_encontrado')
        self._assert_error(self._get('/maquinas/NO-EXISTE'), 404, 'no_encontrado')

    def test_05b_maquina_por_la_of_de_otro_modulo(self):
        maquina = self.env['pv.maquina'].search([('of', '=', 'OF-API-A')])
        maquina.write({'of_modulo_2': 'MODULO-2', 'numero_maquina': '31060'})
        datos = self._datos('/maquinas/MODULO-2')
        self.assertEqual((datos['of'], datos['of_modulos'], datos['numero_maquina']), ('OF-API-A', ['MODULO-2'], '31060'))
        self.assertEqual([m['of'] for m in self._datos('/maquinas', buscar='3106')], ['OF-API-A'])
        self.assertEqual(len(self._datos('/certificados', of='MODULO-2')), 1)
        self.assertEqual(len(self._datos('/reclamos', of='MODULO-2')), 1)
        # Lo ajeno sigue sin aparecer, tampoco por el otro módulo
        self._assert_error(self._get('/maquinas/MODULO-2', self.clave_b), 404, 'no_encontrado')

    def test_06_traslado_pendiente_hacia_el_concesionario(self):
        self.maquina_b.with_user(self.user_concesionario_b)._iniciar_transferencia(
            self.concesionario_a, self.env.ref('base.state_ar_s'), 'Rosario')
        maquina = self._datos('/maquinas/OF-API-B')
        self.assertEqual(maquina['estado'], 'pendiente')
        self.assertEqual(maquina['traslado_pendiente']['destino'], 'Concesionario A (Rosario)')
        self.assertTrue(maquina['traslado_pendiente']['soy_destino'])
        self.assertFalse(self._datos('/maquinas/OF-API-B', self.clave_b)['traslado_pendiente']['soy_destino'])

    # --- Certificados ---
    def test_10_certificados(self):
        certificados = self._datos('/certificados')
        self.assertEqual([(c['tipo'], c['of'], c['estado']) for c in certificados], [('fru', 'OF-API-A', 'vigente')])
        certificado = certificados[0]
        self.assertEqual(self._datos(f"/certificados/{certificado['id']}"), certificado)
        self.assertEqual(self._datos('/certificados', tipo='feu'), [])
        self.assertEqual(len(self._datos('/certificados', of='OF-API-A')), 1)
        self._assert_error(self._get('/certificados', tipo='inventado'), 422, 'datos_invalidos')

    def test_11_descarga_del_archivo(self):
        certificado = self._datos('/certificados')[0]
        self.assertEqual(certificado['archivo']['nombre'], 'fru.pdf')
        descarga = self.url_open(certificado['archivo']['url'], headers={'Authorization': f'Bearer {self.clave_a}'})
        self.assertEqual(descarga.status_code, 200)
        self.assertEqual(descarga.content, base64.b64decode(DUMMY_PDF_BASE64))
        self.assertIn('fru.pdf', descarga.headers['Content-Disposition'])

    def test_12_certificado_ajeno(self):
        ajeno = self.maquina_b.certificado_ids
        self._assert_error(self._get(f'/certificados/{ajeno.id}'), 404, 'no_encontrado')
        self._assert_error(self._get(f'/certificados/{ajeno.id}/archivo'), 404, 'no_encontrado')
        self._assert_error(self._get('/certificados/999999999'), 404, 'no_encontrado')
        self.assertEqual(self._datos('/certificados', of='OF-API-B'), [])

    # --- Reclamos ---
    def test_20_reclamos(self):
        reclamos = self._datos('/reclamos')
        self.assertEqual([(r['numero'], r['estado'], r['tipo'], r['of']) for r in reclamos],
                         [(self.ticket_a.name, 'borrador', 'pre_pm', 'OF-API-A')])
        self.assertNotIn('id', reclamos[0])
        self.assertEqual(self._datos('/reclamos', estado='abierto'), [])
        self.assertEqual(len(self._datos('/reclamos', buscar='manual')), 1)
        self.assertEqual(self._datos('/reclamos', of='OF-API-B'), [])
        self._assert_error(self._get('/reclamos', estado='inventado'), 422, 'datos_invalidos')

    def test_21_detalle_de_reclamo(self):
        self.ticket_a.with_user(self.user_concesionario_a).action_enviar_ticket()
        self.ticket_a.with_user(self.user_staff).action_tomar_ticket()
        self.ticket_a.with_user(self.user_staff).write({'sap_numero_aviso': '400123', 'sap_notas': 'SAP-SECRETO',
                                                        'prioridad': 'critica'})
        self.env['pv.ticket.medida'].with_user(self.user_staff).create({
            'ticket_id': self.ticket_a.id, 'name': 'Enviar repuesto', 'tipo': 'accion',
            'fecha_vencimiento': fields.Date.today(), 'comentario': 'COMENTARIO-STAFF',
        })
        self.ticket_a.with_user(self.user_staff).message_post(
            body='NOTA-INTERNA', message_type='comment', subtype_xmlid='mail.mt_note')
        self.ticket_a.with_user(self.user_staff).message_post(
            body='Mandamos el repuesto', message_type='comment', subtype_xmlid='mail.mt_comment')

        respuesta = self._get(f'/reclamos/{self.ticket_a.name}')
        reclamo = respuesta.json()['datos']
        self.assertEqual(reclamo['estado'], 'en_proceso')
        self.assertEqual(reclamo['tipo_desvio']['nombre'], self.desvio_faltante.name)
        self.assertEqual(reclamo['responsable'], self.user_staff.name)
        self.assertEqual(reclamo['enlace_multimedia'], 'https://drive.google.com/test-a')
        self.assertEqual([m['titulo'] for m in reclamo['medidas']], ['Enviar repuesto'])
        self.assertEqual([m['texto'] for m in reclamo['mensajes']], ['Mandamos el repuesto'])
        # Los números de SAP los ve, como en el portal
        self.assertEqual(reclamo['sap'], {'aviso': '400123', 'orden': None, 'pedido': None})
        # Lo interno del Staff no sale
        for interno in ('SAP-SECRETO', 'critica', 'NOTA-INTERNA', 'COMENTARIO-STAFF'):
            self.assertNotIn(interno, respuesta.text)

    def test_22_archivos_del_reclamo(self):
        contenido = b'contenido de la foto'
        self.ticket_a.with_user(self.user_concesionario_a).portal_adjuntar_archivo(
            'foto.png', base64.b64encode(contenido).decode(), 'image/png')
        archivo = self._datos(f'/reclamos/{self.ticket_a.name}')['archivos'][0]
        self.assertEqual((archivo['nombre'], archivo['tipo'], archivo['bytes']), ('foto.png', 'image/png', len(contenido)))
        descarga = self.url_open(archivo['url'], headers={'Authorization': f'Bearer {self.clave_a}'})
        self.assertEqual(descarga.content, contenido)
        # El mismo adjunto pedido a través de un reclamo de otro concesionario, o con la clave de otro
        self._assert_error(self._get(f"/reclamos/{self.ticket_b.name}/archivos/{archivo['id']}", self.clave_b), 404, 'no_encontrado')
        self._assert_error(self._get(f"/reclamos/{self.ticket_a.name}/archivos/{archivo['id']}", self.clave_b), 404, 'no_encontrado')
        # Un adjunto que no es del reclamo (el PDF del certificado) no se descarga por acá
        del_certificado = self.env['ir.attachment'].sudo().search(
            [('res_model', '=', 'pv.certificado'), ('res_id', '=', self.maquina_a.certificado_ids.id),
             ('res_field', '=', 'archivo')], limit=1)
        self.assertTrue(del_certificado)
        self._assert_error(self._get(f'/reclamos/{self.ticket_a.name}/archivos/{del_certificado.id}'), 404, 'no_encontrado')
        # El adjunto de garantía es un campo del Staff, no un archivo del reclamo: ni se lista ni se descarga
        self.ticket_a.sudo().write({'garantia_adjunto': base64.b64encode(b'interno'), 'garantia_adjunto_name': 'garantia.pdf'})
        de_garantia = self.env['ir.attachment'].sudo().search(
            [('res_model', '=', 'pv.ticket'), ('res_id', '=', self.ticket_a.id), ('res_field', '=', 'garantia_adjunto')])
        self.assertTrue(de_garantia)
        self.assertEqual(len(self._datos(f'/reclamos/{self.ticket_a.name}')['archivos']), 1)
        self._assert_error(self._get(f'/reclamos/{self.ticket_a.name}/archivos/{de_garantia.id}'), 404, 'no_encontrado')

    def test_23_reclamo_ajeno_o_inexistente(self):
        self._assert_error(self._get(f'/reclamos/{self.ticket_b.name}'), 404, 'no_encontrado')
        self._assert_error(self._get('/reclamos/TK-999999'), 404, 'no_encontrado')

    # --- Catálogos ---
    def test_30_catalogos(self):
        self.env['pv.subsistema.campo'].create({
            'subsistema_id': self.subsistema.id, 'name': 'Presión medida', 'tipo_campo': 'seleccion',
            'obligatorio': True, 'opciones': 'Baja | Alta',
        })
        self.env['pv.problema'].create({'name': 'Archivado', 'codigo': 'ARCH', 'subsistema_id': self.subsistema.id,
                                        'active': False})
        catalogos = self._datos('/catalogos')
        sistema = next(s for s in catalogos['sistemas'] if s['codigo'] == 'HID')
        subsistema = sistema['subsistemas'][0]
        self.assertEqual((subsistema['codigo'], subsistema['nombre']), ('VALV', 'Válvula de Presión'))
        self.assertEqual([p['codigo'] for p in subsistema['problemas']], ['PERD_ACEITE'])
        self.assertEqual(subsistema['campos_adicionales'], [{
            'id': subsistema['campos_adicionales'][0]['id'], 'nombre': 'Presión medida', 'tipo': 'seleccion',
            'obligatorio': True, 'opciones': ['Baja', 'Alta']}])
        self.assertIn(self.desvio_faltante.name, [d['nombre'] for d in catalogos['tipos_desvio']])
        self.assertEqual(catalogos['estados_reclamo']['en_proceso'], 'EN PROCESO')
        self.assertIn('fru', catalogos['tipos_certificado'])

    def test_40_todas_las_rutas_piden_clave(self):
        for ruta in ('/maquinas', '/maquinas/OF-API-A', '/certificados', f'/certificados/{self.maquina_a.certificado_ids.id}',
                     f'/certificados/{self.maquina_a.certificado_ids.id}/archivo', '/reclamos',
                     f'/reclamos/{self.ticket_a.name}', f'/reclamos/{self.ticket_a.name}/archivos/1', '/catalogos'):
            self._assert_error(self.url_open(f'{RAIZ}{ruta}'), 401, 'no_autenticado')
