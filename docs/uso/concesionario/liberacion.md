# Solicitar la liberación de una máquina

La liberación reinicia una máquina: vuelve a **LIBERADA** y sus certificados se archivan. Sirve, por
ejemplo, ante un canje de unidad o un error en la carga de certificados. La pide el concesionario que tiene
la máquina y la aprueba el Administrador de Posventa.

## Antes de empezar

- La máquina tiene que estar en **STOCK** o **VENDIDA**.
- No puede haber otra solicitud de liberación pendiente para la misma máquina.

## Solicitar la liberación

1. Entrar a **Máquinas** y abrir la máquina.
2. Hacer clic en **Solicitar liberación**.
3. Escribir el **Motivo**.
4. Hacer clic en **Enviar solicitud**.

La máquina muestra el aviso **Liberación solicitada** hasta que el Administrador de Posventa responde.
Mientras tanto no se puede trasladar.

## Qué pasa si se aprueba

- La máquina vuelve a **LIBERADA** y los plazos de carga se cuentan desde ese día.
- Sus certificados quedan como **Archivado Manualmente**.
- Hay que [cargar los certificados](certificados.md) desde cero, empezando por el FRU.
- Los reclamos en **BORRADOR** de esa máquina se borran.
- Los reclamos en **ABIERTO**, **EN PROCESO** o **ACEPTADO** pasan a **CERRADO**, con el aviso **Cerrado
  por liberación de la máquina**.

:::{important}
Un reclamo cerrado por liberación no se puede reabrir. Si la falla sigue, crear un reclamo nuevo cuando la
máquina tenga otra vez un certificado.
:::

## Qué pasa si se rechaza

El aviso **Liberación solicitada** desaparece y la máquina sigue como estaba, con sus certificados y
reclamos.
