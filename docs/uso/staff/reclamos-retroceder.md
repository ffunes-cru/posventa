# Volver un reclamo un paso atrás

Si un reclamo avanzó por error, se puede devolver al estado anterior. Algunos retrocesos los hace el Staff
Call Center y otros solo el Administrador de Posventa.

## Retroceder el reclamo

1. Abrir el reclamo en **Posventa ‣ Operación ‣ Tickets de Reclamo**.
2. Hacer clic en el botón que corresponde al estado actual:

   | Botón | Estado actual | Quién |
   |---|---|---|
   | **Volver a Borrador** | **ABIERTO** | Administrador |
   | **Volver a Abierto** | **EN PROCESO** | Staff |
   | **Volver a En Proceso** | **ACEPTADO** o **RECHAZADO** | Staff |
   | **Volver a Aceptado** | **CERRADO** | Administrador |

El historial del reclamo registra quién hizo el retroceso.

## Qué cambia en cada retroceso

- **Volver a Borrador**: el concesionario puede enviarlo de nuevo. El Staff deja de verlo hasta entonces.
- **Volver a Abierto**: el reclamo queda sin **Responsable**, listo para que alguien lo tome.
- **Volver a En Proceso**: se borran la fecha de solución y la de cierre. Sirve para reabrir un reclamo
  rechazado por error.
- **Volver a Aceptado**: se borra la fecha de cierre. Para cerrarlo de nuevo, usar **Cerrar Ticket**.

:::{important}
Un reclamo cerrado por la liberación de la máquina no se puede reabrir. Se reconoce con el filtro
**Cerrados por liberación**.
:::

:::{seealso}
- [Atender un reclamo](reclamos-atender.md)
- [Cerrar un reclamo](reclamos-cerrar.md)
- [Estados del reclamo](../../flujos.md)
:::
