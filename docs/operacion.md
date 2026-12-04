# Operación

## Ajustes (Posventa → Configuración → Ajustes)

Se guardan como parámetros del sistema (`ir.config_parameter`), así que también se ven en
*Ajustes → Técnico → Parámetros del sistema*.

| Parámetro | Por defecto | Qué controla |
|---|---|---|
| `posventa.fru_expiration_days` | 10 | Días desde la liberación para cargar el FRU sin retraso. |
| `posventa.fru_grace_days` | 3 | Días desde la fecha del FRU en que sirve para reclamos. |
| `posventa.feu_expiration_days` | 20 | Días desde la liberación para cargar el FEU sin retraso. |
| `posventa.feu_claims_validity_days` | 90 | Días desde la fecha del FEU en que sirve para reclamos. |
| `posventa.storage_mode` | `drive` | Dónde van los archivos pesados: `drive` (unidad compartida de Google Drive) u `odoo` (adjuntos de Odoo, tope 200 MB). Cambiarlo no pierde lo ya guardado. |
| `posventa.drive_credentials` | (vacío) | JSON de la clave de la cuenta de servicio de Google. |
| `posventa.drive_shared_drive_id` | (vacío) | ID de la unidad compartida. |
| `posventa.drive_folder` | `Crucianelli_Posventa/Reclamos` | Carpeta base en la unidad. Cada reclamo crea `<OF>_<número de ticket>/` adentro. |
| `posventa.chunk_size_kb` | 768 | Tamaño de cada fragmento de subida. Debe ser menor al límite de cuerpo del proxy (Nginx `client_max_body_size`). |
| `posventa.max_file_size_mb` | 1024 | Tamaño máximo de un archivo pesado. |

Las fotos y archivos de hasta 20 MB (`MAX_ADJUNTO_MB` en `models/pv_ticket_multimedia.py`) van como adjunto
normal del reclamo; los mayores, como archivo pesado.

## Claves de la API

Para que el sistema de un concesionario use la API (`/posventa/api/v1/...`,
[Seguridad](seguridad.md#api-para-los-sistemas-de-los-concesionarios)):

1. El usuario que va a usar el sistema tiene que existir, ser contacto de la empresa del concesionario y tener el
   rol Concesionario. Conviene crear uno propio para la integración.
2. Abrir el concesionario → solapa **API** → *Generar Clave de API*. Elegir el usuario, una descripción (qué
   sistema la usa) y en cuántos días vence (90 por defecto, 365 como máximo).
3. Copiar la clave: **se muestra una sola vez**. Pasarla al concesionario por un medio seguro, nunca por un
   correo o un chat compartido.
4. Para probarla: `curl -H "Authorization: Bearer <clave>" https://<servidor>/posventa/api/v1/concesionario`
   devuelve el nombre del concesionario y cuándo vence la clave.

Para que un concesionario pruebe su integración se le genera primero una clave en **staging**; la de producción,
cuando ya funciona. La guía para quien integra es [API](api.md).

La solapa lista las claves del concesionario con su vencimiento. *Revocar* la deja sin efecto en el momento.
Antes de que venza una clave hay que generar otra y pasarla: no se renuevan.

## Tareas programadas (Ajustes → Técnico → Acciones planificadas)

Son [acciones planificadas](odoo.md#acciones-planificadas-y-acciones-de-servidor) de Odoo.

| Tarea | Frecuencia | Qué hace |
|---|---|---|
| Posventa: Verificar vencimientos de medidas | Diaria | Marca vencidas las medidas pasadas de fecha y lo avisa en el reclamo. |
| Posventa: Archivar vencimientos de certificados | Diaria | Pasa a *Vencido* los FRU/FEU que superaron su vigencia. |
| Posventa: Notificar vencimientos próximos de certificados | Diaria | Correo al concesionario 3 días antes del vencimiento. |
| Posventa: Sincronizar multimedia pendiente a Google Drive | Cada 5 min (y al terminar cada subida) | Sube a Drive los archivos pesados pendientes, reintenta los fallidos y limpia temporales de más de 24 h. |

## Google Drive

Los videos van a una **unidad compartida** de Google Workspace, con una **cuenta de servicio**: no depende de la
cuenta de una persona y no vence. Todo se configura desde *Posventa → Configuración → Ajustes*. En el servidor
solo hace falta el programa rclone, que ya viene en la imagen de Odoo del VPS (`imagen-odoo/` en el repo de
infra, ver [Despliegue](despliegue.md)). Sin Docker, se instala con `sudo apt install rclone`.
Odoo le pasa las credenciales en cada llamada, así que no se corre `rclone config` ni existe un `rclone.conf`.

### Configuración inicial (una vez)

1. **Crear la cuenta de servicio** en [Google Cloud Console](https://console.cloud.google.com/):
   1. Crear un proyecto (o usar uno existente) y habilitar la **Google Drive API**
      (*APIs y servicios → Biblioteca*).
   2. *IAM y administración → Cuentas de servicio → Crear cuenta de servicio*. No necesita roles.
   3. En la cuenta creada: *Claves → Agregar clave → JSON*. Se descarga un archivo `.json`.
      [Guía de Google](https://cloud.google.com/iam/docs/keys-create-delete).
2. **En Odoo, Ajustes de Posventa:** pegar el contenido completo del `.json` en *Cuenta de servicio de Google*.
   Debajo aparece el email de la cuenta (`...@...iam.gserviceaccount.com`).
3. **En Google Drive:** en la unidad compartida, *Administrar miembros* → agregar ese email como
   **Administrador de contenido**. Si Drive no deja agregarlo, la unidad solo admite miembros de la
   organización: habilitar *Permitir que personas ajenas a la organización accedan a los archivos* en la
   configuración de la unidad.
4. **De vuelta en Ajustes:** pegar el *ID de la unidad compartida* (abrir la unidad en el navegador y copiar lo
   que sigue a `/drive/folders/` en la URL), *Probar conexión* y guardar. La prueba crea la carpeta base si falta
   y confirma que se puede escribir.
5. **Para que los concesionarios abran los enlaces:** en la configuración de la unidad compartida (y en la
   consola de administración de Workspace, si está restringido) permitir compartir con personas **ajenas a la
   organización**. Si no se permite, los enlaces siguen funcionando, pero solo para los miembros de la unidad.

El JSON queda guardado como parámetro del sistema, visible solo para administradores. Para cambiar de clave,
crear una nueva en Google Cloud, pegarla en Ajustes y borrar la vieja.

### Qué pasa si Drive no funciona

- **La subida nunca se bloquea.** El archivo queda guardado en el servidor (`posventa_staging/` en el home del
  usuario que corre Odoo: `/var/lib/odoo` en Docker) y el reclamo
  se crea igual.
- **Drive sin configurar o sin conexión:** cada 5 minutos el cron prueba la conexión. Mientras falle, los
  archivos esperan sin gastar reintentos. El motivo se ve en la pestaña Multimedia del reclamo y Ajustes muestra
  cuántos archivos esperan. Cuando la conexión vuelve, se suben solos. Al guardar Ajustes también se disparan.
- **Falla la copia de un archivo puntual** (por ejemplo, la cuota está llena): se reintenta a los 5, 10, 20 y 40
  minutos, y se avisa en el chatter la primera y la última vez. Después queda el botón *Reintentar*.
- **Contingencia larga:** pasar *Dónde se guardan* a *Odoo*. Los archivos nuevos van como adjuntos (tope 200 MB)
  y los que ya estaban esperando se suben a Drive cuando vuelva.

Mientras Drive no funcione, los videos ocupan disco en el servidor: vigilar el espacio si la caída dura días.

## Conexión con SAP

Odoo consulta en SAP, **solo en lectura y en el momento**, los avisos, pedidos, remitos y órdenes de servicio de
posventa. No se copia nada a la base de Odoo salvo el registro de quién consultó qué.

### En SAP (una vez)

El servicio es el binding OData V4 `ZAPI_POSVENTA_O4` (definición `ZSD_POSVENTA`, paquete `ZSD_POSVENTA_CONN`).

1. **Publicarlo:** transacción `/IWFND/V4_ADMIN` → *Publicar grupos de servicios* → alias de sistema `LOCAL` →
   buscar el grupo `ZAPI_POSVENTA_O4` → *Publicar*. (En Eclipse: abrir el binding y usar *Publish*.) Hay que
   repetirlo en cada sistema al que llegue el transporte.
2. **Usuario técnico** de solo lectura, con un rol que tenga:
   - `S_SERVICE` para el servicio `ZAPI_POSVENTA_O4` (al agregar el servicio al menú del rol en `PFCG`, se
     propone solo);
   - `V_VBAK_AAT`: clase de pedido `ZDGN`, actividad 03;
   - `V_LIKP_VST`: puestos de expedición de posventa, actividad 03;
   - `I_QMEL`: clase de aviso `S3`, transacción `IW23`;
   - `I_AUART`: clase de orden `SM02`.

   Sin esos permisos el servicio responde, pero sin filas.

### En Odoo

1. *Posventa → Configuración → Ajustes → Conexión con SAP*: dirección `https://` del servidor (sin la ruta del
   servicio), mandante, usuario y contraseña. **Probar conexión** avisa si falta algo. El certificado del
   servidor se verifica siempre: si es de una autoridad interna, tiene que estar instalada en el servidor de Odoo.
2. *Posventa → Configuración → Concesionarios*: cargar el **Código de Cliente SAP** de cada concesionario. Sin
   código, ese concesionario no puede consultar. Un código equivocado le mostraría los documentos de otro: por
   eso solo lo edita el administrador y no se puede repetir.
3. *Posventa → Configuración → Consultas a SAP*: registro de cada consulta que devolvió datos (usuario,
   concesionario, criterio y cantidad de filas). Se conserva un año.

La contraseña queda guardada en los parámetros del sistema de Odoo, igual que la cuenta de servicio de Drive: la
puede leer quien administre la base.

### Qué se consulta

- **Portal → Pedidos**: el concesionario busca sus pedidos de posventa por número o por fechas (sin fechas, los
  últimos 90 días) y abre cada uno con sus posiciones y sus remitos. Se lee de SAP en el momento.
- **Reclamo → pestaña Datos SAP → Buscar aviso en SAP** (Staff, con el reclamo en proceso o aceptado): lista los
  avisos de servicio del concesionario del reclamo; **Usar** copia aviso, orden y pedido al reclamo.
- **Enviar datos al concesionario** (misma pestaña, con el reclamo aceptado): manda un mail con los tres
  números. El mail de aceptación también los incluye si ya estaban cargados al aceptar.

La publicación del servicio en SAP es **por mandante**: si la consulta responde 404, falta publicarlo en ese
mandante con `/IWFND/V4_ADMIN`.

## Importar máquinas (Excel)

*Posventa → Configuración → Importar Máquinas (Excel)*, solo para el administrador. Da de alta máquinas en bloque
desde un **Excel `.xlsx`**: no acepta CSV ni `.xls` viejos (si el archivo está en uno de esos formatos, abrirlo en
Excel y guardarlo como `.xlsx`). Lee la primera hoja; la primera fila son los encabezados, en cualquier orden y
sin importar mayúsculas.

| Columna | Obligatoria | Qué va |
|---|---|---|
| `of` | Sí | Orden de fabricación. No puede existir ya ni repetirse en el archivo. |
| `tipo` | Sí | `pionera`, `gringa`, `drilor`, `plantor` o `mixia`. |
| `concesionario` | Sí | Nombre de un concesionario cargado en Posventa. |
| `cliente` | No | Nombre de un contacto de Odoo, igual al cargado salvo mayúsculas. |
| `ciudad` | No | Texto libre. |
| `provincia` | No | Provincia argentina. También `CABA` o `Capital Federal`. |
| `estado` | No | `liberada` (si está vacío), `stock` o `vendida`. |
| `salida de fábrica` | No | Fecha desde la que corre la garantía: celda de fecha o texto `día/mes/año`. No puede ser futura. Si falta la columna o está vacía, queda la fecha de la importación. |

Las columnas `cliente`, `ciudad`, `provincia` y `estado` tienen que estar en el encabezado aunque estén vacías;
`salida de fábrica` puede no estar.

1. **Vista previa** valida todo el archivo sin crear nada: muestra las filas válidas y, por cada fila con
   problemas, la línea de la planilla y los errores.
2. **Importar** crea solo las filas válidas. Las que tenían errores se corrigen y se vuelven a importar en otro
   archivo: las ya creadas darían *OF duplicada*.

Cómo se comparan los nombres:

- **Concesionario y provincia**: sin importar mayúsculas, tildes ni espacios de más (`cordoba` = `Córdoba`).
- **Cliente**: sin importar mayúsculas, pero con las mismas tildes que en Odoo. Si no existe, la fila da error:
  crear antes el contacto. Si hay dos contactos con ese nombre, también (*Cliente ambiguo*): dejar uno solo
  o cargar el cliente a mano en la máquina.
- Las filas completamente vacías se ignoran (por ejemplo, las que quedan al final con formato).

## App en el celular

El portal del concesionario (`/my/posventa`) se puede instalar como una app. Queda con su propio ícono, abre en
pantalla completa sin la barra del navegador y en el celular muestra las secciones en una barra fija abajo. Es la
misma página web: no hay que publicar nada en las tiendas de aplicaciones y se actualiza sola con cada despliegue.

Para instalarla, el concesionario entra a `/my/posventa` desde el celular, inicia sesión y:

- **Android (Chrome):** menú ⋮ → *Instalar app* (o *Agregar a la pantalla principal*).
- **iPhone (Safari):** botón Compartir → *Agregar a inicio*.
- **Computadora (Chrome o Edge):** ícono de instalar en la barra de direcciones.

Necesita HTTPS, que en staging y producción ya está. No funciona sin conexión.

La configuración está en `static/src/app/manifest.webmanifest` (nombre, colores, página de inicio) y los íconos en
`static/src/img/app/`, generados a partir de `static/description/icon.svg`. El layout es `portal_app_layout`, en
`views/portal_templates.xml`.

## Comandos frecuentes

Opciones explicadas en [Línea de comandos](odoo.md#línea-de-comandos).

```bash
# Actualizar el módulo después de cambiar código (y reiniciar el servidor)
./odoo-bin -d <base> -u posventa --stop-after-init

# Tests del módulo (usar una base de prueba, nunca la de producción)
./odoo-bin -d <base_de_prueba> -u posventa --test-tags=/posventa --stop-after-init --http-port=8071

# Un solo test
./odoo-bin -d <base_de_prueba> --test-tags=/posventa:TestPortalPosventa.test_01_paginas_y_aislamiento --stop-after-init --http-port=8071

# Regenerar docs/referencia.md (el test test_documentacion falla si quedó desactualizado)
./odoo-bin shell -d <base_de_prueba> --no-http <<< "from odoo.addons.posventa.tools.documentacion import escribir; escribir(env)"

# Regenerar docs/openapi.json, la especificación de la API (el test test_api_openapi falla si quedó desactualizada)
./odoo-bin shell -d <base_de_prueba> --no-http <<< "from odoo.addons.posventa.tools.openapi import escribir; escribir()"
```

Los tests de navegador (`start_tour`) necesitan Chrome o Chromium instalado.

## Sitio de documentación (Sphinx)

[Sphinx](https://www.sphinx-doc.org/) es la herramienta con la que Odoo arma su propia documentación. Acá genera
un sitio web navegable, con buscador, que junta en un solo lugar:

- estos documentos, con sus diagramas;
- la **referencia del código**: una página por archivo Python de `models/`, `controllers/`, `wizard/` y `tools/`.
  De cada función muestra la firma, el docstring, el código y un **grafo de llamadas**.

El sitio no se guarda en git: se genera cuando se lo quiere ver. No necesita Odoo instalado, porque lee el código
sin importarlo.

```bash
# Una vez: instalar Graphviz, que dibuja los grafos (Arch: pacman -S graphviz; Debian/Ubuntu: apt install graphviz)
# Desde la carpeta del módulo:
uv run --no-project --with-requirements docs/requirements.txt sphinx-build -W --keep-going docs docs/_build/html
# Abrir docs/_build/html/index.html en el navegador
```

Sin `uv`: `pip install -r docs/requirements.txt` en un entorno virtual aparte y después el mismo `sphinx-build`.

| Archivo | Qué hace |
|---|---|
| `docs/conf.py` | Configuración del sitio. |
| `docs/index.md` | Portada (el `README.md`) y menú. Un documento nuevo de `docs/` se agrega a mano en el `toctree` que corresponda. |
| `docs/_ext/odoo_codigo.py` | Extensión propia: arma las páginas de código y los grafos. Un archivo Python nuevo aparece solo. |
| `docs/requirements.txt` | Paquetes que hacen falta para generarlo. |

La opción `-W` hace fallar la generación ante cualquier advertencia, por ejemplo un enlace roto entre documentos.
El CI la corre en cada push (job `documentacion`), así que el error aparece en la PR.

### Grafos de llamadas

El grafo de una función muestra a la izquierda quién la llama y a la derecha a quién llama, hasta dos niveles.
Cada caja lleva a esa función.

| En el grafo | Qué es |
|---|---|
| Caja violeta | La función que se está viendo. |
| Caja gris | Otra función del módulo. |
| Nota amarilla | Algo de Odoo que la llama sin que figure en el código Python: un botón de una vista, un cron, una acción de servidor, una ruta HTTP, un campo calculado, un decorador del ORM (`depends`, `constrains`, `onchange`) o un `orm.call` del JS. |
| Línea punteada | Llamada supuesta por el nombre del método. |

Los grafos salen de leer el código, las vistas y el JS, sin ejecutarlos. La extensión sabe de qué modelo es
`self`, un bucle sobre `self`, `self.env['modelo']` y un campo relacional (`self.maquina_id.metodo()`). Cuando no
lo sabe (un parámetro, por ejemplo), enlaza la llamada solo si en todo el módulo hay un único método con ese
nombre, y la dibuja punteada. Si hay más de uno, no dibuja nada.

**Qué no muestran:**

- las llamadas al propio Odoo (`write`, `search`…) y a `super()`;
- las que se arman en tiempo de ejecución (`getattr(self, nombre)`);
- el código JS, que no tiene páginas propias: solo aparece como origen de un `orm.call`.

La lista completa de botones, crons y llamadas del JS, leída del Odoo instalado y no del código, está en la
[referencia generada](referencia.md#puntos-de-entrada).

## Problemas comunes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El concesionario ve "no está asociado a un concesionario" | Su contacto no tiene como *Empresa* la del concesionario. | Corregir la empresa del contacto. |
| "Estos registros están restringidos … Contacto (res.partner)" en el portal | Una página muestra un dato de otra empresa. | Ver [Seguridad](seguridad.md#mostrar-datos-que-el-usuario-no-puede-leer). |
| No se puede crear un reclamo | Máquina LIBERADA o PENDIENTE, o sin certificado vigente. | Ver el detalle de la máquina en el portal: indica el próximo certificado y su plazo. |
| Un video queda "Sincronizando" mucho tiempo | Drive sin configurar o sin conexión, o el cron no corre. | Ver el motivo en la pestaña Multimedia del reclamo; *Probar conexión* en Ajustes; revisar que el cron esté activo. |
| Google Cloud no deja crear la clave JSON | La política `iam.disableServiceAccountKeyCreation` de la organización (activa por defecto en organizaciones nuevas). | Un administrador de la organización la desactiva para ese proyecto. |
| *Probar conexión*: "rclone no está instalado" | Odoo corre con la imagen oficial, sin rclone. | Usar la imagen `imagen-odoo/` del repo de infra (ver [Despliegue](despliegue.md)). |
| *Probar conexión*: "notFound" o "File not found" con el ID de la unidad | ID mal copiado o la cuenta de servicio no es miembro de la unidad. | Revisar el ID y los miembros de la unidad (paso 3 de la configuración inicial). |
| *Probar conexión*: "insufficientPermissions" | La cuenta de servicio es miembro con rol de solo lectura. | Darle rol *Administrador de contenido*. |
| Error HTTP 413 al subir | El fragmento supera el límite del proxy. | Bajar `posventa.chunk_size_kb` o subir `client_max_body_size`. |
| Los concesionarios no reciben correos | Servidor de correo saliente no configurado. | Ajustes → Técnico → Servidores de correo saliente. |

## Ver también

- [Conceptos de Odoo](odoo.md): crons, línea de comandos y tests.
- [Sphinx](https://www.sphinx-doc.org/es/master/) · [MyST, Markdown para Sphinx](https://myst-parser.readthedocs.io/) · [Graphviz](https://graphviz.org/)
- [Configurar el servidor de correo saliente (Odoo)](https://www.odoo.com/documentation/19.0/applications/general/email_communication.html)
