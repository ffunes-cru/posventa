# Gestionar traslados

Un traslado pasa una máquina de un concesionario a otro. Lo habitual es que lo propongan y lo respondan
los concesionarios desde el portal. El Administrador de Posventa puede iniciarlo, responderlo o cancelarlo
en su lugar. El Staff Call Center solo consulta.

## Antes de empezar

- La máquina tiene que estar en **STOCK**.
- La máquina no puede tener una liberación solicitada.

## Ver los traslados pendientes

1. Entrar a **Posventa ‣ Operación ‣ Máquinas**.
2. Aplicar el filtro **Pendiente de Transferencia**.

## Iniciar un traslado

1. Abrir la máquina y hacer clic en **Trasladar Máquina**.
2. Completar **Concesionario Destino**, **Provincia Destino** y **Ciudad Destino**.
3. Hacer clic en **Transferir**.

La máquina queda en **PENDIENTE DE TRANSFERENCIA**. El traslado no se completa hasta que alguien lo acepta.

## Responder o cancelar un traslado

1. Abrir la máquina en **PENDIENTE DE TRANSFERENCIA**.
2. Hacer clic en una de las opciones:
   - **Aceptar Transferencia**: la máquina pasa al concesionario destino.
   - **Rechazar Transferencia**: la máquina vuelve al concesionario de origen.
   - **Cancelar Traslado**: anula la propuesta, con el mismo resultado que un rechazo.

## Qué pasa al aceptar

- La máquina pasa al concesionario destino en estado **LIBERADA**, con la provincia y la ciudad de destino.
- Los certificados vigentes y vencidos quedan como **Archivado por Traslado**.
- Los plazos de carga se cuentan desde el día de la aceptación.
- Los reclamos en **BORRADOR** de la máquina se borran.
- Los reclamos ya enviados siguen su curso y pasan al concesionario nuevo.

El historial de la máquina registra cada paso del traslado.

:::{seealso}
[Flujo de la máquina](../../flujos.md)
:::
