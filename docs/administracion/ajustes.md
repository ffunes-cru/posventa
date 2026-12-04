# Configurar plazos y límites

Los plazos de los certificados y los límites de los archivos se definen en **Posventa ‣ Configuración ‣ Ajustes**.
Solo los cambia el Administrador de Posventa.

## Vencimiento y vigencia de certificados

| Ajuste | Por defecto | Qué controla |
|---|---|---|
| **Plazo Nominal de Carga FRU** | 10 días | Días desde la liberación para cargar el FRU sin retraso. |
| **Días de Gracia / Vigencia FRU** | 3 días | Días desde la fecha del FRU en que sirve para reclamos. |
| **Plazo Nominal de Carga FEU** | 20 días | Días desde la liberación para cargar el FEU sin retraso. |
| **Validez de Reclamos FEU** | 90 días | Días desde la fecha del FEU en que sirve para reclamos. |

## Almacenamiento de videos y archivos pesados

| Ajuste | Por defecto | Qué controla |
|---|---|---|
| **Dónde se guardan** | Google Drive | Destino de los archivos pesados: Google Drive u Odoo (tope 200 MB). Cambiarlo no pierde lo ya guardado. |
| **Carpeta en la unidad** | `Crucianelli_Posventa/Reclamos` | Carpeta base. Cada reclamo crea adentro la suya, con la OF y el número. |
| **Límite Máximo de Archivo** | 1024 MB | Tamaño máximo de un archivo pesado. |
| **Tamaño de Fragmento (Chunk Size)** | 768 KB | Tamaño de cada parte en que se sube un archivo. |

Las fotos y los archivos de hasta 20 MB van como adjunto normal del reclamo. Los mayores, como archivo pesado.

:::{important}
El **Tamaño de Fragmento** tiene que ser menor que el límite de tamaño de pedido del servidor web. Si las subidas
dan error 413, bajarlo.
:::

:::{seealso}
[Conectar Google Drive](google_drive.md) · [Conectar SAP](sap.md)
:::
