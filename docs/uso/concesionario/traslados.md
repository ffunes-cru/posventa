# Trasladar una máquina

Un traslado pasa una máquina a otro concesionario. Lo propone el concesionario que tiene la máquina y lo
acepta o rechaza el concesionario destino.

## Antes de empezar

- La máquina tiene que estar en **STOCK**.
- La máquina no puede tener una liberación solicitada.

## Proponer un traslado

1. Entrar a **Máquinas** y abrir la máquina.
2. Hacer clic en **Trasladar**.
3. Elegir el **Concesionario destino** y la **Provincia**, y escribir la **Ciudad**.
4. Hacer clic en **Enviar solicitud de traslado**.

La máquina queda en **PENDIENTE DE TRANSFERENCIA** hasta que el destino responda. Mientras tanto no se
pueden cargar certificados ni crear reclamos.

## Cancelar un traslado propuesto

1. Abrir la máquina.
2. En el aviso **Traslado a ... pendiente de aceptación**, hacer clic en **Cancelar traslado**.

La máquina vuelve a **STOCK**.

## Responder un traslado recibido

1. Entrar a **Inicio** y hacer clic en **Revisar traslado** en el aviso de la máquina. También se llega
   desde la tarjeta **Traslados pendientes**.
2. Elegir una opción:
   - **Aceptar** y confirmar con **Continuar**.
   - **Rechazar**: la máquina vuelve al concesionario de origen.

## Qué pasa al aceptar

- La máquina pasa al concesionario destino en estado **LIBERADA**, con la provincia y la ciudad indicadas.
- Los certificados anteriores quedan como **Archivado por Traslado**.
- El nuevo concesionario [carga los certificados](certificados.md) desde cero, empezando por el FRU.
- Los plazos de carga se cuentan desde el día de la aceptación.
- Los reclamos ya enviados siguen su curso y pasan al nuevo concesionario.
- Los reclamos en **BORRADOR** de esa máquina se borran.
