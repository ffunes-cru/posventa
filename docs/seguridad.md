# Seguridad

Odoo controla el acceso en tres capas. Para entender cualquier "no tiene acceso" hay que mirar las tres:

```mermaid
flowchart LR
    A[Pedido de un usuario] --> G{"1. Grupo<br/>¿a qué grupos pertenece?"}
    G --> P{"2. Permisos del modelo<br/>ir.model.access.csv<br/>¿su grupo puede leer/escribir/crear/borrar este modelo?"}
    P -- no --> X[Error de acceso]
    P -- sí --> R{"3. Reglas de registro<br/>pv_security.xml<br/>¿este registro en particular entra en su dominio?"}
    R -- no --> X
    R -- sí --> M{"4. Validaciones del método<br/>¿grupo, pertenencia y estado correctos?"}
    M -- no --> X2[Error de negocio con mensaje]
    M -- sí --> OK[Se ejecuta]
```

Las capas 2 y 3 son estándar de Odoo: [permisos de acceso](odoo.md#permisos-de-acceso) y [reglas de registro](odoo.md#reglas-de-registro). La capa 4 es propia de este módulo: cada `action_*` vuelve a validar, por si alguien llama al método sin
pasar por la pantalla.

## Grupos

Ver [grupos](odoo.md#grupos) y [usuarios portal](odoo.md#usuarios-internos-y-usuarios-portal).

| Grupo (`posventa.`) | Tipo de usuario | Hereda |
|---|---|---|
| `group_pv_concesionario` — Concesionario | Portal o interno | — |
| `group_pv_staff` — Staff Call Center | Interno | — |
| `group_pv_admin` — Administrador Posventa | Interno | Staff, "Administrar contactos" y *Administrador de Concesionarios* (módulo `concesionarios`) |

La tabla completa de permisos por modelo y de reglas está en la [referencia generada](referencia.md#permisos-por-modelo).

## Pertenencia a un concesionario

El concesionario **es la empresa** (`res.partner`) marcada *Es Concesionario*: lo define el módulo
`concesionarios`, que comparten posventa y el cotizador. Posventa no tiene un modelo propio; le agrega a la ficha
de la empresa sus máquinas, reclamos y claves de API (`models/res_partner.py`). Solo el *Administrador de
Concesionarios* (lo es el Administrador de Posventa) marca una empresa y carga su código de cliente SAP.

Un usuario pertenece a un concesionario si:

- su contacto **es** la empresa o **es un contacto de esa empresa** (campo *Empresa* del contacto), **o**
- es **líder o miembro del equipo de ventas** del concesionario (el equipo se crea solo al marcar la empresa).

Está definido en un solo lugar en Python, `res.users._concesionarios()` (módulo `concesionarios`), y repetido como
dominio en cada regla de `security/pv_security.xml`:

```python
[('concesionario_id', 'any', [
    ('es_concesionario', '=', True),
    '|', ('id', '=', user.partner_id.commercial_partner_id.id),
         ('concesionario_equipo_ids', 'any', [
             ('active', '=', True),
             '|', ('user_id', '=', user.id),
                  ('crm_team_member_ids', 'any', [('active', '=', True), ('user_id', '=', user.id)])])])]
```

El dominio se evalúa en SQL en cada consulta: quien sale del equipo deja de ver en el momento. Odoo evalúa las
reglas sin filtrar archivados, por eso el dominio descarta a mano los equipos y las membresías archivados. Si se
cambia la definición base hay que cambiar las reglas: `tests/test_pertenencia.py` compara las dos cosas usuario
por usuario.

**Un usuario de dos concesionarios** (contacto de uno y miembro del equipo de otro) **ve** lo de los dos, pero
**opera con uno solo**: el de la empresa de su contacto o, si su contacto no es de un concesionario, el primero de
sus equipos (`res.partner._pv_concesionario_del_usuario()`). Con ese concesionario entra al portal, usa la API,
carga certificados y reclamos, y propone o acepta traslados (`res.partner._pv_opera()`).

**Dar acceso a un empleado del concesionario:** en el backend, abrir el concesionario (Posventa → Configuración
→ Concesionarios) → solapa *Posventa* → *Gestionar acceso al portal* → marcar el contacto → *Otorgar acceso*. El contacto recibe el correo de invitación y queda en los
grupos Portal y Concesionario (`wizard/portal_wizard.py`). Si la persona no figura, primero crearla como
contacto de la empresa del concesionario.

**Sumar a alguien que ya tiene un usuario interno** (por ejemplo, el que el concesionario usa para cotizar): abrir
el concesionario → solapa *Posventa* → *Sumar Usuario Interno* → elegir el usuario. Su contacto pasa a depender de
la empresa del concesionario y recibe el rol Concesionario (`res.partner._pv_agregar_usuario_interno()`); el módulo
`concesionarios` lo suma además al equipo de ventas. A quien ya pertenece por el equipo solo se le da el rol. No se
suma a quien es Staff de Posventa, a quien ya es de otro concesionario ni a quien tiene el contacto en otra empresa. Ver
[Concesionario con usuario interno](#concesionario-con-usuario-interno).

**Correo ya usado (ícono rojo en la línea del contacto):** en Odoo cada usuario entra con su correo como login, y no puede
haber dos usuarios con el mismo, aunque uno esté archivado. Si el correo del contacto ya es el login de otro
usuario, el asistente de Odoo oculta *Otorgar acceso* y muestra un ícono rojo. El ícono, o el botón *¿Quién lo
usa?* que agrega posventa (`wizard/portal_wizard_views.xml`), dice qué usuario lo tiene: nombre, si es interno,
portal o está archivado, de qué contacto es y de qué concesionario. La validación es de Odoo (módulo `portal`,
`_assert_user_email_uniqueness`); posventa solo amplía el mensaje. Casos habituales:

- **La misma persona cargada dos veces** (por ejemplo, en dos concesionarios o como contacto suelto): dar el acceso
  desde el contacto que ya tiene el usuario o, si el usuario está archivado, reactivarlo (Ajustes → Usuarios,
  filtro *Archivados*) y corregir su empresa.
- **Un correo personal compartido**, o el de alguien de Crucianelli que ya es usuario interno: cargarle al
  contacto otro correo.

## Lo que ve cada uno

| | Concesionario | Staff | Admin |
|---|---|---|---|
| Máquinas | Las suyas y las que le proponen trasladar | Todas | Todas |
| Certificados | Los que cargó y los de sus máquinas actuales | Todos | Todos |
| Reclamos | Los suyos, en cualquier estado | Todos menos los borradores | Todos |
| Medidas, archivos, campos adicionales | Los de sus reclamos | Todos | Todos |

## Consultas a SAP

Los pedidos, remitos y avisos de SAP no están en la base de Odoo, así que no los protegen las reglas de
registro: los protege `pv.sap.consulta`, que es el único camino hacia SAP.

- El **código de cliente** por el que se filtra sale del concesionario con el que opera el usuario (`_pv_concesionario_del_usuario`),
  nunca de un parámetro del navegador. Solo el Staff puede elegir otro concesionario o consultar sin filtro.
- Después de leer, **cada fila se verifica** contra ese código, también las posiciones expandidas. Una fila
  ajena se descarta y queda un aviso en el log.
- Un documento pedido por número que es de otro concesionario responde **igual que uno inexistente**.
- Los números se validan (solo dígitos) y los valores del filtro se escapan: no se arma la consulta con texto
  libre del usuario.
- Los métodos de consulta empiezan con guion bajo: no se pueden llamar por RPC. Quien agregue una pantalla
  nueva tiene que pasar por ellos y no llamar a `tools/sap.py` directamente.
- Límite de 200 filas y de 366 días por consulta; cada consulta con datos queda registrada.

Las pantallas que consultan son dos, y ninguna arma filtros por su cuenta:

| Pantalla | Quién | Concesionario de la consulta |
|---|---|---|
| Portal → **Pedidos** (`/my/posventa/pedidos`, `/pedido/<n>`, `/remito/<n>`) | Concesionario | El del usuario |
| Reclamo → **Buscar aviso en SAP** (`pv.sap.aviso.wizard`) | Staff | El del reclamo, no se elige |

Los resultados no se guardan en Odoo: el portal los muestra desde la respuesta de SAP y el asistente del Staff
los tiene en un modelo transitorio. Lo único que queda en el reclamo son los tres números (aviso, orden y
pedido), que el concesionario ve en el portal, en los mails y en la impresión.

## Mostrar datos que el usuario no puede leer

Odoo le da al usuario portal **permiso de lectura sobre el modelo** de contactos (`res.partner`), pero con una
[regla de registro](odoo.md#reglas-de-registro) propia de `base` que lo limita a **los contactos de su propia
empresa**. No es una restricción especial del portal: es una regla común, que se ve en Ajustes → Técnico →
Reglas de registro como *"res_partner: portal/public: read access on my commercial partner"*.

El portal necesita mostrar datos de contactos de otras empresas: el cliente final de una máquina, el responsable
de Crucianelli de un reclamo, el nombre de otro concesionario (que también es una empresa) en un traslado. Leerlos a través del contacto (`maquina.cliente_id.name`) da:

```text
Estos registros están restringidos. ... no tiene acceso 'leer' a: - Contacto (res.partner)
```

La solución es un [campo *related*](odoo.md#campos-related) de texto en el modelo propio:

```python
cliente_nombre = fields.Char(related='cliente_id.name', string='Nombre del Cliente')
```

Odoo calcula los campos *related* como superusuario y los deja de solo lectura. El concesionario obtiene **solo
ese texto**: no ve el contacto ni sus otros datos (email, teléfono, dirección), no puede abrirlo ni modificarlo.
Existen `cliente_nombre`, `concesionario_nombre` y `concesionario_destino_nombre` (máquina), `concesionario_nombre`
(certificado), `operador_nombre` y `responsable_nombre` (reclamo).

La lista de concesionarios para elegir el destino de un traslado (portal y `/concesionarios` de la API) es la
única lectura con `sudo()` de empresas ajenas: publica solo el id y el nombre de cada concesionario.

**Si se agrega al portal un dato de otro modelo, usar el mismo recurso** y probarlo en `tests/test_portal.py` con
datos que pertenezcan a otra empresa (los tests con datos de la propia empresa no detectan el problema).

## Concesionario con usuario interno

El rol Concesionario se le puede dar a un usuario portal o a uno interno: así la gente del concesionario usa en
posventa el mismo usuario que en otras apps. Ni los modelos ni las reglas miran el tipo de usuario; la pertenencia
sale de la empresa del contacto o del equipo de ventas. Lo que cambia, y cómo se cubre:

- **Una sola pantalla.** El concesionario trabaja en el portal `/my/posventa`, con cualquiera de los dos tipos de
  usuario. En el backend ve una entrada *Posventa* que lo lleva al portal; los menús del Staff no le aparecen.
- **Notas internas.** Odoo le oculta las notas internas a un usuario portal, pero un usuario interno las lee en
  todo documento que puede leer. La regla global `rule_mail_message_concesionario_interno` hace que quien tiene el
  rol Concesionario (y no es Staff) lea, en los documentos de posventa, solo los mensajes públicos: lo mismo que
  ve un usuario portal. Si se agrega un modelo con chatter al módulo, hay que sumarlo al dominio de esa regla.
  El chatter del concesionario es el de su empresa (`res.partner`) y esa regla no lo cubre: una nota interna en la
  ficha de la empresa la lee cualquier usuario interno. Lo reservado va en el reclamo o en la máquina.
- **Contactos.** Un usuario interno de Odoo lee todos los contactos; uno portal, solo los de su empresa. Posventa
  no cambia eso: lo restringe la app que le dio el usuario interno al concesionario (en el cotizador, las reglas de
  *usuario externo*). No dar el rol a un usuario interno que no tenga esa restricción.

Tests: `tests/test_usuario_interno.py` (alta, aislamiento, notas internas y los asistentes del portal) y
`tests/test_pertenencia.py` (pertenencia por equipo de ventas y usuario de dos concesionarios).

Con el cotizador instalado, sus usuarios externos necesitan la versión que incluye
[cotizador#37](https://github.com/ffunes-cru/cotizador/pull/37): sin ese arreglo, a un usuario externo las páginas
del sitio (y por lo tanto el portal de posventa) le dan error 500. La suite de posventa pasa también con el
cotizador instalado; ahí los usuarios internos de prueba de un concesionario son usuarios externos.

## API para los sistemas de los concesionarios

La API (`/posventa/api/v1/...`, `controllers/api.py`) deja que el sistema de un concesionario haga lo mismo que
su gente hace en el portal. No agrega permisos: cada llamada corre **como un usuario del concesionario**, sin
`sudo()`, así que pasan por las mismas cuatro capas de arriba.

**Claves.** Cada llamada lleva una clave en el encabezado `Authorization: Bearer <clave>`. Es una clave de API de
Odoo con el ámbito `posventa.api` (`models/pv_api_clave.py`):

- **No sirve fuera de esta API.** La API genérica de Odoo (`/json/2`) y XML-RPC piden una clave sin ámbito y la
  rechazan. Al revés tampoco: una clave general de Odoo no entra a la API de posventa.
- **Solo la genera y la revoca el Administrador de Posventa**, desde la ficha del concesionario
  ([Operación](operacion.md#claves-de-la-api)). Siempre vence (máximo 365 días).
- **No se guarda.** Odoo guarda su hash; `pv.api.clave` guarda de qué concesionario y usuario es, sus primeros
  caracteres y el vencimiento. Se muestra una sola vez, al generarla.
- **Deja de servir** si vence, se revoca, se desactiva el usuario o el usuario pasa a otro concesionario.
- **La sesión del navegador no alcanza**: sin clave la API responde 401 aunque el usuario tenga la sesión abierta.

**Usuario de la clave.** Cualquier usuario que pertenezca al concesionario y tenga el rol Concesionario, sea
portal o interno: la API no depende del tipo de usuario. Conviene uno propio del sistema que se integra, no el de
una persona, para que la clave no dependa de que esa persona siga en el concesionario.

**Errores.** Siempre `{"error": {"codigo", "mensaje"}}`: 401 sin clave válida, 403 sin permiso, 404 si el recurso
no existe **o es de otro concesionario** (la API no revela qué existe), 422 si los datos no pasan una validación.
Cada llamada queda en el log del servidor con usuario, concesionario, ruta y estado, sin el contenido.

**Escritura.** El controlador valida la forma del pedido y llama a los métodos del modelo que usa el portal; las
reglas de negocio no están duplicadas. Acepta solo una lista fija de campos por ruta: los datos del Staff (estado,
prioridad, SAP, responsable) se rechazan. El tipo de un archivo sale de su nombre y las descargas son siempre como
adjunto. La clave de idempotencia de un reclamo se guarda con el id del concesionario adelante, así dos
concesionarios pueden usar el mismo valor sin verse.

**Documentación pública.** `/posventa/api/v1/doc` y `/posventa/api/v1/openapi.json` no piden clave ni sesión: muestran
solo la especificación, que ya es pública en el repositorio, y ningún dato. Están en un controlador aparte
(`controllers/api_doc.py`) para que en el de la API no haya ninguna ruta sin clave.

**En el servidor:** el límite de pedidos por IP para `/posventa/api/` (respuesta 429) no es del módulo: se configura
en nginx, en el repo de infraestructura.

Los tests están en `tests/test_api*.py` y prueban por HTTP, desde afuera. **Cada endpoint nuevo lleva su test de
aislamiento** entre dos concesionarios.

## Diagnosticar un error de acceso

1. Activar el modo desarrollador y repetir la acción. El log del servidor muestra la causa exacta:
   `Access Denied by ACL ...` (capa 2) o `Access Denied by record rules for operation: read on record ids: [...],
   uid: ..., model: ...` (capa 3).
2. Si es la capa 2, el grupo del usuario no tiene permiso sobre ese modelo para esa operación (leer, escribir, crear o borrar): revisar `ir.model.access.csv`.
3. Si es la capa 3, el registro no entra en la regla:
   - ¿El usuario tiene el grupo correcto? (Ajustes → Usuarios).
   - ¿Su contacto tiene como *Empresa* la del concesionario, o es miembro de su equipo de ventas?
   - ¿La empresa está marcada *Es Concesionario*?
   - ¿El modelo que falla es uno del módulo o uno de Odoo (contactos, usuarios)? Si es de Odoo, casi siempre
     es una página que muestra un dato relacionado: aplicar el campo *related* de la sección anterior.
4. Reproducirlo en un test (ver [Recetas](recetas.md#reproducir-un-error-en-un-test)) antes de corregirlo.

## Ver también

- [Conceptos de Odoo](odoo.md): permisos de acceso, reglas de registro, `sudo` y campos related, con ejemplos.
- [Security in Odoo (oficial)](https://www.odoo.com/documentation/19.0/developer/reference/backend/security.html)
- [Tutorial oficial: restringir el acceso a datos](https://www.odoo.com/documentation/19.0/developer/tutorials/restrict_data_access.html)
- [Portales de usuario (oficial)](https://www.odoo.com/documentation/19.0/applications/general/users/user_portals.html)
