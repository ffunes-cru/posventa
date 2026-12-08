"""Extensión de Sphinx: referencia del código de un módulo de Odoo, con grafos de llamadas.

Lee el código sin importarlo (no hace falta Odoo) y escribe, al armar el sitio, una página por archivo Python
en `docs/codigo/`. De cada función muestra la firma, el docstring, el código y un grafo con quién la llama y a
quién llama. Las páginas no se guardan en git.

Además de las llamadas de Python, el grafo incluye lo que en Odoo llama a un método sin que figure en el código:
botones de vistas, crons, acciones de servidor, `<function>` de los datos, `orm.call` del JS, rutas HTTP, campos
calculados y decoradores del ORM (`depends`, `constrains`, `onchange`, `ondelete`).

Cómo decide a quién llama `algo.metodo()`:

1. Si sabe de qué modelo es `algo`, busca el método en las clases de ese modelo. Lo sabe para `self`, para los
   bucles sobre `self`, para `self.env['modelo']` y para los campos relacionales (`self.maquina_id.metodo()`),
   siguiendo lo que devuelven `sudo()`, `filtered()`, `search()`, etcétera.
2. Si no lo sabe (un parámetro, por ejemplo) y en todo el módulo hay un solo método con ese nombre, lo enlaza
   igual, con línea punteada: es una suposición por nombre.
3. En cualquier otro caso no dibuja nada: mejor una flecha de menos que una equivocada.

Opciones en conf.py:

    codigo_carpetas = {'models': 'Modelos', ...}   # carpetas a documentar, relativas a la raíz del módulo
    codigo_repo_url = 'https://github.com/...'     # para los enlaces al código
    codigo_rama = 'master'

Es un solo archivo sin dependencias fuera de Sphinx, pensado para copiarse igual entre módulos.
"""
import ast
import os
import re
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

# Métodos del ORM que devuelven registros del mismo modelo: `self.sudo().x()` sigue siendo `self.x()`
DEVUELVEN_LO_MISMO = {
    'sudo', 'with_context', 'with_user', 'with_company', 'with_env', 'with_prefetch', 'filtered',
    'filtered_domain', 'sorted', 'exists', 'browse', 'search', 'create', 'new', 'copy', 'grouped', 'concat',
    'union', 'ensure_one_record',
}
RELACIONALES = {'Many2one', 'One2many', 'Many2many'}
# Parámetros de un campo que nombran un método
METODOS_DE_CAMPO = {
    'compute': 'calcula', 'inverse': 'guarda', 'search': 'busca', 'default': 'valor inicial',
    'group_expand': 'columnas del kanban', 'domain': 'dominio', 'selection': 'opciones',
}
DECORADORES = {
    'depends': 'ORM: recalcula al cambiar {}',
    'depends_context': 'ORM: recalcula según el contexto {}',
    'constrains': 'ORM: valida al guardar {}',
    'onchange': 'Formulario: al cambiar {}',
    'ondelete': 'ORM: antes de borrar',
}
# Nombres que no se enlazan "por nombre": son de Python o del ORM y aparecen sobre cualquier objeto
NOMBRES_COMUNES = set(dir(dict)) | set(dir(list)) | set(dir(str)) | set(dir(set)) | {
    'create', 'write', 'unlink', 'read', 'search', 'browse', 'copy', 'name_get', 'default_get', 'fields_get',
    'mapped', 'filtered', 'sorted', 'exists', 'ensure_one', 'sudo', 'search_count', 'search_read', 'read_group',
    'name_search', 'action_archive', 'action_unarchive', 'toggle_active', 'message_post', 'open', 'close',
    'save', 'send', 'render', 'run', 'execute', 'commit', 'rollback', 'flush', 'invalidate', 'ref',
}
LLAMADA_EN_CODIGO = re.compile(r"(?:\b(model|records|record)|env\[['\"]([\w.]+)['\"]\](?:\.\w+\([^)]*\))*)\.(\w+)\(")
ORM_CALL_JS = re.compile(r'orm\.call\(\s*["\']([\w.]+)["\']\s*,\s*["\'](\w+)["\']')
ENLACE_AL_CODIGO = re.compile(r'\]\((\.\./[^)\s#]+)(#[^)\s]*)?\)')
MAXIMO_NODOS = 30

ESTILO_GRAFO = '''    rankdir=LR; bgcolor="transparent"; nodesep=0.25; ranksep=0.5;
    node [shape=box, style="rounded,filled", fontname="Helvetica,Arial,sans-serif", fontsize=10, height=0.3,
          margin="0.12,0.05", fillcolor="#eef1f5", color="#8a94a3", fontcolor="#1f2933"];
    edge [color="#8a94a3", arrowsize=0.7];'''
ESTILO_ACTUAL = 'fillcolor="#714B67", color="#714B67", fontcolor="#ffffff"'
ESTILO_ENTRADA = 'shape=note, style=filled, fillcolor="#fff4d6", color="#c9a227"'


# --- Lo que se lee del código ---
class Clase:
    def __init__(self, modulo, nodo):
        self.modulo = modulo
        self.nombre = nodo.name
        self.id = f'{modulo.nombre}.{nodo.name}'
        self.nodo = nodo
        self.bases = [ast.unparse(base) for base in nodo.bases]
        self.doc = ast.get_docstring(nodo) or ''
        self.modelo = None
        self.hereda = []
        self.funciones = []


class Funcion:
    def __init__(self, modulo, nodo, clase=None):
        self.modulo = modulo
        self.clase = clase
        self.nombre = nodo.name
        self.nodo = nodo
        self.id = f'{clase.id if clase else modulo.nombre}.{nodo.name}'
        self.etiqueta = f'{clase.nombre}.{nodo.name}' if clase else f'{modulo.corto}.{nodo.name}'
        self.doc = ast.get_docstring(nodo) or ''
        self.llama = {}      # id de la función llamada → True si es seguro, False si es por nombre
        self.entradas = []   # textos: quién la llama desde fuera de Python


class Modulo:
    def __init__(self, raiz, archivo):
        self.archivo = archivo
        self.ruta = archivo.relative_to(raiz).as_posix()
        self.nombre = self.ruta[:-3].replace('/', '.')
        self.corto = archivo.stem
        self.arbol = ast.parse(archivo.read_text(encoding='utf-8'))
        self.doc = ast.get_docstring(self.arbol) or ''
        self.clases = []
        self.funciones = []
        self.importados = {}  # nombre local → nombre del módulo o de la función importada


class Analisis:
    """Todo el módulo de Odoo leído: clases, funciones, campos y quién llama a quién."""

    def __init__(self, raiz, carpetas):
        self.raiz = Path(raiz)
        self.modulos = []
        self.campos = defaultdict(dict)        # modelo → {campo: modelo relacionado}
        self.por_nombre = defaultdict(list)    # nombre → funciones
        self.por_modelo = defaultdict(list)    # (modelo, nombre) → métodos
        self.hereda = defaultdict(list)        # modelo → modelos de los que hereda
        self.clases = {}                       # nombre de clase → clases
        self.constantes = {}                   # constantes de texto a nivel de módulo
        self.funciones = {}                    # id → función
        for carpeta in carpetas:
            for archivo in sorted((self.raiz / carpeta).rglob('*.py')):
                if archivo.name != '__init__.py':
                    self.modulos.append(Modulo(self.raiz, archivo))
        for modulo in self.modulos:
            self._leer(modulo)
        for funcion in list(self.funciones.values()):
            Llamadas(self, funcion).visit(funcion.nodo)
        for modulo in self.modulos:
            for clase in modulo.clases:
                self._entradas_de_campos(clase)
            for funcion in self._todas(modulo):
                self._entradas_de_decoradores(funcion)
        self._entradas_de_xml()
        self._entradas_de_js()
        self.llamada_por = defaultdict(dict)
        for funcion in self.funciones.values():
            for destino, seguro in funcion.llama.items():
                self.llamada_por[destino][funcion.id] = seguro

    @staticmethod
    def _todas(modulo):
        return modulo.funciones + [f for clase in modulo.clases for f in clase.funciones]

    def _leer(self, modulo):
        for nodo in modulo.arbol.body:
            if isinstance(nodo, (ast.Import, ast.ImportFrom)):
                for alias in nodo.names:
                    modulo.importados[alias.asname or alias.name.split('.')[0]] = alias.name.split('.')[-1]
            elif isinstance(nodo, ast.Assign) and isinstance(nodo.value, ast.Constant) \
                    and isinstance(nodo.value.value, str):
                for destino in nodo.targets:
                    if isinstance(destino, ast.Name):
                        self.constantes.setdefault(destino.id, nodo.value.value)
            elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._registrar(modulo.funciones, Funcion(modulo, nodo))
            elif isinstance(nodo, ast.ClassDef):
                self._leer_clase(modulo, nodo)

    def _registrar(self, lista, funcion):
        lista.append(funcion)
        self.funciones[funcion.id] = funcion
        self.por_nombre[funcion.nombre].append(funcion)

    def _leer_clase(self, modulo, nodo):
        clase = Clase(modulo, nodo)
        modulo.clases.append(clase)
        self.clases.setdefault(clase.nombre, []).append(clase)
        atributos = {}
        for hijo in nodo.body:
            if isinstance(hijo, ast.Assign) and len(hijo.targets) == 1 and isinstance(hijo.targets[0], ast.Name):
                atributos[hijo.targets[0].id] = hijo.value
        nombre, hereda = self._texto(atributos.get('_name')), atributos.get('_inherit')
        if isinstance(hereda, (ast.List, ast.Tuple)):
            clase.hereda = [self._texto(e) for e in hereda.elts if self._texto(e)]
        elif self._texto(hereda):
            clase.hereda = [self._texto(hereda)]
        clase.modelo = nombre or (clase.hereda[0] if clase.hereda else None)
        if clase.modelo:
            self.hereda[clase.modelo] += [m for m in clase.hereda if m != clase.modelo]
        clase.campos = {}
        for atributo, valor in atributos.items():
            if isinstance(valor, ast.Call) and isinstance(valor.func, ast.Attribute) \
                    and isinstance(valor.func.value, ast.Name) and valor.func.value.id == 'fields':
                clase.campos[atributo] = valor
                if valor.func.attr in RELACIONALES and clase.modelo:
                    relacionado = self._texto(valor.args[0]) if valor.args else None
                    relacionado = relacionado or next(
                        (self._texto(k.value) for k in valor.keywords if k.arg == 'comodel_name'), None)
                    if relacionado:
                        self.campos[clase.modelo][atributo] = relacionado
        for hijo in nodo.body:
            if isinstance(hijo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcion = Funcion(modulo, hijo, clase)
                self._registrar(clase.funciones, funcion)
                if clase.modelo:
                    self.por_modelo[clase.modelo, funcion.nombre].append(funcion)

    @staticmethod
    def _texto(nodo):
        return nodo.value if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) else None

    def texto_constante(self, nodo):
        """Texto de un nodo que es un literal, una constante del módulo o una combinación de las dos."""
        if isinstance(nodo, ast.Constant):
            return str(nodo.value)
        if isinstance(nodo, ast.Name):
            return self.constantes.get(nodo.id, f'{{{nodo.id}}}')
        if isinstance(nodo, ast.Attribute):
            return self.constantes.get(nodo.attr, f'{{{nodo.attr}}}')
        if isinstance(nodo, ast.JoinedStr):
            return ''.join(self.texto_constante(v.value if isinstance(v, ast.FormattedValue) else v)
                           for v in nodo.values)
        if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Add):
            return self.texto_constante(nodo.left) + self.texto_constante(nodo.right)
        return ast.unparse(nodo)

    # --- Búsqueda de métodos ---
    def metodos_del_modelo(self, modelo, nombre, vistos=None):
        vistos = vistos or set()
        if modelo in vistos:
            return []
        vistos.add(modelo)
        encontrados = self.por_modelo.get((modelo, nombre), [])
        if encontrados:
            return encontrados
        return [f for padre in self.hereda.get(modelo, []) for f in self.metodos_del_modelo(padre, nombre, vistos)]

    def metodos_de_la_clase(self, clase, nombre, vistos=None):
        vistos = vistos or set()
        if clase.id in vistos:
            return []
        vistos.add(clase.id)
        propios = [f for f in clase.funciones if f.nombre == nombre]
        if propios:
            return propios
        return [f for base in clase.bases for padre in self.clases.get(base.split('.')[-1], [])
                for f in self.metodos_de_la_clase(padre, nombre, vistos)]

    def metodos(self, tipo, nombre):
        """Métodos `nombre` de un tipo: ('modelo', 'pv.ticket') o ('clase', Clase)."""
        if tipo[0] == 'modelo':
            return self.metodos_del_modelo(tipo[1], nombre)
        return self.metodos_de_la_clase(tipo[1], nombre)

    def unico_por_nombre(self, nombre):
        candidatos = self.por_nombre.get(nombre, [])
        return candidatos[0] if len(candidatos) == 1 and nombre not in NOMBRES_COMUNES else None

    # --- Quién llama desde fuera de Python ---
    def _entradas_de_campos(self, clase):
        tipo = ('modelo', clase.modelo) if clase.modelo else ('clase', clase)
        for campo, llamada in clase.campos.items():
            for parametro in llamada.keywords:
                if parametro.arg not in METODOS_DE_CAMPO:
                    continue
                texto = f'Campo {campo} ({METODOS_DE_CAMPO[parametro.arg]})'
                valor = parametro.value
                nombres = []
                if self._texto(valor) and parametro.arg != 'domain':
                    nombres = [self._texto(valor)]
                elif isinstance(valor, ast.Name):
                    nombres = [valor.id]
                elif isinstance(valor, ast.Lambda):
                    nombres = [n.func.attr for n in ast.walk(valor) if isinstance(n, ast.Call)
                               and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)]
                for nombre in nombres:
                    for funcion in self.metodos(tipo, nombre):
                        funcion.entradas.append(texto)

    def _entradas_de_decoradores(self, funcion):
        redefine = any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == funcion.nombre
            and isinstance(n.func.value, ast.Call) and ast.unparse(n.func.value.func) == 'super'
            for n in ast.walk(funcion.nodo))
        if redefine and not self._en_una_base(funcion):
            funcion.entradas.append(f'Odoo: redefine {funcion.nombre}() y llama al original con super()')
        for decorador in funcion.nodo.decorator_list:
            llamada = decorador if isinstance(decorador, ast.Call) else None
            nombre = ast.unparse(llamada.func if llamada else decorador).split('.')[-1]
            if nombre == 'route' and llamada:
                rutas = llamada.args[0] if llamada.args else None
                rutas = rutas.elts if isinstance(rutas, (ast.List, ast.Tuple)) else [rutas] if rutas else []
                metodos = next((k.value for k in llamada.keywords if k.arg == 'methods'), None)
                verbo = '/'.join(self.texto_constante(m) for m in metodos.elts) if metodos is not None else ''
                for ruta in rutas:
                    funcion.entradas.append(' '.join(filter(None, ['HTTP', verbo, self.texto_constante(ruta)])))
            elif nombre in DECORADORES:
                campos = ', '.join(self.texto_constante(a) for a in llamada.args) if llamada else ''
                funcion.entradas.append(DECORADORES[nombre].format(campos).strip())

    def _en_una_base(self, funcion):
        """El método que redefine está en otra clase del módulo, no en Odoo."""
        clase = funcion.clase
        if not clase:
            return False
        if clase.modelo:
            return any(f is not funcion for f in self.por_modelo.get((clase.modelo, funcion.nombre), [])) \
                or any(self.metodos_del_modelo(padre, funcion.nombre) for padre in self.hereda.get(clase.modelo, []))
        return any(self.metodos_de_la_clase(padre, funcion.nombre)
                   for base in clase.bases for padre in self.clases.get(base.split('.')[-1], []))

    def _modelo_de_referencia(self, referencia):
        """`model_pv_ticket` → `pv.ticket`, buscando entre los modelos del módulo."""
        clave = (referencia or '').split('.')[-1].removeprefix('model_')
        modelos = {m for m, _n in self.por_modelo} | set(self.campos)
        return next((m for m in modelos if m.replace('.', '_') == clave), None)

    def _entradas_de_xml(self):
        for archivo in sorted(self.raiz.rglob('*.xml')):
            ruta = archivo.relative_to(self.raiz).as_posix()
            if ruta.startswith(('docs/', 'static/', 'tests/', '_')):
                continue
            try:
                raiz = ElementTree.parse(archivo).getroot()
            except ElementTree.ParseError:
                continue
            for registro in raiz.iter('record'):
                campos = {c.get('name'): c for c in registro.findall('field')}
                modelo = registro.get('model')
                if modelo == 'ir.ui.view' and 'arch' in campos:
                    del_modelo = (campos['model'].text or '').strip() if 'model' in campos else None
                    self._botones(campos['arch'], del_modelo, f'{ruta}, vista {registro.get("id")}')
                elif modelo in ('ir.cron', 'ir.actions.server') and 'code' in campos:
                    del_modelo = self._modelo_de_referencia(campos['model_id'].get('ref')) \
                        if 'model_id' in campos else None
                    que = 'Cron' if modelo == 'ir.cron' else 'Acción de servidor'
                    nombre = (campos['name'].text or '').strip() if 'name' in campos else registro.get('id')
                    for _var, otro_modelo, metodo in LLAMADA_EN_CODIGO.findall(campos['code'].text or ''):
                        self._entrada(otro_modelo or del_modelo, metodo, f'{que}: {nombre} ({ruta})')
            for funcion in raiz.iter('function'):
                self._entrada(funcion.get('model'), funcion.get('name'), f'Datos: <function> en {ruta}')

    def _botones(self, arch, modelo, origen):
        """Botones `type="object"` de una vista. En una sublista, el modelo es el del campo que la contiene."""
        def recorrer(elemento, modelo):
            for hijo in elemento:
                del_hijo = modelo
                if hijo.tag == 'field' and len(hijo) and modelo:
                    del_hijo = self.campos.get(modelo, {}).get(hijo.get('name'))
                if hijo.get('type') == 'object' and hijo.get('name'):
                    texto = hijo.get('string') or hijo.get('title') or hijo.get('name')
                    self._entrada(modelo, hijo.get('name'), f'Botón «{texto}» ({origen})')
                recorrer(hijo, del_hijo)
        recorrer(arch, modelo)

    def _entradas_de_js(self):
        estatico = self.raiz / 'static'
        for archivo in sorted(estatico.rglob('*.js')) if estatico.is_dir() else []:
            if '/lib/' in archivo.as_posix():
                continue
            ruta = archivo.relative_to(self.raiz).as_posix()
            for modelo, metodo in ORM_CALL_JS.findall(archivo.read_text(encoding='utf-8', errors='replace')):
                self._entrada(modelo, metodo, f'JS: orm.call en {ruta}')

    def _entrada(self, modelo, metodo, texto):
        destinos = self.metodos_del_modelo(modelo, metodo) if modelo else []
        if not destinos and not modelo and self.unico_por_nombre(metodo):
            destinos = [self.unico_por_nombre(metodo)]
        for funcion in destinos:
            if texto not in funcion.entradas:
                funcion.entradas.append(texto)


class Llamadas(ast.NodeVisitor):
    """Recorre una función y anota a qué otras funciones del módulo llama."""

    def __init__(self, analisis, funcion):
        self.analisis = analisis
        self.funcion = funcion
        clase = funcion.clase
        propio = (('modelo', clase.modelo) if clase.modelo else ('clase', clase)) if clase else None
        argumentos = funcion.nodo.args.posonlyargs + funcion.nodo.args.args
        decoradores = {ast.unparse(d).split('(')[0].split('.')[-1] for d in funcion.nodo.decorator_list}
        # Tipo conocido de cada variable local; el primer argumento de un método es la propia clase
        self.tipos = {argumentos[0].arg: propio} if propio and argumentos and 'staticmethod' not in decoradores \
            else {}

    def tipo(self, nodo):
        """Tipo de una expresión: ('modelo', nombre), ('clase', Clase) o None si no se sabe."""
        if isinstance(nodo, ast.Name):
            return self.tipos.get(nodo.id) or self._clase(nodo.id)
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
            return self._clase(nodo.func.id)  # Clase(...): una instancia
        if isinstance(nodo, ast.Subscript):
            valor = nodo.value
            es_env = (isinstance(valor, ast.Attribute) and valor.attr == 'env') \
                or (isinstance(valor, ast.Name) and valor.id == 'env')
            if es_env and isinstance(nodo.slice, ast.Constant) and isinstance(nodo.slice.value, str):
                return ('modelo', nodo.slice.value)
            return self.tipo(valor)  # registros[0], registros[:5]
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute):
            return self.tipo(nodo.func.value) if nodo.func.attr in DEVUELVEN_LO_MISMO else None
        if isinstance(nodo, ast.Attribute):
            base = self.tipo(nodo.value)
            if base and base[0] == 'modelo':
                relacionado = self._campo(base[1], nodo.attr)
                return ('modelo', relacionado) if relacionado else None
        if isinstance(nodo, ast.BinOp):  # registros | otros
            return self.tipo(nodo.left) or self.tipo(nodo.right)
        return None

    def _clase(self, nombre):
        """Clase del módulo que no es un modelo (un cliente, un controlador), si el nombre es único."""
        clases = self.analisis.clases.get(nombre, [])
        return ('clase', clases[0]) if len(clases) == 1 and not clases[0].modelo else None

    def _campo(self, modelo, campo, vistos=()):
        if modelo in vistos:
            return None
        encontrado = self.analisis.campos.get(modelo, {}).get(campo)
        if encontrado:
            return encontrado
        return next(filter(None, (self._campo(padre, campo, (*vistos, modelo))
                                  for padre in self.analisis.hereda.get(modelo, []))), None)

    def _anotar(self, destino, valor):
        if isinstance(destino, ast.Name):
            tipo = self.tipo(valor)
            if tipo:
                self.tipos[destino.id] = tipo

    def visit_Assign(self, nodo):
        for destino in nodo.targets:
            self._anotar(destino, nodo.value)
        self.generic_visit(nodo)

    def visit_For(self, nodo):
        self._anotar(nodo.target, nodo.iter)
        self.generic_visit(nodo)

    def visit_comprehension(self, nodo):
        self._anotar(nodo.target, nodo.iter)
        self.generic_visit(nodo)

    def _con_generadores(self, nodo):
        # Los `for` de una comprensión se leen antes que su expresión, que es la que usa las variables
        for generador in nodo.generators:
            self.visit(generador)
        for campo in ('elt', 'key', 'value'):
            if hasattr(nodo, campo):
                self.visit(getattr(nodo, campo))

    visit_ListComp = visit_SetComp = visit_GeneratorExp = visit_DictComp = _con_generadores

    def visit_Call(self, nodo):
        self.generic_visit(nodo)
        llamado = nodo.func
        if isinstance(llamado, ast.Name):
            self._a_funcion(llamado.id)
            clase = self._clase(llamado.id)
            for funcion in self.analisis.metodos(clase, '__init__') if clase else []:
                self._llama(funcion, True)
        elif isinstance(llamado, ast.Attribute):
            self._a_metodo(llamado.value, llamado.attr)

    def _a_funcion(self, nombre):
        modulo = self.funcion.modulo
        propias = [f for f in modulo.funciones if f.nombre == nombre]
        if propias:
            return self._llama(propias[0], True)
        if nombre in modulo.importados:
            candidatos = [f for f in self.analisis.por_nombre.get(modulo.importados[nombre], []) if not f.clase]
            if len(candidatos) == 1:
                self._llama(candidatos[0], True)

    def _a_metodo(self, receptor, nombre):
        if isinstance(receptor, ast.Call) and isinstance(receptor.func, ast.Name) and receptor.func.id == 'super':
            return
        tipo = self.tipo(receptor)
        if tipo:
            for funcion in self.analisis.metodos(tipo, nombre):
                self._llama(funcion, True)
            return
        if isinstance(receptor, ast.Name) and receptor.id in self.funcion.modulo.importados:
            # modulo.funcion(): una función de otro archivo del módulo
            origen = self.funcion.modulo.importados[receptor.id]
            candidatos = [f for f in self.analisis.por_nombre.get(nombre, [])
                          if not f.clase and f.modulo.corto == origen]
            if candidatos:
                return self._llama(candidatos[0], True)
        unico = self.analisis.unico_por_nombre(nombre)
        if unico and unico.clase:
            self._llama(unico, False)

    def _llama(self, funcion, seguro):
        if funcion.id != self.funcion.id:
            self.funcion.llama[funcion.id] = seguro or self.funcion.llama.get(funcion.id, False)


# --- Páginas ---
def _pagina(modulo):
    return f'codigo/{modulo.ruta[:-3]}'


def _escapar(texto):
    """Docstring como Markdown: lo que parece HTML (`<base>`) se muestra tal cual en vez de perderse."""
    lineas = []
    for linea in texto.splitlines():
        if not linea.startswith('    '):
            partes = linea.split('`')
            partes[::2] = [parte.replace('<', '\\<') for parte in partes[::2]]
            linea = '`'.join(partes)
            if linea.lstrip().startswith('#'):
                linea = '\\' + linea
        lineas.append(linea)
    return '\n'.join(lineas)


# Marcas de Doxygen que algunos módulos usan en los docstrings → cómo se muestran
MARCA = re.compile(r'^\s*[@\\](\w+)\b[ \t]*(.*)$')
MARCAS_CON_NOMBRE = {'param': 'Parámetros', 'throws': 'Lanza', 'raises': 'Lanza', 'exception': 'Lanza'}
MARCAS_SIMPLES = {
    'return': 'Devuelve', 'returns': 'Devuelve', 'note': 'Nota', 'warning': 'Atención', 'bug': 'Error conocido',
    'todo': 'Pendiente', 'see': 'Ver también', 'sa': 'Ver también', 'pre': 'Antes', 'post': 'Después',
}
MARCAS_SIN_TEXTO = {'file', 'brief', 'details'}


def _doc(texto):
    """Docstring listo para la página: escapa lo que parece HTML y ordena las marcas de Doxygen.

    `@file` y `@brief` se quitan (queda su texto), `@param nombre texto` pasa a una lista de parámetros y
    `@return`, `@throws`, `@note`… a un renglón con su título. Las líneas que siguen a una marca son suyas.
    """
    libres, parametros, otras, actual = [], defaultdict(list), [], None
    for linea in texto.splitlines():
        marca = MARCA.match(linea)
        nombre = marca.group(1).lower() if marca else None
        if nombre in MARCAS_SIN_TEXTO:
            actual = None
            if marca.group(2):
                libres.append(marca.group(2))
        elif nombre in MARCAS_CON_NOMBRE:
            que, _espacio, resto = marca.group(2).partition(' ')
            actual = [f'`{que}`: {resto}'.rstrip(': ') if que else resto]
            parametros[MARCAS_CON_NOMBRE[nombre]].append(actual)
        elif nombre in MARCAS_SIMPLES:
            actual = [marca.group(2)]
            otras.append((MARCAS_SIMPLES[nombre], actual))
        elif actual is not None and linea.strip():
            actual.append(linea.strip())
        else:
            actual = None
            libres.append(linea)
    partes = [_escapar('\n'.join(libres).strip())]
    for titulo, items in parametros.items():
        partes.append(f'**{titulo}**\n\n' + '\n'.join(f'- {_escapar(" ".join(item))}' for item in items))
    for titulo, item in otras:
        partes.append(f'**{titulo}:** {_escapar(" ".join(item))}')
    return '\n\n'.join(parte for parte in partes if parte)


def _cita(texto):
    return texto.replace('\\', '\\\\').replace('"', '\\"')


class Escritor:
    def __init__(self, analisis, config):
        self.analisis = analisis
        self.repo = (config.codigo_repo_url or '').rstrip('/')
        self.rama = config.codigo_rama

    def _url(self, desde, funcion):
        pagina = os.path.relpath(_pagina(funcion.modulo) + '.html', os.path.dirname(_pagina(desde)))
        return f'{pagina}#{funcion.id}'

    def grafo(self, funcion):
        """Grafo de una función: quién la llama (un nivel) y a quién llama (dos niveles)."""
        analisis = self.analisis
        llamadores = analisis.llamada_por.get(funcion.id, {})
        if not (llamadores or funcion.llama or funcion.entradas):
            return ''
        nodos, flechas = {funcion.id: None}, []
        for origen, seguro in sorted(llamadores.items()):
            nodos[origen] = None
            flechas.append((origen, funcion.id, seguro))
        frontera = [funcion]
        for _nivel in range(2):
            siguiente = []
            for actual in frontera:
                for destino, seguro in sorted(actual.llama.items()):
                    if destino not in nodos:
                        if len(nodos) >= MAXIMO_NODOS:
                            continue
                        nodos[destino] = None
                        siguiente.append(analisis.funciones[destino])
                    if (actual.id, destino, seguro) not in flechas:
                        flechas.append((actual.id, destino, seguro))
            frontera = siguiente
        numeros = {identificador: f'n{i}' for i, identificador in enumerate(nodos)}
        lineas = ['digraph {', ESTILO_GRAFO]
        for i, entrada in enumerate(funcion.entradas):
            # El origen (archivo, vista) va en un segundo renglón para que la nota no quede muy ancha
            texto = _cita(entrada).replace(' (', '\\n(', 1).replace(' en static/', '\\nstatic/', 1)
            lineas.append(f'    e{i} [label="{texto}", {ESTILO_ENTRADA}];')
            lineas.append(f'    e{i} -> {numeros[funcion.id]} [style=dotted];')
        for identificador, numero in numeros.items():
            otra = analisis.funciones[identificador]
            estilo = ESTILO_ACTUAL if otra is funcion else \
                f'URL="{self._url(funcion.modulo, otra)}", target="_top", tooltip="{_cita(otra.modulo.ruta)}"'
            lineas.append(f'    {numero} [label="{_cita(otra.etiqueta)}", {estilo}];')
        for origen, destino, seguro in flechas:
            lineas.append(f'    {numeros[origen]} -> {numeros[destino]}{"" if seguro else " [style=dashed]"};')
        lineas.append('}')
        return '\n'.join(['```{graphviz}', f':alt: Grafo de llamadas de {funcion.etiqueta}', '', *lineas, '```', ''])

    def funcion(self, funcion, cerca):
        nodo = funcion.nodo
        directiva = 'py:method' if funcion.clase else 'py:function'
        decoradores = [ast.unparse(d) for d in nodo.decorator_list]
        opciones = [f':{d}:' for d in ('staticmethod', 'classmethod') if d in decoradores]
        if isinstance(nodo, ast.AsyncFunctionDef):
            opciones.append(':async:')
        partes = [f'{cerca}{{{directiva}}} {funcion.nombre}({ast.unparse(nodo.args)})', *opciones, '']
        visibles = [d for d in decoradores if d not in ('staticmethod', 'classmethod')]
        if visibles:
            partes += [' · '.join(f'`@{d}`' for d in visibles), '']
        if funcion.doc:
            partes += [_doc(funcion.doc), '']
        partes.append(self.grafo(funcion))
        desde = min([nodo.lineno, *[d.lineno for d in nodo.decorator_list]])
        partes += [
            f'<details><summary>Código (líneas {desde} a {nodo.end_lineno})</summary>', '',
            f'```{{literalinclude}} /../{funcion.modulo.ruta}', ':language: python', ':linenos:',
            f':lineno-start: {desde}', f':lines: {desde}-{nodo.end_lineno}', '```', '',
            f'</details>', '',
            cerca, '',
        ]
        return partes

    def modulo(self, modulo):
        partes = [f'# `{modulo.ruta}`', '', '```{py:module} ' + modulo.nombre, '```', '']
        if modulo.doc:
            partes += [_doc(modulo.doc), '']
        if self.repo:
            partes += [f'[Ver el archivo en GitHub]({self.repo}/blob/{self.rama}/{modulo.ruta})', '']
        for funcion in modulo.funciones:
            partes += self.funcion(funcion, '````')
        for clase in modulo.clases:
            bases = f'({", ".join(clase.bases)})' if clase.bases else ''
            partes += [f'`````{{py:class}} {clase.nombre}{bases}', '']
            if clase.modelo:
                extiende = ' (lo extiende)' if '_name' not in {
                    t.id for n in clase.nodo.body if isinstance(n, ast.Assign) for t in n.targets
                    if isinstance(t, ast.Name)} else ''
                partes += [f'Modelo `{clase.modelo}`{extiende}', '']
            if clase.doc:
                partes += [_doc(clase.doc), '']
            for funcion in clase.funciones:
                partes += self.funcion(funcion, '````')
            partes += ['`````', '']
        return '\n'.join(partes)

    def indice(self, carpetas):
        partes = [
            '# Código', '',
            'Una página por archivo Python del módulo. De cada función se ve la firma, el docstring, el código y '
            'un **grafo de llamadas**: a la izquierda quién la llama, a la derecha a quién llama (dos niveles). '
            'Cada caja lleva a esa función.', '',
            '| En el grafo | Qué es |', '|---|---|',
            '| Caja violeta | La función de esta sección. |',
            '| Caja gris | Otra función del módulo. |',
            '| Nota amarilla | Algo de Odoo que la llama sin que figure en el código Python: un botón, un cron, '
            'una ruta HTTP, un campo calculado, el JS. |',
            '| Línea punteada | Llamada supuesta por el nombre del método: no se pudo saber de qué modelo es el '
            'registro, pero en el módulo hay un solo método que se llama así. |', '',
            'No aparecen las llamadas al propio Odoo (`write`, `search`…), ni `super()`, ni las que se arman en '
            'tiempo de ejecución (`getattr`).', '',
        ]
        for carpeta, titulo in carpetas.items():
            paginas = [m.ruta[:-3] for m in self.analisis.modulos if m.ruta.startswith(f'{carpeta}/')]
            if paginas:
                partes += ['```{toctree}', ':maxdepth: 1', f':caption: {titulo}', '', *paginas, '```', '']
        return '\n'.join(partes)


def _escribir(destino, texto):
    """Escribe solo si cambió, para que Sphinx no vuelva a procesar las páginas que quedaron iguales."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists() or destino.read_text(encoding='utf-8') != texto:
        destino.write_text(texto, encoding='utf-8')


def generar(app, config):
    fuente = Path(app.srcdir)
    raiz = (fuente / config.codigo_raiz).resolve()
    analisis = app.odoo_codigo = Analisis(raiz, config.codigo_carpetas)
    escritor = Escritor(analisis, config)
    salida = fuente / 'codigo'
    escritas = {salida / 'index.md'}
    _escribir(salida / 'index.md', escritor.indice(config.codigo_carpetas))
    for modulo in analisis.modulos:
        destino = fuente / f'{_pagina(modulo)}.md'
        escritas.add(destino)
        _escribir(destino, escritor.modulo(modulo))
    for vieja in salida.rglob('*.md'):
        if vieja not in escritas:
            vieja.unlink()


def _destino_en_el_sitio(analisis, relativa, ancla):
    """Página (o función) del sitio que corresponde a un archivo del módulo y, si viene, a una línea `#L10`."""
    modulo = next((m for m in analisis.modulos if m.ruta == relativa), None)
    if not modulo:
        return None
    linea = re.fullmatch(r'#L(\d+)(?:-L?\d+)?', ancla or '')
    if linea:
        numero = int(linea.group(1))
        for funcion in Analisis._todas(modulo):
            desde = min([funcion.nodo.lineno, *[d.lineno for d in funcion.nodo.decorator_list]])
            if desde <= numero <= funcion.nodo.end_lineno:
                return f'#{funcion.id}'
        for clase in modulo.clases:
            if clase.nodo.lineno <= numero <= clase.nodo.end_lineno:
                return f'#{clase.id}'
    return f'/{_pagina(modulo)}.md'


def enlaces_al_codigo(app, docname, fuente):
    """Enlaces de un documento a un archivo del módulo (`../models/x.py#L10`).

    En GitHub abren el archivo. En el sitio van a la página de código de esa función, con su grafo; si el archivo
    no tiene página (JS, XML), van a GitHub.
    """
    if docname.startswith('codigo/'):
        return
    repo = (app.config.codigo_repo_url or '').rstrip('/')
    raiz = (Path(app.srcdir) / app.config.codigo_raiz).resolve()
    carpeta = (Path(app.srcdir) / docname).parent

    def cambiar(coincidencia):
        destino = (carpeta / coincidencia.group(1)).resolve()
        if Path(app.srcdir).resolve() in destino.parents or raiz not in destino.parents or not destino.exists():
            return coincidencia.group(0)
        relativa = destino.relative_to(raiz).as_posix()
        en_el_sitio = _destino_en_el_sitio(app.odoo_codigo, relativa, coincidencia.group(2))
        if en_el_sitio:
            return f']({en_el_sitio})'
        if not repo:
            return coincidencia.group(0)
        return f']({repo}/blob/{app.config.codigo_rama}/{relativa}{coincidencia.group(2) or ""})'

    fuente[0] = ENLACE_AL_CODIGO.sub(cambiar, fuente[0])


def setup(app):
    app.add_config_value('codigo_raiz', '..', 'env')
    app.add_config_value('codigo_carpetas', {'models': 'Modelos', 'controllers': 'Controladores',
                                             'wizard': 'Asistentes', 'tools': 'Herramientas'}, 'env')
    app.add_config_value('codigo_repo_url', '', 'env')
    app.add_config_value('codigo_rama', 'master', 'env')
    app.setup_extension('sphinx.ext.graphviz')
    app.connect('config-inited', generar)
    app.connect('source-read', enlaces_al_codigo)
    return {'version': '1.0', 'parallel_read_safe': True, 'parallel_write_safe': True}
