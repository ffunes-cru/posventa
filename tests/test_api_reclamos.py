# Part of Crucianelli Posventa Module
"""API de posventa: crear, completar y enviar reclamos."""
import base64

from odoo import fields
from odoo.tests import tagged

from .common import DUMMY_PDF_BASE64
from .test_api_lectura import RAIZ, ApiCase

FOTO = {'nombre': 'foto.png', 'contenido': base64.b64encode(b'una foto').decode()}


@tagged('post_install', '-at_install')
class TestApiReclamos(ApiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Máquina con puesta en marcha: sus reclamos son Post-PM
        cls.vendida = cls._crear_maquina('OF-API-VENDIDA', cls.concesionario_a)
        for tipo in ('feu', 'cpm'):
            cls.env['pv.certificado'].create({
                'maquina_id': cls.vendida.id, 'tipo': tipo, 'fecha': fields.Date.today(),
                'archivo': DUMMY_PDF_BASE64, 'archivo_nombre': f'{tipo}.pdf',
            })
        cls.campo_presion = cls.env['pv.subsistema.campo'].create({
            'subsistema_id': cls.subsistema.id, 'name': 'Presión', 'tipo_campo': 'seleccion',
            'obligatorio': True, 'opciones': 'Baja|Alta'})
        cls.campo_nota = cls.env['pv.subsistema.campo'].create({'subsistema_id': cls.subsistema.id, 'name': 'Nota'})
        cls.post_pm = {
            'descripcion': 'Pierde aceite', 'sistema_id': cls.sistema.id, 'subsistema_id': cls.subsistema.id,
            'problema_id': cls.problema.id, 'hectareas': 350,
            'campos_adicionales': [{'id': cls.campo_presion.id, 'valor': 'Alta'}],
        }

    def _crear(self, of='OF-API-A', clave=None, idempotencia=None, **datos):
        datos = dict({'descripcion': 'Faltan bulones', 'tipo_desvio_id': self.desvio_faltante.id}, **datos)
        return self._post(f'/maquinas/{of}/reclamos', datos, clave,
                          {'Idempotency-Key': idempotencia} if idempotencia else None)

    def _tickets(self, maquina):
        return self.env['pv.ticket'].search([('maquina_id', '=', maquina.id)])

    # --- Crear ---
    def test_01_crea_un_borrador(self):
        respuesta = self._crear(acciones_realizadas='Se revisó la tolva')
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        datos = respuesta.json()['datos']
        self.assertEqual((datos['estado'], datos['tipo'], datos['of']), ('borrador', 'pre_pm', 'OF-API-A'))
        self.assertEqual(datos['tipo_desvio']['id'], self.desvio_faltante.id)
        self.assertEqual(datos['acciones_realizadas'], 'Se revisó la tolva')
        ticket = self.env['pv.ticket'].search([('name', '=', datos['numero'])])
        self.assertEqual(ticket.concesionario_id, self.concesionario_a)
        self.assertEqual(ticket.operador_id, self.user_concesionario_a.partner_id)
        self.assertEqual(self._datos(f"/reclamos/{datos['numero']}"), datos)

    def test_02_crea_con_archivos_y_envia(self):
        respuesta = self._crear(archivos=[FOTO], enviar=True)
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        datos = respuesta.json()['datos']
        self.assertEqual(datos['estado'], 'abierto')
        self.assertEqual([(a['nombre'], a['tipo']) for a in datos['archivos']], [('foto.png', 'image/png')])
        descarga = self.url_open(datos['archivos'][0]['url'], headers={'Authorization': f'Bearer {self.clave_a}'})
        self.assertEqual(descarga.content, b'una foto')

    def test_03_enviar_sin_archivos_no_crea_nada(self):
        """El pedido es una sola operación: si el envío falla, tampoco queda el borrador."""
        antes = self._tickets(self.maquina_a)
        respuesta = self._crear(enviar=True)
        self._assert_error(respuesta, 422, 'datos_invalidos')
        self.assertIn('adjuntar', respuesta.json()['error']['mensaje'])
        self.assertEqual(self._tickets(self.maquina_a), antes)
        # Con el enlace de multimedia alcanza
        self.assertEqual(self._crear(enviar=True, enlace_multimedia='https://drive.google.com/x').json()['datos']['estado'],
                         'abierto')

    def test_04_post_pm(self):
        respuesta = self._crear(of='OF-API-VENDIDA', tipo_desvio_id=None, **self.post_pm)
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        datos = respuesta.json()['datos']
        self.assertEqual((datos['tipo'], datos['hectareas']), ('post_pm', 350))
        self.assertEqual((datos['sistema']['codigo'], datos['subsistema']['codigo'], datos['problema']['codigo']),
                         ('HID', 'VALV', 'PERD_ACEITE'))
        # Una línea por cada campo adicional del subsistema, también el que no vino
        self.assertEqual({c['nombre']: c['valor'] for c in datos['campos_adicionales']}, {'Presión': 'Alta', 'Nota': None})

    def test_05_post_pm_reglas_del_modelo(self):
        def crear(**cambios):
            return self._crear(of='OF-API-VENDIDA', tipo_desvio_id=None, **dict(self.post_pm, **cambios))
        for cambios in (
            {'sistema_id': None, 'subsistema_id': None, 'problema_id': None, 'campos_adicionales': []},  # sin clasificar
            {'hectareas': 0},
            {'problema_id': None},                                  # ni problema ni "no listado"
            {'problema_no_listado': True},                          # las dos cosas
            {'campos_adicionales': []},                             # falta el obligatorio
            {'campos_adicionales': [{'id': self.campo_presion.id, 'valor': 'Media'}]},  # no es una opción
            {'campos_adicionales': [{'id': 999999999, 'valor': 'x'}]},                  # campo de otro subsistema
            {'subsistema_id': 999999999},
        ):
            self._assert_error(crear(**cambios), 422, 'datos_invalidos')
        self.assertFalse(self._tickets(self.vendida))
        self.assertEqual(crear(problema_id=None, problema_no_listado=True).status_code, 201)

    def test_06_datos_mal_formados(self):
        for datos in (
            {'descripcion': 5}, {'tipo_desvio_id': 'faltante'}, {'tipo_desvio_id': 999999999}, {'hectareas': 'muchas'},
            {'enviar': 'si'}, {'archivos': 'foto.png'}, {'archivos': [{'nombre': 'foto.png'}]},
            {'archivos': [dict(FOTO, tipo='text/html')]},
            {'enlace_multimedia': 'javascript:alert(1)'},
            # Campos del Staff o del sistema: no se cargan por la API
            {'estado': 'abierto'}, {'prioridad': 'critica'}, {'sap_numero_aviso': '1'}, {'responsable_id': 2},
            {'certificado_id': 1}, {'numero': 'TK-1'}, {'descripsion': 'mal escrito'},
        ):
            self._assert_error(self._crear(**datos), 422, 'datos_invalidos')
        self.assertEqual(self._tickets(self.maquina_a), self.ticket_a)

    def test_07_maquina_que_no_admite_reclamos_o_ajena(self):
        self.env['pv.maquina'].create({'tipo': 'gringa', 'of': 'OF-API-LIB', 'concesionario_id': self.concesionario_a.id})
        self._assert_error(self._crear(of='OF-API-LIB'), 422, 'datos_invalidos')  # liberada: sin certificados
        self._assert_error(self._crear(of='OF-API-B'), 404, 'no_encontrado')
        self._assert_error(self._crear(of='NO-EXISTE'), 404, 'no_encontrado')
        self.assertFalse(self._tickets(self.maquina_b) - self.ticket_b)

    # --- Idempotencia ---
    def test_10_reintento_con_la_misma_clave(self):
        primero = self._crear(idempotencia='pedido-123')
        self.assertEqual(primero.status_code, 201)
        segundo = self._crear(idempotencia='pedido-123', descripcion='otro texto')
        self.assertEqual(segundo.status_code, 200)
        self.assertEqual(segundo.json()['datos'], primero.json()['datos'])
        self.assertEqual(len(self._tickets(self.maquina_a)), 2)  # el del setUp y este
        self.assertEqual(self._crear(idempotencia='pedido-124').status_code, 201)
        self.assertEqual(self._crear().status_code, 201)  # sin clave, siempre crea

    def test_11_las_claves_no_chocan_entre_concesionarios(self):
        de_a = self._crear(idempotencia='misma').json()['datos']
        de_b = self._crear(of='OF-API-B', clave=self.clave_b, idempotencia='misma')
        self.assertEqual(de_b.status_code, 201)
        self.assertNotEqual(de_b.json()['datos']['numero'], de_a['numero'])
        self._assert_error(self._crear(idempotencia='x' * 101), 422, 'datos_invalidos')

    # --- Modificar ---
    def test_20_modifica_el_borrador(self):
        numero = self._crear(of='OF-API-VENDIDA', tipo_desvio_id=None, **self.post_pm).json()['datos']['numero']
        respuesta = self._patch(f'/reclamos/{numero}', {
            'descripcion': 'Pierde mucho aceite', 'hectareas': 400,
            'campos_adicionales': [{'id': self.campo_nota.id, 'valor': 'urgente'}]})
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        datos = respuesta.json()['datos']
        self.assertEqual((datos['descripcion'], datos['hectareas']), ('Pierde mucho aceite', 400))
        self.assertEqual({c['nombre']: c['valor'] for c in datos['campos_adicionales']}, {'Presión': 'Alta', 'Nota': 'urgente'})
        # Ni el sistema o subsistema, ni los datos del Staff
        for cambios in ({'sistema_id': self.sistema.id}, {'subsistema_id': self.subsistema.id}, {'estado': 'abierto'},
                        {'prioridad': 'baja'}, {'campos_adicionales': [{'id': self.campo_presion.id, 'valor': 'Media'}]}):
            self._assert_error(self._patch(f'/reclamos/{numero}', cambios), 422, 'datos_invalidos')
        self._assert_error(self._patch(f'/reclamos/{numero}', {'descripcion': 'x'}, self.clave_b), 404, 'no_encontrado')

    def test_21_enviado_no_se_modifica(self):
        numero = self._crear(archivos=[FOTO], enviar=True).json()['datos']['numero']
        self._assert_error(self._patch(f'/reclamos/{numero}', {'descripcion': 'cambio'}), 422, 'datos_invalidos')
        self.assertEqual(self._datos(f'/reclamos/{numero}')['descripcion'], 'Faltan bulones')

    # --- Archivos, envío y mensajes ---
    def test_30_adjunta_y_envia(self):
        numero = self._crear().json()['datos']['numero']
        self._assert_error(self._post(f'/reclamos/{numero}/enviar'), 422, 'datos_invalidos')  # sin archivos
        adjunto = self._post(f'/reclamos/{numero}/archivos', FOTO)
        self.assertEqual(adjunto.status_code, 201, adjunto.text)
        self.assertEqual(adjunto.json()['datos']['nombre'], 'foto.png')
        enviado = self._post(f'/reclamos/{numero}/enviar')
        self.assertEqual(enviado.status_code, 200, enviado.text)
        self.assertEqual(enviado.json()['datos']['estado'], 'abierto')
        self._assert_error(self._post(f'/reclamos/{numero}/enviar'), 422, 'datos_invalidos')  # ya enviado
        # Después de enviado se pueden seguir agregando archivos
        self.assertEqual(self._post(f'/reclamos/{numero}/archivos', {'nombre': 'otra.png', 'contenido': FOTO['contenido']}).status_code, 201)
        self.assertEqual(len(self._datos(f'/reclamos/{numero}')['archivos']), 2)

    def test_31_archivo_mal_formado_o_reclamo_ajeno(self):
        numero = self.ticket_a.name
        for datos in ({}, {'nombre': 'foto.png'}, {'nombre': 'foto.png', 'contenido': '!!'}, dict(FOTO, tipo='text/html')):
            self._assert_error(self._post(f'/reclamos/{numero}/archivos', datos), 422, 'datos_invalidos')
        for ruta in ('archivos', 'enviar', 'mensajes'):
            self._assert_error(self._post(f'/reclamos/{numero}/{ruta}', FOTO, self.clave_b), 404, 'no_encontrado')
        self.assertFalse(self._datos(f'/reclamos/{numero}')['archivos'])
        self.assertEqual(self.ticket_a.estado, 'borrador')

    def test_32_el_tipo_del_archivo_sale_del_nombre(self):
        html = {'nombre': 'pagina.html', 'contenido': base64.b64encode(b'<script>alert(1)</script>').decode()}
        archivo = self._post(f'/reclamos/{self.ticket_a.name}/archivos', html).json()['datos']
        descarga = self.url_open(archivo['url'], headers={'Authorization': f'Bearer {self.clave_a}'})
        self.assertIn('attachment', descarga.headers['Content-Disposition'], 'Siempre se descarga, nunca se muestra')

    def test_33_mensaje_al_staff(self):
        numero = self._crear(archivos=[FOTO], enviar=True).json()['datos']['numero']
        respuesta = self._post(f'/reclamos/{numero}/mensajes', {'texto': 'Ya llegó el repuesto <b>gracias</b>'})
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        self.assertEqual(respuesta.json()['datos']['texto'], 'Ya llegó el repuesto <b>gracias</b>')
        mensajes = self._datos(f'/reclamos/{numero}')['mensajes']
        self.assertEqual([m['texto'] for m in mensajes], ['Ya llegó el repuesto <b>gracias</b>'])
        ticket = self.env['pv.ticket'].search([('name', '=', numero)])
        self.assertIn('&lt;b&gt;', ticket.message_ids[0].body, 'El texto se guarda escapado: no es HTML')
        for datos in ({}, {'texto': ''}, {'texto': 5}, {'texto': 'x', 'otro': 1}):
            self._assert_error(self._post(f'/reclamos/{numero}/mensajes', datos), 422, 'datos_invalidos')

    def test_40_todas_piden_clave(self):
        cabeceras = {'Content-Type': 'application/json'}
        for ruta in ('/maquinas/OF-API-A/reclamos', f'/reclamos/{self.ticket_a.name}/archivos',
                     f'/reclamos/{self.ticket_a.name}/enviar', f'/reclamos/{self.ticket_a.name}/mensajes'):
            self._assert_error(self.url_open(f'{RAIZ}{ruta}', data='{}', headers=cabeceras), 401, 'no_autenticado')
        self._assert_error(self.opener.patch(self.base_url() + f'{RAIZ}/reclamos/{self.ticket_a.name}', data='{}',
                                             headers=cabeceras), 401, 'no_autenticado')
