# Atender un reclamo

Atender un reclamo es tomarlo, analizarlo y decidir si se acepta o se rechaza. Lo hace el Staff Call
Center o el Administrador de Posventa.

## Encontrar los reclamos por atender

1. Entrar a **Posventa ‣ Operación ‣ Tickets de Reclamo**.
2. En la búsqueda, aplicar el filtro **Abiertos**.
3. Hacer clic en un reclamo para abrirlo.

:::{tip}
Otros filtros útiles: **En Proceso**, **Aceptados**, **Medidas Vencidas**, **Cargados con plazo vencido** y
**Máquina fuera de garantía**. Se puede agrupar por **Concesionario**, **Sistema**, **Estado** o
**Responsable**.
:::

## Tomar el reclamo

1. Abrir un reclamo en estado **ABIERTO**.
2. Hacer clic en **Tomar Ticket**.

El reclamo pasa a **EN PROCESO** y quien lo toma queda como **Responsable**. En ese momento se registra
la primera atención (T1).

## Analizar el reclamo

1. Revisar **Datos de Máquina**, la clasificación y **Detalles del Reclamo**.
2. Revisar las fotos y los videos: los archivos chicos están en los adjuntos del historial, y los videos
   en la pestaña **Multimedia y Videos (Drive)**.
3. Si hace falta más información, escribir un mensaje al concesionario en el historial del reclamo. El
   concesionario lo lee y responde desde el portal.
4. Si el análisis lleva tiempo, [cargar medidas de seguimiento](reclamos-medidas.md).

:::{note}
Los campos **Cargado con plazo vencido** y **Días de atraso** aparecen cuando el concesionario envió el
reclamo con la vigencia del certificado ya vencida.
:::

## Aceptar el reclamo

1. Con el reclamo **EN PROCESO**, hacer clic en **Aceptar Reclamo**.

El reclamo pasa a **ACEPTADO**, se registra el T2 y el concesionario recibe un correo. Después corresponde
[cargar los datos de SAP](reclamos-sap.md) y [cerrar el reclamo](reclamos-cerrar.md).

## Rechazar el reclamo

Se rechaza un reclamo cuando el concesionario lo cargó mal. Si el reclamo es válido pero la garantía no
cubre la pieza, no se rechaza: se acepta y se indica al [cerrarlo](reclamos-cerrar.md).

1. Con el reclamo **EN PROCESO**, completar **Motivos de Rechazo del Reclamo** con al menos un motivo.
2. Hacer clic en **Rechazar Reclamo**.
3. En la ventana **Enviar correo**, revisar el mensaje para el concesionario y enviarlo.

:::{important}
El reclamo queda **RECHAZADO** al hacer clic en **Rechazar Reclamo**, aunque después no se envíe el correo.
Para el concesionario el rechazo es final: tiene que crear un reclamo nuevo. Si fue un error,
[volver un paso atrás](reclamos-retroceder.md).
:::
