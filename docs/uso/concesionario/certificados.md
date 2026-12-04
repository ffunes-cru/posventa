# Cargar un certificado

Los certificados registran la recepción (FRU), la entrega (FEU) y la puesta en marcha (CPM) de cada máquina.
Los carga el concesionario que tiene asignada la máquina.

## Antes de empezar

- El orden es obligatorio: **FRU**, después **FEU**, después **CPM**.
- El FRU se carga una sola vez. El FEU se puede renovar cuando está vencido.
- El CPM exige un FEU vigente. Si el FEU venció, renovarlo primero.
- No se cargan certificados con la máquina en **PENDIENTE DE TRANSFERENCIA**.
- El archivo tiene que ser PDF o imagen (.jpg, .jpeg, .png).

| Certificado | Plazo de carga | Sirve para reclamos |
|---|---|---|
| FRU | 10 días desde la liberación | 3 días desde su fecha |
| FEU | 20 días desde la liberación | 90 días desde su fecha |
| CPM | Sin plazo | No vence |

:::{note}
Los plazos son los valores habituales; el Administrador de Posventa puede cambiarlos. Cargar fuera de plazo
está permitido, pero queda registrado el retraso.
:::

## Cargar el certificado

1. Entrar a **Máquinas** y abrir la máquina.
2. Hacer clic en **Cargar certificado**.
3. En **1. Tipo de Certificado**, elegir el tipo. Los tipos que no corresponden aparecen deshabilitados,
   con el motivo al lado.
4. Completar **Fecha del Certificado**. No puede ser posterior a hoy ni anterior a la liberación de la
   máquina.
5. Hacer clic en **Siguiente**.
6. En **2. Documento y Notas**, elegir el archivo en **Archivo Adjunto (PDF o Imagen)**. Si hace falta,
   escribir un comentario en **Observaciones / Notas Adicionales**.
7. Hacer clic en **Siguiente**, revisar los datos y hacer clic en **Cargar Certificado**.

Al cargar el FRU la máquina pasa a **STOCK**. Al cargar el CPM pasa a **VENDIDA**.

:::{important}
Un certificado cargado no se puede modificar ni borrar. Si tiene un error, avisar al Administrador de
Posventa.
:::

:::{note}
Con el CPM cargado, el asistente solo permite agregar un **Informe de Servicio**. El tipo **Recall** está
disponible mientras la máquina no tenga CPM.
:::

## Consultar los certificados cargados

1. Entrar a **Certificados**.
2. Escribir en **Buscar por OF o archivo...**, o filtrar con **Todos los tipos** y **Todos los estados**.
3. Hacer clic en el ícono de descarga para bajar el archivo.

Cada certificado muestra su estado: **Vigente**, **Vencido por Fecha**, **Archivado por Traslado** o
**Archivado Manualmente**. Los archivados quedaron sin efecto por un [traslado](traslados.md) o una
[liberación](liberacion.md).

:::{tip}
Tres días antes de que venza un certificado llega un correo de aviso.
:::
