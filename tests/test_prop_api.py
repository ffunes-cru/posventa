# Part of Crucianelli Posventa Module
"""Pruebas basadas en propiedades (Hypothesis) de la API para los concesionarios (/posventa/api/v1).

Hypothesis arma secuencias al azar de pedidos HTTP con tres claves (dos del concesionario A y una del B) sobre
máquinas y reclamos de los dos, con parámetros y cuerpos que a veces son inválidos o traen campos que la API no
admite, e intercala operaciones del Staff (tomar, aceptar, notas internas con adjuntos, datos internos de SAP y
prioridad). Después de cada paso verifica:

- Forma: toda respuesta es JSON con `datos` o `error`, con un estado de los documentados (200, 201, 401, 403, 404,
  422). Nunca un error de servidor ni HTML.
- Aislamiento: cada clave lista exactamente los reclamos de su concesionario; lo de otro responde 404.
- Datos del Staff: ningún valor interno (notas SAP, prioridad, adjuntos de notas internas) aparece en una respuesta.
- Congelado: lo que cargó el concesionario no cambia después de enviar el reclamo.
- Idempotencia: repetir un alta con la misma `Idempotency-Key` devuelve el mismo reclamo y no crea otro.
- Paginación: las páginas de una lista cubren el total sin repetir.

Como test_propiedades.py: sin Hypothesis se saltea; `POSVENTA_EXIGIR_HYPOTHESIS=1` lo exige y
`POSVENTA_HYPOTHESIS_EJEMPLOS` cambia la cantidad de secuencias.
"""
import logging
import os
import unittest
from collections import Counter
from itertools import count

from odoo.tests import tagged

from .test_api_lectura import ApiCase

try:
    from hypothesis import HealthCheck, settings, strategies as st
    from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, multiple, rule, \
        run_state_machine_as_test
except ImportError:
    st = None

_logger = logging.getLogger(__name__)

## Estados que documenta la API (docs/api.md).
ESTADOS_HTTP = {200, 201, 401, 403, 404, 422}
## Valores internos del Staff que ninguna respuesta puede traer.
SECRETOS = ('SECRETO-SAP-', 'NOTA-INTERNA-', 'interno-')

if st:
    CLAVE = st.sampled_from(['A', 'A', 'A2', 'B'])
    ## Quién opera sobre un reclamo: casi siempre una clave de su dueño, a veces la del otro concesionario. Con claves
    ## al azar casi nunca se edita o envía un borrador propio y los invariantes se cumplirían sin probar nada.
    QUIEN = st.sampled_from(['dueño', 'dueño', 'dueño', 'otro'])
    ## Parámetros de lista: válidos, en el borde y basura.
    NUMERO_RARO = st.sampled_from(['0', '1', '7', '200', '201', '-1', '10' * 12, 'abc', '1.5', '', '%00'])
    ## Campos que el alta no admite, o que son del Staff.
    CAMPO_AJENO = st.sampled_from([None, None, None, 'concesionario_id', 'prioridad', 'numero', 'estado', 'xyz'])


def st_azar_a(numero):
    """Una de las dos claves de A, fija para cada reclamo (alterna según el número)."""
    return 'A2' if sum(map(ord, numero)) % 2 else 'A'


def _maquina_de_estados(caso, estadisticas):
    env = caso.env
    claves = {'A': caso.clave_a, 'A2': caso.clave_a2, 'B': caso.clave_b}
    concesionario = {'A': caso.concesionario_a, 'A2': caso.concesionario_a, 'B': caso.concesionario_b}
    ofs = ['OF-API-A', 'OF-PROP-A2', 'OF-API-B']
    secreto = count(1)

    class Api(RuleBasedStateMachine):
        reclamos = Bundle('reclamos')

        def __init__(self):
            super().__init__()
            self.punto = env.cr.savepoint()
            self.congelados = {}  # número → datos cargados por el concesionario al enviar
            self.idempotentes = {}  # (clave, Idempotency-Key) → número

        def teardown(self):
            self.punto.close(rollback=True)
            env.invalidate_all()

        def _respuesta(self, nombre, respuesta):
            """Controla la forma de toda respuesta y que no traiga datos del Staff. @return (estado, json)."""
            estadisticas[f'{nombre}: {respuesta.status_code}'] += 1
            assert respuesta.status_code in ESTADOS_HTTP, f'{nombre}: estado {respuesta.status_code}: {respuesta.text[:300]}'
            assert respuesta.headers.get('Content-Type', '').startswith('application/json'), \
                f'{nombre}: no es JSON: {respuesta.text[:300]}'
            cuerpo = respuesta.json()
            assert ('datos' in cuerpo) != ('error' in cuerpo), f'{nombre}: {cuerpo}'
            if 'error' in cuerpo:
                assert respuesta.status_code >= 400 and {'codigo', 'mensaje'} <= set(cuerpo['error'])
            for valor in SECRETOS:
                assert valor not in respuesta.text, f'{nombre}: la respuesta trae un dato del Staff ({valor})'
            env.invalidate_all()
            return respuesta.status_code, cuerpo

        def _ticket(self, numero):
            return env['pv.ticket'].search([('name', '=', numero)], limit=1)

        def _clave(self, numero, quien):
            """@return Clave (A, A2 o B) del dueño del reclamo o del otro concesionario."""
            del_dueno = 'B' if self._ticket(numero).concesionario_id == concesionario['B'] else 'A'
            if quien == 'otro':
                return 'A' if del_dueno == 'B' else 'B'
            return del_dueno if del_dueno == 'B' else st_azar_a(numero)

        # --- Reclamos ---

        @rule(target=reclamos, clave=CLAVE, of=st.sampled_from(ofs), enviar=st.booleans(), con_enlace=st.booleans(),
              idempotencia=st.sampled_from([None, None, 'k1', 'k2']), ajeno=CAMPO_AJENO)
        def crear(self, clave, of, enviar, con_enlace, idempotencia, ajeno):
            datos = {'descripcion': f'Reclamo {clave}', 'tipo_desvio_id': caso.desvio_faltante.id, 'enviar': enviar}
            if con_enlace:
                datos['enlace_multimedia'] = 'https://drive.google.com/prueba'
            if ajeno:
                datos[ajeno] = concesionario['B'].id if ajeno == 'concesionario_id' else 'TK-0000001'
            antes = env['pv.ticket'].search_count([])
            estado, cuerpo = self._respuesta('crear', caso._post(
                f'/maquinas/{of}/reclamos', datos, claves[clave],
                {'Idempotency-Key': idempotencia} if idempotencia else None))
            if estado not in (200, 201):
                assert env['pv.ticket'].search_count([]) == antes, 'un alta rechazada dejó un reclamo'
                return multiple()
            assert not ajeno, f'se aceptó el campo {ajeno}'
            numero = cuerpo['datos']['numero']
            ticket = self._ticket(numero)
            assert ticket.concesionario_id == concesionario[clave], 'el reclamo quedó en otro concesionario'
            if idempotencia:
                previo = self.idempotentes.setdefault((clave, idempotencia), numero)
                assert previo == numero, f'la misma Idempotency-Key dio {previo} y {numero}'
                if estado == 200:
                    assert env['pv.ticket'].search_count([]) == antes, 'repetir el alta creó otro reclamo'
            if enviar:
                self._congelar(ticket)
            return numero

        def _congelar(self, ticket):
            self.congelados.setdefault(ticket.name, (ticket.descripcion, ticket.acciones_realizadas,
                                                     ticket.desvio_tipo_id.id, ticket.maquina_id.id))

        @rule(numero=reclamos, quien=QUIEN, campo=st.sampled_from(
            ['descripcion', 'descripcion', 'acciones_realizadas', 'tipo_desvio_id', 'concesionario_id', 'prioridad',
             'estado']))
        def editar(self, numero, quien, campo):
            clave = self._clave(numero, quien)
            valor = {'descripcion': 'Cambiada', 'acciones_realizadas': 'Otra', 'tipo_desvio_id': caso.desvio_rotura.id,
                     'concesionario_id': concesionario['B'].id, 'prioridad': 'critica', 'estado': 'cerrado'}[campo]
            estado, _ = self._respuesta('editar', caso._patch(f'/reclamos/{numero}', {campo: valor}, claves[clave]))
            if estado == 200:
                assert campo in ('descripcion', 'acciones_realizadas', 'tipo_desvio_id'), f'se aceptó {campo}'

        @rule(numero=reclamos, quien=QUIEN)
        def enviar(self, numero, quien):
            clave = self._clave(numero, quien)
            estado, _ = self._respuesta('enviar', caso._post(f'/reclamos/{numero}/enviar', {}, claves[clave]))
            if estado == 200:
                self._congelar(self._ticket(numero))

        @rule(numero=reclamos, quien=QUIEN, texto=st.sampled_from(['Hola', '', '<b>x</b>', 'ñ' * 50]))
        def mensaje(self, numero, quien, texto):
            clave = self._clave(numero, quien)
            self._respuesta('mensaje', caso._post(f'/reclamos/{numero}/mensajes', {'texto': texto}, claves[clave]))

        @rule(numero=reclamos, quien=QUIEN)
        def ver(self, numero, quien):
            clave = self._clave(numero, quien)
            estado, _ = self._respuesta('ver', caso._get(f'/reclamos/{numero}', claves[clave]))
            ticket = self._ticket(numero)
            assert (estado == 200) == (ticket.concesionario_id == concesionario[clave]), \
                f'{clave} ve el reclamo {numero} de {ticket.concesionario_id.name}' if estado == 200 \
                else f'{clave} no ve su reclamo {numero}'

        @rule(clave=CLAVE, limite=NUMERO_RARO, desde=NUMERO_RARO, buscar=st.sampled_from([None, 'TK', 'Reclamo', "'"]))
        def listar(self, clave, limite, desde, buscar):
            parametros = {'limite': limite, 'desde': desde}
            if buscar:
                parametros['buscar'] = buscar
            self._respuesta('listar', caso._get('/reclamos', claves[clave], **parametros))

        # --- Staff ---

        @rule(numero=reclamos)
        def staff_tomar(self, numero):
            self._staff(numero, 'tomar')

        @rule(numero=reclamos)
        def staff_aceptar(self, numero):
            self._staff(numero, 'aceptar')

        @rule(numero=reclamos)
        def staff_nota(self, numero):
            self._staff(numero, 'nota')

        @rule(numero=reclamos)
        def staff_sap(self, numero):
            self._staff(numero, 'sap')

        def _staff(self, numero, accion):
            ticket = self._ticket(numero).with_user(caso.user_staff)
            n = next(secreto)
            try:
                with env.cr.savepoint():
                    if accion == 'tomar':
                        ticket.action_tomar_ticket()
                    elif accion == 'aceptar':
                        ticket.action_aceptar_ticket()
                    elif accion == 'nota':
                        ticket.message_post(body=f'NOTA-INTERNA-{n}', subtype_xmlid='mail.mt_note',
                                            attachments=[(f'interno-{n}.pdf', b'interno')])
                    else:
                        ticket.write({'sap_notas': f'SECRETO-SAP-{n}', 'prioridad': 'critica'})
                estadisticas[f'staff {accion}: hecha'] += 1
            except Exception as error:  # noqa: BLE001 - UserError por el estado: el Staff no puede en ese estado
                from odoo.exceptions import UserError
                assert isinstance(error, UserError), error
                estadisticas[f'staff {accion}: rechazada'] += 1
            env.invalidate_all()

        # --- Invariantes ---

        @invariant()
        def cada_clave_ve_lo_suyo(self):
            for clave in ('A', 'B'):
                vistos, desde, total = [], 0, None
                while total is None or desde < total:
                    estado, cuerpo = self._respuesta('listar todo', caso._get(
                        '/reclamos', claves[clave], limite=7, desde=desde))
                    assert estado == 200
                    total = cuerpo['paginacion']['total']
                    vistos += [r['numero'] for r in cuerpo['datos']]
                    desde += 7
                    if not cuerpo['datos']:
                        break
                assert len(vistos) == len(set(vistos)) == total, f'{clave}: páginas con repetidos o huecos'
                esperados = env['pv.ticket'].search([('concesionario_id', '=', concesionario[clave].id)]).mapped('name')
                assert set(vistos) == set(esperados), f'{clave} no ve exactamente sus reclamos'

        @invariant()
        def lo_enviado_no_cambia(self):
            for numero, datos in self.congelados.items():
                ticket = self._ticket(numero)
                actual = (ticket.descripcion, ticket.acciones_realizadas, ticket.desvio_tipo_id.id, ticket.maquina_id.id)
                assert actual == datos, f'{numero} cambió después de enviado: {datos} → {actual}'

    return Api


@tagged('post_install', '-at_install')
@unittest.skipUnless(st or os.environ.get('POSVENTA_EXIGIR_HYPOTHESIS'), 'Hypothesis no está instalado')
class TestPropiedadesApi(ApiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clave_a2 = cls.env['pv.api.clave'].with_user(cls.user_admin)._generar(
            cls.concesionario_a, cls.user_concesionario_a, 'Otro sistema de A', 90)
        cls._crear_maquina('OF-PROP-A2', cls.concesionario_a)

    def test_api_en_secuencias_al_azar(self):
        self.assertIsNotNone(st, 'POSVENTA_EXIGIR_HYPOTHESIS está activo y Hypothesis no está instalado')
        estadisticas = Counter()
        run_state_machine_as_test(_maquina_de_estados(self, estadisticas), settings=settings(
            max_examples=int(os.environ.get('POSVENTA_HYPOTHESIS_EJEMPLOS', 60)),
            stateful_step_count=25,
            derandomize=not os.environ.get('POSVENTA_HYPOTHESIS_AL_AZAR'),
            deadline=None, database=None, suppress_health_check=list(HealthCheck)))
        _logger.info('API, pedidos explorados:\n%s',
                     '\n'.join(f'  {n:6} {clave}' for clave, n in sorted(estadisticas.items())))
        for nombre in ('crear: 201', 'crear: 422', 'crear: 404', 'editar: 200', 'editar: 422', 'enviar: 200',
                       'ver: 200', 'ver: 404', 'listar: 200', 'listar: 422', 'mensaje: 201'):
            self.assertTrue(estadisticas[nombre], f'nunca pasó: {nombre}')
        self.assertTrue(estadisticas['staff nota: hecha'] and estadisticas['staff sap: hecha'])
