# Liberar una máquina

Liberar una máquina la devuelve al estado **LIBERADA** y archiva sus certificados. Se usa ante un canje de
unidad o un error en la carga de certificados. Solo la hace el Administrador de Posventa, a pedido del
concesionario o directamente.

## Antes de empezar

- La máquina tiene que estar en **STOCK** o **VENDIDA**.
- Revisar los reclamos en curso de la máquina: se van a cerrar.

## Resolver una solicitud del concesionario

Cuando un concesionario pide una liberación desde el portal, los administradores reciben un aviso.

1. Entrar a **Posventa ‣ Operación ‣ Máquinas** y aplicar el filtro **Liberación Solicitada**.
2. Abrir la máquina. El aviso de arriba muestra quién la pidió, cuándo y el motivo.
3. Elegir una opción:
   - **Aprobar Liberación** y confirmar.
   - **Rechazar Liberación**: la máquina sigue como estaba.

## Liberar directamente

1. Abrir la máquina y hacer clic en **Liberar Máquina (Canje)**.
2. Completar el **Motivo**.
3. Hacer clic en **Liberar Máquina**.

:::{note}
El botón **Liberar Máquina (Canje)** no aparece si la máquina tiene una solicitud pendiente: resolver
primero la solicitud.
:::

## Qué pasa al liberar

- La máquina vuelve a **LIBERADA** y los plazos de carga se reinician desde ese día.
- Los certificados vigentes y vencidos quedan como **Archivado Manualmente**.
- Los reclamos en **BORRADOR** de la máquina se borran.
- Los reclamos en **ABIERTO**, **EN PROCESO** o **ACEPTADO** pasan a **CERRADO**, marcados como cerrados
  por liberación.

El historial de la máquina registra quién la liberó, el motivo y los reclamos cerrados.

:::{important}
Los reclamos cerrados por liberación no se pueden reabrir y no cuentan para el T3 promedio. Para
encontrarlos, usar el filtro **Cerrados por liberación** en **Posventa ‣ Operación ‣ Tickets de Reclamo**.
:::
