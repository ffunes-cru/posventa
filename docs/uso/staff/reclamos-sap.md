# Cargar los datos de SAP de un reclamo

Los números de aviso, orden y pedido de SAP vinculan el reclamo con su gestión en SAP. Los carga el Staff
Call Center o el Administrador de Posventa. El concesionario los ve en el portal, en **Datos de SAP**.

## Antes de empezar

- El reclamo tiene que estar **EN PROCESO** o **ACEPTADO**. En otros estados los campos no se pueden
  editar.

## Buscar el aviso en SAP

1. Abrir el reclamo y entrar a la pestaña **Datos SAP (IT / PV)**.
2. Hacer clic en **Buscar aviso en SAP**.
3. Si hace falta acotar, completar un criterio:
   - **Nro. de aviso**, completo o una parte.
   - **Creado desde** y **Creado hasta**, para buscar por fecha.
   - Sin nada, se traen todos los avisos del concesionario.
4. Hacer clic en **Buscar**.
5. En la fila del aviso correcto, hacer clic en **Usar**.

El reclamo queda con el aviso, la orden y el pedido de esa fila.

:::{note}
La búsqueda trae solo avisos del concesionario del reclamo: los que en SAP tienen como cliente el **código SAP** cargado en la ficha del concesionario. Sin número ni fechas, trae todos (hasta 200, los más nuevos primero). En el número alcanza con una parte.
:::

## Cargar los datos a mano

1. En la pestaña **Datos SAP (IT / PV)**, completar **Nro. Aviso SAP**, **Nro. Orden SAP** y **Nro. Pedido
   SAP**.
2. Si corresponde, completar **Centro SAP** y **Material SAP**.
3. Guardar el reclamo.

El cuadro de notas de la pestaña es para anotaciones internas.

## Ver el pedido

1. En la pestaña **Datos SAP (IT / PV)**, al lado de **Nro. Pedido SAP**, hacer clic en **Ver pedido**.
2. Revisar las posiciones, el estado de entrega y los remitos.

Se lee de SAP en el momento y se puede ver con el reclamo en cualquier estado. Si el número es de un pedido de otro
concesionario, avisa que SAP no lo tiene.

## Enviar los datos al concesionario

El envío está disponible con el reclamo **ACEPTADO** o **CERRADO** y al menos un número de SAP cargado.

1. En la pestaña **Datos SAP (IT / PV)**, hacer clic en **Enviar datos al concesionario**.
2. Confirmar el envío.

El concesionario recibe un correo con los números de aviso, orden y pedido, y el cliente de la máquina. Si el
reclamo tiene orden, el correo lista las **piezas a devolver a fábrica** con código, descripción y cantidad,
leídas de SAP en ese momento.

:::{note}
Si SAP no responde, el correo no sale y se muestra el error: hay que reintentar más tarde.
:::

:::{tip}
Si el número de pedido está cargado, el concesionario puede abrir el pedido y sus remitos desde el detalle
del reclamo en el portal.
:::
