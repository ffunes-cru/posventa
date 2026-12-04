# Part of Crucianelli Posventa Module
"""Arma la página de documentación de una API a partir de su especificación OpenAPI.

No sabe nada de posventa: recibe el documento OpenAPI (un dict) y devuelve los datos que muestra la plantilla
`posventa.api_doc` (rutas agrupadas, campos, respuestas, ejemplos de curl y esquemas). Otro módulo con su propia
especificación puede usar las mismas funciones.
"""
import json
import re

PROFUNDIDAD_MAXIMA = 4
UBICACION = {'path': 'en la ruta', 'query': 'en la dirección (?…)', 'header': 'encabezado'}


def _nombre_ref(esquema):
    return esquema['$ref'].rsplit('/', 1)[1] if '$ref' in esquema else None


def _resolver(esquema, documento):
    """Esquema con sus `$ref` y `allOf` resueltos en un solo objeto con `properties`."""
    if '$ref' in esquema:
        return _resolver(documento['components']['schemas'][_nombre_ref(esquema)], documento)
    if 'allOf' in esquema:
        propiedades = {}
        for parte in esquema['allOf']:
            propiedades.update(_resolver(parte, documento).get('properties', {}))
        return {'type': 'object', 'properties': propiedades}
    return esquema


def describir(esquema):
    """Tipo de un esquema en palabras. Devuelve (texto, nombre del esquema al que enlazar o None)."""
    nulo = ' o null' if esquema.get('nullable') else ''
    if '$ref' in esquema:
        return _nombre_ref(esquema) + nulo, _nombre_ref(esquema)
    if 'allOf' in esquema:
        base = next((_nombre_ref(p) for p in esquema['allOf'] if '$ref' in p), None)
        return (f'{base} con más campos' if base else 'objeto') + nulo, base
    if 'oneOf' in esquema:
        partes = [describir(p) for p in esquema['oneOf']]
        return ' o '.join(texto for texto, _ref in partes) + nulo, partes[0][1]
    tipo = esquema.get('type')
    if tipo == 'array':
        texto, ref = describir(esquema.get('items', {}))
        return f'lista de {texto}' + nulo, ref
    if tipo == 'object':
        return ('objeto valor → nombre' if esquema.get('additionalProperties') else 'objeto') + nulo, None
    if 'enum' in esquema:
        return 'uno de: ' + ', '.join(str(v) for v in esquema['enum']) + nulo, None
    formato = {'date': 'fecha (AAAA-MM-DD)', 'date-time': 'fecha y hora (ISO 8601, UTC)', 'byte': 'texto en base64',
               'binary': 'bytes', 'uri': 'dirección web'}.get(esquema.get('format'))
    basico = {'string': 'texto', 'integer': 'entero', 'number': 'número', 'boolean': 'true / false'}.get(tipo, 'cualquiera')
    return (formato or basico) + nulo, None


def campos(esquema, documento, prefijo='', profundidad=0):
    """Campos de un objeto, con los de sus objetos y listas internas (`tiene.fru`, `archivos[].nombre`)."""
    filas = []
    for nombre, propiedad in _resolver(esquema, documento).get('properties', {}).items():
        texto, ref = describir(propiedad)
        filas.append({'nombre': prefijo + nombre, 'tipo': texto, 'ref': ref,
                      'descripcion': propiedad.get('description', '')})
        interno, sufijo = propiedad, '.'
        if propiedad.get('type') == 'array':
            interno, sufijo = propiedad.get('items', {}), '[].'
        # Los esquemas con nombre se enlazan; solo se abren acá los objetos escritos en el lugar
        if '$ref' not in interno and interno.get('properties') and profundidad < PROFUNDIDAD_MAXIMA:
            filas += campos(interno, documento, prefijo + nombre + sufijo, profundidad + 1)
    return filas


def ejemplo(esquema, documento, profundidad=0):
    """Valor de ejemplo para un esquema: sirve para el cuerpo de los pedidos."""
    if profundidad > PROFUNDIDAD_MAXIMA:
        return None
    if '$ref' in esquema or 'allOf' in esquema:
        esquema = _resolver(esquema, documento)
    if 'example' in esquema:
        return esquema['example']
    if 'oneOf' in esquema:
        return ejemplo(esquema['oneOf'][0], documento, profundidad + 1)
    tipo = esquema.get('type')
    if tipo == 'object':
        return {nombre: ejemplo(propiedad, documento, profundidad + 1)
                for nombre, propiedad in esquema.get('properties', {}).items()}
    if tipo == 'array':
        return [ejemplo(esquema.get('items', {}), documento, profundidad + 1)]
    if 'enum' in esquema:
        return esquema['enum'][0]
    por_formato = {'date': '2026-01-31', 'date-time': '2026-01-31T14:30:00Z', 'byte': '<base64>',
                   'uri': 'https://ejemplo.com/fotos'}
    por_tipo = {'string': 'texto', 'integer': 1, 'number': 1.5, 'boolean': True}
    return por_formato.get(esquema.get('format'), por_tipo.get(tipo))


def _curl(metodo, ruta, operacion, documento, base):
    direccion = base + re.sub(r'{(\w+)}', r'<\1>', ruta)
    consulta = [f"{p['name']}=<{p['name']}>" for p in operacion.get('parameters', [])
                if p['in'] == 'query' and p.get('required')]
    if consulta:
        direccion += '?' + '&'.join(consulta)
    lineas = [f'curl {"" if metodo == "get" else f"-X {metodo.upper()} "}"{direccion}"', '-H "Authorization: Bearer <clave>"']
    lineas += [f'-H "{p["name"]}: <{p["name"]}>"' for p in operacion.get('parameters', []) if p['in'] == 'header']
    for tipo_contenido, contenido in operacion.get('requestBody', {}).get('content', {}).items():
        lineas.append(f'-H "Content-Type: {tipo_contenido}"')
        if tipo_contenido == 'application/json':
            lineas.append("-d '" + json.dumps(ejemplo(contenido['schema'], documento), ensure_ascii=False, indent=2) + "'")
        else:
            lineas.append('--data-binary @<archivo>')
    return ' \\\n  '.join(lineas)


def _operacion(metodo, ruta, operacion, documento, base):
    cuerpo = None
    for tipo_contenido, contenido in operacion.get('requestBody', {}).get('content', {}).items():
        texto, ref = describir(contenido['schema'])
        cuerpo = {'tipo_contenido': tipo_contenido, 'tipo': texto, 'ref': ref,
                  'campos': campos(contenido['schema'], documento)}
    respuestas = []
    for estado, respuesta in operacion['responses'].items():
        esquema = next((c['schema'] for c in respuesta.get('content', {}).values()), {})
        # Las respuestas correctas vienen dentro de "datos": se describe lo de adentro
        interno = esquema.get('properties', {}).get('datos', esquema)
        texto, ref = describir(interno) if interno else ('', None)
        respuestas.append({'estado': estado, 'correcta': estado.startswith('2'), 'descripcion': respuesta['description'],
                           'tipo': texto, 'ref': ref, 'paginada': 'paginacion' in esquema.get('properties', {})})
    return {
        'ancla': re.sub(r'[^a-z0-9]+', '-', f'{metodo}-{ruta}'.lower()).strip('-'),
        'metodo': metodo.upper(),
        'ruta': ruta,
        'resumen': operacion.get('summary', ''),
        'parametros': [{'nombre': p['name'], 'donde': UBICACION.get(p['in'], p['in']), 'obligatorio': p.get('required', False),
                        'tipo': describir(p.get('schema', {}))[0], 'descripcion': p.get('description', '')}
                       for p in operacion.get('parameters', [])],
        'cuerpo': cuerpo,
        'respuestas': respuestas,
        'curl': _curl(metodo, ruta, operacion, documento, base),
    }


def pagina(documento, base):
    """Datos para la plantilla de la página.

    @param documento Especificación OpenAPI 3 (dict).
    @param base Dirección completa de la raíz de la API (`https://servidor/modulo/api/v1`), para los ejemplos.
    """
    grupos = {}
    for ruta, metodos in documento['paths'].items():
        for metodo, operacion in metodos.items():
            grupo = (operacion.get('tags') or ['General'])[0]
            grupos.setdefault(grupo, []).append(_operacion(metodo, ruta, operacion, documento, base))
    orden = [etiqueta['name'] for etiqueta in documento.get('tags', [])]
    return {
        'titulo': documento['info']['title'],
        'descripcion': documento['info'].get('description', ''),
        'base': base,
        'grupos': [{'nombre': nombre, 'ancla': re.sub(r'[^a-z0-9]+', '-', nombre.lower()), 'operaciones': operaciones}
                   for nombre, operaciones in sorted(
                       grupos.items(), key=lambda g: orden.index(g[0]) if g[0] in orden else len(orden))],
        'esquemas': [{'nombre': nombre, 'campos': campos(esquema, documento)}
                     for nombre, esquema in documento['components']['schemas'].items()],
    }
