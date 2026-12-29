# Importar máquinas desde Excel

Da de alta máquinas en bloque. Lo hace el Administrador de Posventa desde
**Posventa ‣ Configuración ‣ Importar Máquinas (Excel)**.

## Preparar la planilla

El archivo tiene que ser `.xlsx`. Se lee la primera hoja; la primera fila son los encabezados, en cualquier orden
y sin importar mayúsculas.

| Columna | Obligatoria | Qué va |
|---|---|---|
| `of` | Sí | Orden de fabricación. No puede existir ya ni repetirse en el archivo. |
| `tipo` | Sí | `pionera`, `gringa`, `drilor`, `plantor`, `mixia` o `domina`. |
| `concesionario` | Sí | Nombre de una empresa marcada **Es Concesionario** (**Posventa ‣ Configuración ‣ Concesionarios**). |
| `cliente` | No | Nombre de un contacto de Odoo. |
| `ciudad` | No | Texto libre. |
| `provincia` | No | Provincia argentina. También `CABA` o `Capital Federal`. |
| `estado` | No | `liberada` (si está vacío), `stock` o `vendida`. |
| `of módulo 2`, `of módulo 3` | No | Las OF de los otros módulos, si la máquina tiene más de uno. En `of` va la del primero. Tampoco pueden repetirse. |
| `número de máquina` | No | El número propio de la máquina, si se conoce. |
| `salida de fábrica` | No | Fecha desde la que corre la garantía. No puede ser futura. Vacía, queda la fecha de la importación. |

:::{note}
Las columnas `cliente`, `ciudad`, `provincia` y `estado` tienen que estar en el encabezado aunque estén vacías.
`salida de fábrica`, las OF de los otros módulos y `número de máquina` pueden faltar.
:::

## Importar

1. Subir el archivo y hacer clic en **Vista Previa**. Valida todo sin crear nada: muestra las filas válidas y, por
   cada fila con problemas, la línea de la planilla y el error.
2. Hacer clic en **Importar**. Se crean solo las filas válidas.
3. Corregir las filas con error en **otro archivo** y repetir. Si se vuelve a subir el mismo, las ya creadas dan
   *OF duplicada*.

## Cómo se comparan los nombres

- **Concesionario y provincia:** sin importar mayúsculas, tildes ni espacios de más (`cordoba` es `Córdoba`).
- **Cliente:** sin importar mayúsculas, pero con las mismas tildes que en Odoo.
- **Cliente que no existe:** la fila da error. Crear antes el contacto.
- **Dos contactos con el mismo nombre:** la fila da *Cliente ambiguo*. Dejar uno solo o cargar el cliente a mano
  en la máquina.
- **Filas vacías:** se ignoran.
