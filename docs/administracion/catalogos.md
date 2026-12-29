# Mantener los catálogos

Los catálogos son las listas que el concesionario elige al cargar un reclamo y las que usa el Staff al
resolverlo. Los mantiene el Administrador de Posventa desde **Posventa ‣ Configuración**, sin programar.

| Para cambiar | Menú |
|---|---|
| Sistemas, subsistemas y problemas de los reclamos Post-PM | **Sistemas**, **Subsistemas**, **Problemas Catalogados** |
| Tipos de desvío de los reclamos Pre-PM | **Tipos de Desvío** |
| Motivos de rechazo y de falta de cobertura | **Motivos de Rechazo** |

## Códigos de SAP

Los sistemas y subsistemas vienen cargados con los códigos del catálogo de avisos de SAP. El sistema lleva el código
del grupo (`ZCS-0001`) y el subsistema, el suyo dentro del grupo. Un mismo código de subsistema puede estar en dos
sistemas distintos.

El nombre se puede cambiar; el código conviene dejarlo como está. Las actualizaciones del módulo no pisan los cambios.
Un subsistema nuevo de SAP hay que agregarlo a mano. Los problemas no se cargan desde SAP.

## Agregar una pregunta a los reclamos de un subsistema

1. Abrir el subsistema en **Posventa ‣ Configuración ‣ Subsistemas**.
2. En la pestaña **Campos Adicionales**, agregar una línea con el nombre de la pregunta.
3. Elegir el tipo: texto, número, selección o sí/no. En una selección, escribir las opciones separadas por `|`.
4. Guardar.

La pregunta aparece sola en el formulario de reclamo del portal cuando el concesionario elige ese subsistema.

:::{note}
Los textos de los correos no se cambian desde la pantalla: se pierden en la siguiente actualización. Ver
[Recetas](../recetas.md#cambiar-el-texto-de-los-correos).
:::
