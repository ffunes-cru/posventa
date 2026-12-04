# Consultar las máquinas

El listado de máquinas muestra todas las unidades, con su concesionario, su estado y sus certificados. Lo
consultan el Staff Call Center y el Administrador de Posventa. Solo el Administrador crea máquinas y
modifica sus datos.

## Buscar una máquina

1. Entrar a **Posventa ‣ Operación ‣ Máquinas**.
2. Buscar por **Orden de Fabricación**, **Tipo de Máquina**, **Concesionario** o **Cliente**.
3. Aplicar un filtro si hace falta:
   - Por estado: **Liberada**, **En Stock**, **Vendida**, **Pendiente de Transferencia**.
   - Por trámite: **Liberación Solicitada**.
   - Por certificado: **Sin CPM**, **Con CPM**.
4. Para agrupar, elegir **Concesionario**, **Tipo de Máquina** o **Estado**.

Las columnas **FRU**, **FEU** y **CPM** indican qué certificados tiene cargados cada máquina.

## Leer la ficha de una máquina

1. Hacer clic en la máquina.
2. En **Datos de Fábrica**, revisar la OF, el tipo, **Salida de Fábrica** y **Vence la Garantía**.
3. En **Asignación y Ubicación**, revisar el concesionario, el cliente, la ciudad y la provincia.
4. En la pestaña **Certificados**, revisar cada certificado con su estado, su vencimiento y **Días para
   Vencer**.
5. En la pestaña **Historial de Tickets**, revisar los reclamos de la máquina.
6. Usar los botones **Certificados** y **Tickets**, arriba del formulario, para abrir los listados
   completos.

:::{note}
La garantía vence un año después de la salida de fábrica. Trasladar o liberar la máquina no la renueva.
:::

## Estados de la máquina

| Estado | Significado |
|---|---|
| **LIBERADA** | Sin certificados. No admite reclamos. |
| **STOCK** | Con FRU cargado. |
| **VENDIDA** | Con CPM cargado. |
| **PENDIENTE DE TRANSFERENCIA** | Con un traslado sin responder. No admite reclamos. |

:::{seealso}
- [Gestionar traslados](traslados.md)
- [Liberar una máquina](liberaciones.md)
- [Consultar los certificados](certificados.md)
:::
