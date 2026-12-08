# Ver las máquinas

La sección **Máquinas** muestra las máquinas asignadas al concesionario, con su estado, sus certificados y
sus reclamos. Desde el detalle de cada máquina se inician todas las operaciones.

## Buscar una máquina

1. Entrar a **Máquinas**.
2. Escribir en **Buscar por OF, máquina o cliente...** y hacer clic en el botón de la lupa.
3. Para filtrar, elegir un estado en la lista **Todos los estados**.
4. Hacer clic en la máquina para abrir su detalle.

Cada máquina muestra su estado:

| Estado | Significado |
|---|---|
| **LIBERADA** | Salió de fábrica y todavía no tiene certificados. No admite reclamos. |
| **STOCK** | Tiene el FRU cargado. |
| **VENDIDA** | Tiene el CPM cargado. |
| **PENDIENTE DE TRANSFERENCIA** | Tiene un traslado sin responder. No admite reclamos ni certificados. |

La etiqueta **Liberación solicitada** indica que hay un pedido de liberación sin resolver.

## Leer el detalle de una máquina

1. Arriba, revisar la OF, el tipo de máquina, el cliente y la ubicación.
2. En **Próximo certificado**, revisar qué certificado falta y su plazo de carga. El aviso se pone
   amarillo el día que vence el plazo y rojo cuando ya venció.
3. En **Certificados**, revisar cada certificado cargado, su fecha y hasta cuándo sirve para reclamos.
   Hacer clic en el ícono de descarga para bajar el archivo.
4. En **Reclamos**, hacer clic en un reclamo para [ver su seguimiento](reclamos-seguir.md).

## Operar sobre la máquina

Los botones del detalle aparecen según el estado de la máquina:

| Botón | Cuándo aparece |
|---|---|
| **Nuevo reclamo** | Siempre. Deshabilitado sin certificado, o en **LIBERADA** o en traslado. |
| **Cargar certificado** | Mientras la máquina no esté en traslado. |
| **Trasladar** | Con la máquina en **STOCK** y sin liberación solicitada. |
| **Solicitar liberación** | Con la máquina en **STOCK** o **VENDIDA** y sin liberación solicitada. |

:::{seealso}
- [Cargar un certificado](certificados.md)
- [Crear y enviar un reclamo](reclamos-crear.md)
- [Trasladar una máquina](traslados.md)
- [Solicitar la liberación de una máquina](liberacion.md)
:::
