# Part of Crucianelli Posventa Module
"""Especificación OpenAPI de la API de posventa (docs/openapi.json).

La especificación se escribe acá, en Python, y el archivo se genera: así se la puede comparar con el código. El
test tests/test_api_openapi.py falla si falta o sobra una ruta respecto de controllers/api.py, si el archivo quedó
desactualizado o si una respuesta real trae campos que la especificación no declara.

Regenerar (y luego commitear docs/openapi.json):

    ./odoo-bin shell -d <base> --no-http <<< "from odoo.addons.posventa.tools.openapi import escribir; escribir()"
"""
import inspect
import json
import re
from pathlib import Path

RAIZ = '/posventa/api/v1'
ARCHIVO = Path(__file__).resolve().parent.parent / 'docs' / 'openapi.json'

# --- Atajos para escribir esquemas ---
TEXTO = {'type': 'string'}
ENTERO = {'type': 'integer'}
NUMERO = {'type': 'number'}
SI_NO = {'type': 'boolean'}
FECHA = {'type': 'string', 'format': 'date'}
FECHA_HORA = {'type': 'string', 'format': 'date-time'}


def opcional(esquema):
    return dict(esquema, nullable=True)


def objeto(**propiedades):
    return {'type': 'object', 'properties': propiedades}


def lista(esquema):
    return {'type': 'array', 'items': esquema}


def ref(nombre):
    return {'$ref': f'#/components/schemas/{nombre}'}


def extiende(nombre, **propiedades):
    return {'allOf': [ref(nombre), objeto(**propiedades)]}


ARCHIVO_BASE64 = objeto(nombre=TEXTO, contenido=dict(TEXTO, format='byte', description='Contenido en base64.'))

ESQUEMAS = {
    'Error': objeto(error=objeto(
        codigo=dict(TEXTO, enum=['no_autenticado', 'sin_concesionario', 'sin_permiso', 'no_encontrado', 'datos_invalidos']),
        mensaje=TEXTO)),
    'Paginacion': objeto(total=ENTERO, limite=ENTERO, desde=ENTERO),
    'Concesionario': objeto(nombre=TEXTO, ciudad=opcional(TEXTO), provincia=opcional(TEXTO),
                            clave=objeto(descripcion=TEXTO, vence=FECHA_HORA)),
    'ElementoDeCatalogo': objeto(id=ENTERO, codigo=opcional(TEXTO), nombre=TEXTO),
    'CampoAdicional': objeto(id=ENTERO, nombre=TEXTO, tipo=dict(TEXTO, enum=['texto', 'numero', 'seleccion', 'booleano']),
                             obligatorio=SI_NO, opciones=lista(TEXTO)),
    'Maquina': objeto(**{
        'of': dict(TEXTO, description='Orden de Fabricación: identifica la máquina.'),
        'of_modulos': dict(lista(TEXTO), description='OF de los otros módulos, si la máquina tiene más de uno.'),
        'numero_maquina': opcional(TEXTO),
        'tipo': TEXTO, 'tipo_nombre': TEXTO,
        'estado': dict(TEXTO, enum=['pendiente', 'liberada', 'stock', 'vendida']),
        'concesionario': TEXTO, 'cliente': opcional(TEXTO), 'ciudad': opcional(TEXTO), 'provincia': opcional(TEXTO),
        'fecha_liberacion': opcional(FECHA), 'fecha_salida_fabrica': opcional(FECHA), 'garantia_vence': opcional(FECHA),
        'fecha_venta': opcional(FECHA_HORA),
        'tiene': objeto(fru=SI_NO, feu=SI_NO, cpm=SI_NO),
        'liberacion_solicitada': SI_NO,
        'traslado_pendiente': opcional(objeto(destino=TEXTO, ciudad=opcional(TEXTO), provincia=opcional(TEXTO),
                                              soy_destino=SI_NO)),
    }),
    'MaquinaDetalle': extiende(
        'Maquina',
        proximo_certificado=objeto(
            tipo=opcional(TEXTO), fecha_limite=opcional(FECHA), dias_restantes=opcional(ENTERO),
            estado=dict(TEXTO, enum=['en_termino', 'vence_hoy', 'vencido', 'cpm', 'completa'])),
        certificados=lista(ref('Certificado')),
        reclamos=lista(objeto(numero=TEXTO, estado=TEXTO, tipo=TEXTO)),
        puede=objeto(crear_reclamo=SI_NO, cargar_certificado=SI_NO, trasladar=SI_NO, solicitar_liberacion=SI_NO)),
    'Certificado': objeto(**{
        'id': ENTERO, 'tipo': dict(TEXTO, enum=['cpm', 'fru', 'feu', 'informe_servicio', 'recall']), 'of': TEXTO,
        'fecha': FECHA,
        'estado': dict(TEXTO, enum=['vigente', 'vencido', 'archivado_traslado', 'archivado_manual', 'legacy']),
        'concesionario': opcional(TEXTO), 'fecha_limite_carga': opcional(FECHA), 'dias_retraso_carga': ENTERO,
        'fecha_vencimiento': opcional(FECHA), 'observaciones': opcional(TEXTO),
        'archivo': objeto(nombre=TEXTO, url=TEXTO),
    }),
    'Reclamo': objeto(**{
        'numero': dict(TEXTO, description='Número del reclamo (TK-000123): lo identifica.'),
        'estado': dict(TEXTO, enum=['borrador', 'abierto', 'en_proceso', 'aceptado', 'rechazado', 'cerrado']),
        'tipo': dict(TEXTO, enum=['pre_pm', 'post_pm']), 'of': TEXTO, 'descripcion': opcional(TEXTO),
        'fecha_creacion': FECHA_HORA, 'responsable': opcional(TEXTO),
    }),
    'ReclamoDetalle': extiende(
        'Reclamo',
        certificado_id=opcional(ENTERO), cargado_por=opcional(TEXTO),
        tipo_desvio=opcional(ref('ElementoDeCatalogo')), sistema=opcional(ref('ElementoDeCatalogo')),
        subsistema=opcional(ref('ElementoDeCatalogo')), problema=opcional(ref('ElementoDeCatalogo')),
        problema_no_listado=SI_NO,
        campos_adicionales=lista(objeto(id=ENTERO, nombre=TEXTO, valor=opcional(TEXTO))),
        acciones_realizadas=opcional(TEXTO), ubicacion_actual=opcional(TEXTO), hectareas=NUMERO,
        en_garantia_al_reclamar=SI_NO, cargado_con_plazo_vencido=SI_NO, dias_atraso_carga=ENTERO,
        motivos_rechazo=lista(TEXTO), garantia_aceptada=opcional(SI_NO), motivos_sin_cobertura=lista(TEXTO),
        solucion_aplicada=opcional(TEXTO), cerrado_por_liberacion=SI_NO, enlace_multimedia=opcional(TEXTO),
        sap=dict(objeto(aviso=opcional(TEXTO), orden=opcional(TEXTO), pedido=opcional(TEXTO)),
                 description='Números de SAP que carga el Staff: los mismos que el portal muestra en el reclamo.'),
        archivos=lista(ref('Archivo')), archivos_pesados=lista(ref('ArchivoPesado')),
        medidas=lista(objeto(titulo=TEXTO, tipo=TEXTO, estado=TEXTO, fecha_vencimiento=opcional(FECHA),
                             fecha_creacion=opcional(FECHA_HORA), fecha_completada=opcional(FECHA_HORA))),
        mensajes=lista(ref('Mensaje'))),
    'Archivo': objeto(id=ENTERO, nombre=TEXTO, tipo=TEXTO, bytes=ENTERO, url=TEXTO),
    'ArchivoPesado': objeto(id=ENTERO, nombre=TEXTO, bytes=ENTERO,
                            estado=dict(TEXTO, enum=['procesando', 'disponible', 'error']), url=opcional(TEXTO)),
    'Mensaje': objeto(fecha=FECHA_HORA, autor=opcional(TEXTO), texto=TEXTO),
    'ReclamoNuevo': dict(objeto(
        descripcion=TEXTO, acciones_realizadas=TEXTO,
        ubicacion_actual=dict(TEXTO, description='Post-PM.'),
        enlace_multimedia=dict(TEXTO, format='uri', description='Dirección web (https://...) con fotos o videos.'),
        tipo_desvio_id=dict(ENTERO, description='Pre-PM. Id de tipos_desvio en /catalogos.'),
        sistema_id=dict(ENTERO, description='Post-PM, obligatorio. Id de /catalogos.'),
        subsistema_id=dict(ENTERO, description='Post-PM, obligatorio. Id de /catalogos.'),
        problema_id=dict(ENTERO, description='Post-PM: este o problema_no_listado, no los dos.'),
        problema_no_listado=dict(SI_NO, description='Post-PM: true si el problema no está en el catálogo.'),
        hectareas=dict(NUMERO, description='Post-PM, mayor que 0.'),
        campos_adicionales=dict(lista(objeto(id=ENTERO, valor=TEXTO)),
                                description='Los que pide el subsistema (están en /catalogos).'),
        archivos=dict(lista(ARCHIVO_BASE64), description='Fotos o PDF, hasta 20 MB cada uno.'),
        enviar=dict(SI_NO, description='true para crearlo y enviarlo en el mismo pedido.')),
        example={'descripcion': 'Faltan los bulones de la tolva', 'tipo_desvio_id': 2,
                 'archivos': [{'nombre': 'tolva.jpg', 'contenido': '<base64>'}], 'enviar': True}),
    'ReclamoCambios': dict(objeto(
        descripcion=TEXTO, acciones_realizadas=TEXTO, ubicacion_actual=TEXTO,
        enlace_multimedia=dict(TEXTO, format='uri'), tipo_desvio_id=ENTERO, problema_id=ENTERO,
        problema_no_listado=SI_NO, hectareas=NUMERO, campos_adicionales=lista(objeto(id=ENTERO, valor=TEXTO))),
        example={'descripcion': 'Faltan los bulones de la tolva y una chaveta'}),
}

# --- Atajos para escribir operaciones ---
PARAMETROS = {
    'of': {'name': 'of', 'in': 'path', 'required': True, 'schema': TEXTO,
           'description': 'Orden de Fabricación, de cualquiera de los módulos de la máquina.'},
    'numero': {'name': 'numero', 'in': 'path', 'required': True, 'schema': TEXTO, 'description': 'Número del reclamo.'},
    'certificado_id': {'name': 'certificado_id', 'in': 'path', 'required': True, 'schema': ENTERO},
    'archivo_id': {'name': 'archivo_id', 'in': 'path', 'required': True, 'schema': ENTERO},
    'accion': {'name': 'accion', 'in': 'path', 'required': True,
               'schema': dict(TEXTO, enum=['aceptar', 'rechazar', 'cancelar'])},
}
PAGINA = [
    {'name': 'limite', 'in': 'query', 'schema': dict(ENTERO, minimum=1, maximum=200, default=50)},
    {'name': 'desde', 'in': 'query', 'schema': dict(ENTERO, minimum=0, maximum=10 ** 9, default=0)},
]


def filtro(nombre, descripcion=None):
    return dict({'name': nombre, 'in': 'query', 'schema': TEXTO}, **({'description': descripcion} if descripcion else {}))


def consulta(nombre, esquema, descripcion):
    return {'name': nombre, 'in': 'query', 'required': True, 'schema': esquema, 'description': descripcion}


def datos(esquema, descripcion='Correcto.'):
    return {'description': descripcion, 'content': {'application/json': {'schema': objeto(datos=esquema)}}}


def pagina(esquema):
    return {'description': 'Correcto.', 'content': {'application/json': {
        'schema': objeto(datos=lista(esquema), paginacion=ref('Paginacion'))}}}


def cuerpo(esquema, tipo='application/json'):
    return {'required': True, 'content': {tipo: {'schema': esquema}}}


DESCARGA = {'description': 'El archivo.', 'content': {'application/octet-stream': {'schema': dict(TEXTO, format='binary')}}}

# ruta → método → operación. `respuestas` lleva solo las correctas: los errores comunes se agregan al generar.
RUTAS = {
    '/concesionario': {'get': dict(
        resumen='Concesionario de la clave y vencimiento de la clave. Sirve para probar la conexión.',
        respuestas={200: datos(ref('Concesionario'))})},
    '/maquinas': {'get': dict(
        resumen='Máquinas del concesionario y las que le proponen trasladar.',
        parametros=[filtro('estado'), filtro('buscar', 'OF, número de máquina o nombre del cliente.')] + PAGINA,
        respuestas={200: pagina(ref('Maquina'))})},
    '/maquinas/{of}': {'get': dict(
        resumen='Una máquina, con su próximo certificado, sus certificados, sus reclamos y qué se puede hacer con ella.',
        respuestas={200: datos(ref('MaquinaDetalle'))})},
    '/maquinas/{of}/certificados': {'post': dict(
        resumen='Carga un certificado de la máquina (orden FRU → FEU → CPM).',
        cuerpo=cuerpo(dict(
            objeto(tipo=dict(TEXTO, description='fru, feu, cpm…'), fecha=dict(FECHA, description='Hoy, si no viene.'),
                   observaciones=TEXTO, archivo=dict(ARCHIVO_BASE64, description='PDF, JPG o PNG, hasta 20 MB.')),
            example={'tipo': 'fru', 'fecha': '2026-01-31', 'archivo': {'nombre': 'fru.pdf', 'contenido': '<base64>'}})),
        respuestas={201: datos(ref('Certificado'), 'Certificado cargado.')})},
    '/maquinas/{of}/reclamos': {'post': dict(
        resumen='Crea un reclamo de la máquina, en borrador o ya enviado. Es una sola operación.',
        parametros=[{'name': 'Idempotency-Key', 'in': 'header', 'schema': dict(TEXTO, maxLength=100),
                     'description': 'Un valor propio de cada reclamo: un reintento con el mismo valor no crea otro.'}],
        cuerpo=cuerpo(ref('ReclamoNuevo')),
        respuestas={201: datos(ref('ReclamoDetalle'), 'Reclamo creado.'),
                    200: datos(ref('ReclamoDetalle'), 'Ya existía un reclamo con esa clave de idempotencia.')})},
    '/maquinas/{of}/traslado': {'post': dict(
        resumen='Propone trasladar la máquina (en STOCK) a otro concesionario.',
        cuerpo=cuerpo(objeto(concesionario_id=ENTERO, provincia_id=ENTERO, ciudad=TEXTO)),
        respuestas={200: datos(ref('MaquinaDetalle'))})},
    '/maquinas/{of}/traslado/{accion}': {'post': dict(
        resumen='Acepta o rechaza (el destino) o cancela (el dueño) un traslado pendiente.',
        respuestas={200: datos({'oneOf': [ref('MaquinaDetalle'), objeto(of=TEXTO, traslado=TEXTO)]})})},
    '/maquinas/{of}/liberacion': {'post': dict(
        resumen='Pide liberar la máquina. La aprueba el Administrador de Posventa.',
        cuerpo=cuerpo(objeto(motivo=TEXTO)),
        respuestas={200: datos(ref('MaquinaDetalle'))})},
    '/certificados': {'get': dict(
        resumen='Certificados que cargó el concesionario y los de sus máquinas.',
        parametros=[filtro('tipo'), filtro('estado'), filtro('of')] + PAGINA,
        respuestas={200: pagina(ref('Certificado'))})},
    '/certificados/{certificado_id}': {'get': dict(
        resumen='Un certificado.', respuestas={200: datos(ref('Certificado'))})},
    '/certificados/{certificado_id}/archivo': {'get': dict(
        resumen='Descarga el archivo del certificado.', respuestas={200: DESCARGA})},
    '/reclamos': {'get': dict(
        resumen='Reclamos del concesionario.',
        parametros=[filtro('estado'), filtro('tipo'), filtro('of'), filtro('buscar', 'Número o descripción.')] + PAGINA,
        respuestas={200: pagina(ref('Reclamo'))})},
    '/reclamos/{numero}': {
        'get': dict(resumen='Un reclamo, con clasificación, medidas, archivos y mensajes con el Staff.',
                    respuestas={200: datos(ref('ReclamoDetalle'))}),
        'patch': dict(resumen='Modifica un reclamo en borrador: cambian solo los campos que vienen.',
                      cuerpo=cuerpo(ref('ReclamoCambios')), respuestas={200: datos(ref('ReclamoDetalle'))})},
    '/reclamos/{numero}/archivos': {'post': dict(
        resumen='Agrega un archivo liviano al reclamo.', cuerpo=cuerpo(ARCHIVO_BASE64),
        respuestas={201: datos(ref('Archivo'), 'Archivo agregado.')})},
    '/reclamos/{numero}/archivos/{archivo_id}': {'get': dict(
        resumen='Descarga un archivo del reclamo.', respuestas={200: DESCARGA})},
    '/reclamos/{numero}/archivos_pesados': {'post': dict(
        resumen='Recibe un fragmento de un archivo pesado. Con el último se arma el archivo.',
        parametros=[
            consulta('subida', dict(TEXTO, pattern='^[A-Za-z0-9_-]{8,64}$'), 'Identificador del archivo, el mismo en todos sus fragmentos.'),
            consulta('nombre', TEXTO, 'Nombre del archivo.'),
            consulta('fragmento', ENTERO, 'Número de fragmento, desde 0.'),
            consulta('fragmentos', ENTERO, 'Cantidad total de fragmentos.'),
            consulta('bytes', ENTERO, 'Tamaño total del archivo.')],
        cuerpo=cuerpo(dict(TEXTO, format='binary'), 'application/octet-stream'),
        respuestas={
            200: datos(objeto(estado=dict(TEXTO, enum=['fragmento_recibido']), fragmento=ENTERO, fragmentos=ENTERO),
                       'Fragmento recibido.'),
            201: datos(objeto(estado=dict(TEXTO, enum=['completo']), almacenamiento=dict(TEXTO, enum=['drive', 'odoo']),
                              archivo={'oneOf': [ref('ArchivoPesado'), ref('Archivo')]}), 'Archivo completo.')})},
    '/reclamos/{numero}/enviar': {'post': dict(
        resumen='Envía el borrador al Staff. Necesita al menos un archivo o el enlace de multimedia.',
        respuestas={200: datos(ref('ReclamoDetalle'))})},
    '/reclamos/{numero}/mensajes': {'post': dict(
        resumen='Deja un mensaje para el Staff.', cuerpo=cuerpo(objeto(texto=TEXTO)),
        respuestas={201: datos(ref('Mensaje'), 'Mensaje enviado.')})},
    '/catalogos': {'get': dict(
        resumen='Catálogos para clasificar un reclamo y valores posibles de estados y tipos.',
        respuestas={200: datos(objeto(
            sistemas=lista(extiende('ElementoDeCatalogo', subsistemas=lista(extiende(
                'ElementoDeCatalogo', ayuda_descripcion=opcional(TEXTO), problemas=lista(ref('ElementoDeCatalogo')),
                campos_adicionales=lista(ref('CampoAdicional')))))),
            tipos_desvio=lista(ref('ElementoDeCatalogo')),
            **{nombre: dict(objeto(), additionalProperties=TEXTO, description='valor → nombre')
               for nombre in ('tipos_maquina', 'estados_maquina', 'tipos_certificado', 'estados_certificado',
                              'tipos_reclamo', 'estados_reclamo')}))})},
    '/concesionarios': {'get': dict(
        resumen='Concesionarios de la red, para elegir el destino de un traslado.',
        respuestas={200: datos(lista(objeto(id=ENTERO, nombre=TEXTO, propio=SI_NO)))})},
    '/provincias': {'get': dict(
        resumen='Provincias de Argentina.',
        respuestas={200: datos(lista(objeto(id=ENTERO, codigo=TEXTO, nombre=TEXTO)))})},
    '/limites': {'get': dict(
        resumen='Tamaños máximos de archivo común, fragmento y archivo pesado, y dónde se guardan.',
        respuestas={200: datos(objeto(archivo_bytes=ENTERO, fragmento_bytes=ENTERO, archivo_pesado_bytes=ENTERO,
                                      almacenamiento=dict(TEXTO, enum=['drive', 'odoo'])))})},
}


GRUPOS = ['General', 'Máquinas', 'Certificados', 'Reclamos', 'Traslados y liberación']


def grupo(ruta):
    """Sección de la documentación en la que va una ruta."""
    if 'traslado' in ruta or 'liberacion' in ruta:
        return 'Traslados y liberación'
    if 'reclamos' in ruta:
        return 'Reclamos'
    if 'certificados' in ruta:
        return 'Certificados'
    return 'Máquinas' if ruta.startswith('/maquinas') else 'General'


def _error(descripcion):
    return {'description': descripcion, 'content': {'application/json': {'schema': ref('Error')}}}


def _operacion(ruta, metodo, definicion):
    respuestas = {str(estado): respuesta for estado, respuesta in definicion['respuestas'].items()}
    respuestas['401'] = _error('Falta la clave, o es inválida, venció o fue revocada.')
    respuestas['403'] = _error('La clave no puede hacer esta operación.')
    if '{' in ruta:
        respuestas['404'] = _error('No existe o es de otro concesionario.')
    if metodo != 'get' or definicion.get('parametros'):
        respuestas['422'] = _error('Un parámetro o un dato no pasa una validación.')
    operacion = {'summary': definicion['resumen'], 'tags': [grupo(ruta)], 'responses': dict(sorted(respuestas.items()))}
    parametros = [PARAMETROS[nombre] for nombre in re.findall(r'{(\w+)}', ruta)] + definicion.get('parametros', [])
    if parametros:
        operacion['parameters'] = parametros
    if 'cuerpo' in definicion:
        operacion['requestBody'] = definicion['cuerpo']
    return operacion


def generar():
    """Documento OpenAPI 3.0 como dict."""
    return {
        'openapi': '3.0.3',
        'info': {
            'title': 'API de Posventa Crucianelli',
            'version': '1',
            'description': 'API para que el sistema de un concesionario consulte y cargue máquinas, certificados y '
                           'reclamos de posventa. Guía paso a paso: '
                           'https://github.com/ffunes-cru/posventa/blob/master/docs/api.md',
        },
        'tags': [{'name': nombre} for nombre in GRUPOS],
        'servers': [{'url': RAIZ, 'description': 'Relativa al servidor de Odoo (producción o staging).'}],
        'security': [{'clave': []}],
        'components': {
            'securitySchemes': {'clave': {
                'type': 'http', 'scheme': 'bearer',
                'description': 'Clave de API que genera el Administrador de Posventa para el concesionario.'}},
            'schemas': ESQUEMAS,
        },
        'paths': {ruta: {metodo: _operacion(ruta, metodo, definicion) for metodo, definicion in metodos.items()}
                  for ruta, metodos in RUTAS.items()},
    }


def texto():
    return json.dumps(generar(), ensure_ascii=False, indent=2) + '\n'


def escribir():
    ARCHIVO.write_text(texto(), encoding='utf-8')
    return ARCHIVO


def rutas_del_codigo():
    """Rutas y métodos que publica controllers/api.py, con el formato de OpenAPI: {(ruta, método)}."""
    from ..controllers.api import PosventaApi  # noqa: PLC0415 (el controlador necesita el registro de Odoo cargado)
    encontradas = set()
    for _nombre, funcion in inspect.getmembers(PosventaApi, inspect.isfunction):
        routing = getattr(funcion, 'original_routing', None)
        for ruta in (routing or {}).get('routes', []):
            ruta_openapi = re.sub(r'<(?:\w+:)?(\w+)>', r'{\1}', ruta.removeprefix(RAIZ))
            encontradas |= {(ruta_openapi, metodo.lower()) for metodo in routing['methods']}
    return encontradas


def propiedades(nombre):
    """Nombres de las propiedades de un esquema, siguiendo sus `allOf`."""
    esquema = ESQUEMAS[nombre]
    nombres = set(esquema.get('properties', {}))
    for parte in esquema.get('allOf', []):
        nombres |= propiedades(parte['$ref'].rsplit('/', 1)[1]) if '$ref' in parte else set(parte['properties'])
    return nombres
