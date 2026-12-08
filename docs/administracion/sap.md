# Conectar SAP

Odoo consulta en SAP los avisos, pedidos, remitos y órdenes de servicio de posventa. Es **solo lectura y en el
momento**: no se copia nada a Odoo, salvo el registro de quién consultó qué.

## En SAP

Se hace una vez por sistema y por mandante. El servicio es el binding OData V4 `ZAPI_POSVENTA_O4`.

1. **Publicar el servicio.** En la transacción `/IWFND/V4_ADMIN`, **Publicar grupos de servicios**, alias de
   sistema `LOCAL`, buscar el grupo `ZAPI_POSVENTA_O4` y publicarlo.
2. **Crear un usuario técnico** de solo lectura, con un rol que tenga:

   | Objeto | Valores |
   |---|---|
   | `S_SERVICE` | Servicio `ZAPI_POSVENTA_O4` |
   | `V_VBAK_AAT` | Clase de pedido `ZDGN`, actividad 03 |
   | `V_LIKP_VST` | Puestos de expedición de posventa, actividad 03 |
   | `I_QMEL` | Clase de aviso `S3`, transacción `IW23` |
   | `I_AUART` | Clase de orden `SM02` |

:::{note}
Sin esos permisos el servicio responde, pero sin filas. Si la consulta responde 404, falta publicar el servicio
en ese mandante.
:::

## En Odoo

1. En **Ajustes ‣ Ajustes generales**, sección **Conexión con SAP**, cargar la dirección `https://` del
   servidor (sin la ruta del servicio), el mandante, el usuario y la contraseña.
2. Hacer clic en **Probar conexión**. Llama al servicio de cada módulo instalado y avisa cuál falló.
3. En **Posventa ‣ Configuración ‣ Concesionarios**, cargar el **Código de Cliente SAP** de cada concesionario.

:::{important}
Sin código, el concesionario no puede consultar. Con un código equivocado vería los documentos de otro: por eso
solo lo edita el administrador y no se puede repetir.
:::

El certificado del servidor de SAP se verifica siempre. Si es de una autoridad interna, tiene que estar instalada
en el servidor de Odoo. La contraseña queda guardada en Odoo y la puede leer quien administre la base.

La conexión es del módulo `sap_conexion`, que comparten todos los módulos que leen de SAP: se carga una sola
vez y la configura el administrador del sistema.

## Qué se consulta y dónde

| Quién | Dónde | Qué ve |
|---|---|---|
| Concesionario | Portal, **Pedidos** | Sus pedidos de posventa, con posiciones y remitos. |
| Concesionario | Portal, reclamo, **Ver piezas a devolver** | Los componentes de la orden de servicio que tiene que devolver. |
| Staff | Reclamo, pestaña **Datos SAP**, **Buscar aviso en SAP** | Los avisos de servicio del concesionario del reclamo. |
| Staff | Reclamo, pestaña **Datos SAP**, **Enviar datos al concesionario** | Nada en pantalla: las piezas a devolver van en el correo. |

**Posventa ‣ Configuración ‣ Consultas a SAP** registra cada consulta de posventa que devolvió datos: usuario, concesionario,
criterio y cantidad de filas. Se conserva un año.
