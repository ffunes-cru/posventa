# Revisar las tareas programadas

Posventa hace cuatro cosas sola, todos los días o cada pocos minutos. Se ven en
**Ajustes ‣ Técnico ‣ Acciones planificadas**, con la fecha de la última ejecución.

| Tarea | Frecuencia | Qué hace |
|---|---|---|
| Posventa: Verificar vencimientos de medidas | Diaria | Marca vencidas las medidas pasadas de fecha y lo avisa en el reclamo. |
| Posventa: Archivar vencimientos de certificados | Diaria | Pasa a **Vencido** los FRU y FEU que superaron su vigencia. |
| Posventa: Notificar vencimientos próximos de certificados | Diaria | Manda un correo al concesionario 3 días antes del vencimiento. |
| Posventa: Sincronizar multimedia pendiente a Google Drive | Cada 5 minutos | Sube a Drive los archivos pesados pendientes, reintenta los fallidos y borra temporales de más de 24 horas. |

## Si una tarea no corre

1. Abrir la tarea y comprobar que esté activa.
2. Mirar la fecha de la próxima ejecución: si quedó en el pasado, Odoo no está ejecutando tareas programadas.
3. Para probarla en el momento, ejecutarla a mano desde su formulario.

:::{seealso}
[Acciones planificadas en Odoo](../odoo.md#acciones-planificadas-y-acciones-de-servidor)
:::
