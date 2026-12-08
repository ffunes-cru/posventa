# Consultar los certificados

El listado de certificados reúne los FRU, FEU y CPM que cargaron los concesionarios. Lo consultan el Staff
Call Center y el Administrador de Posventa. Los certificados los carga el concesionario desde el portal.

## Buscar un certificado

1. Entrar a **Posventa ‣ Operación ‣ Certificados**.
2. Buscar por **Máquina**, **Tipo** o **Concesionario Emisor**.
3. Aplicar un filtro por tipo: **FRU**, **FEU**, **CPM** o **Recall**.
4. Para agrupar, elegir **Máquina**, **Tipo** o **Concesionario**.

## Leer un certificado

1. Hacer clic en el certificado.
2. Descargar el documento desde el campo **Archivo PDF**.
3. Revisar **Vigente para Reclamos hasta** y **Días para Vencer**.
4. En la pestaña **Tickets / Reclamos**, ver los reclamos que se respaldan en ese certificado. El botón
   **Tickets**, arriba del formulario, abre el mismo listado.
5. En la pestaña **Observaciones**, leer las notas que dejó el concesionario.

## Estados del certificado

| Estado | Significado |
|---|---|
| **Vigente** | Sirve para abrir reclamos. |
| **Vencido por Fecha** | Pasó su vigencia para reclamos. |
| **Archivado por Traslado** | Quedó sin efecto al aceptarse un traslado. |
| **Archivado Manualmente** | Quedó sin efecto al liberarse la máquina. |

Una vez por día, los certificados que superaron su vigencia pasan a **Vencido por Fecha**, salvo los de
máquinas con CPM. Tres días antes del vencimiento, el concesionario recibe un correo de aviso.

:::{note}
Un reclamo enviado con el certificado vencido no se bloquea: queda marcado como **Cargado con plazo
vencido**, con los **Días de atraso**.
:::

## Reglas de carga

- Orden obligatorio: FRU, FEU, CPM.
- El FRU se carga una sola vez. El FEU se renueva cuando vence.
- El CPM exige un FEU vigente y no vence.
- Un certificado guardado no se modifica. Si tiene un error, lo resuelve el Administrador de Posventa.

:::{seealso}
[Plazos y vigencias de cada certificado](../../flujos.md)
:::
