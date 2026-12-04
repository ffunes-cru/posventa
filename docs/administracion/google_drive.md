# Conectar Google Drive

Los videos de los reclamos se guardan en una **unidad compartida** de Google Workspace, con una **cuenta de
servicio**: no depende de la cuenta de una persona y no vence. Todo se configura desde
**Posventa ‣ Configuración ‣ Ajustes**.

## Antes de empezar

- Acceso a [Google Cloud Console](https://console.cloud.google.com/) para crear la cuenta de servicio.
- Permiso para administrar los miembros de la unidad compartida.
- El programa rclone instalado en el servidor de Odoo. Ver [Despliegue](../despliegue.md).

## Configurar

1. **Crear la cuenta de servicio** en Google Cloud Console:
   1. Crear un proyecto o usar uno existente, y habilitar la **Google Drive API** en
      **APIs y servicios ‣ Biblioteca**.
   2. En **IAM y administración ‣ Cuentas de servicio**, crear una cuenta de servicio. No necesita roles.
   3. En la cuenta creada, **Claves ‣ Agregar clave ‣ JSON**. Se descarga un archivo `.json`.
2. **En Ajustes de Posventa**, pegar el contenido completo del `.json` en **Cuenta de servicio de Google**. Debajo
   aparece el correo de la cuenta.
3. **En Google Drive**, en la unidad compartida, agregar ese correo como **Administrador de contenido**.
4. **De vuelta en Ajustes**, pegar el identificador de la unidad en **Unidad compartida**: es lo que sigue a
   `/drive/folders/` en la dirección de la unidad.
5. Hacer clic en **Probar conexión** y guardar. La prueba crea la carpeta base si falta y confirma que se puede
   escribir.
6. **Para que los concesionarios abran los enlaces**, permitir en la unidad compartir con personas ajenas a la
   organización. Si no se permite, los enlaces funcionan solo para los miembros de la unidad.

:::{note}
La clave queda guardada en Odoo, visible solo para administradores. Para cambiarla, crear una nueva en Google
Cloud, pegarla en Ajustes y borrar la vieja.
:::

## Si Drive deja de funcionar

La subida nunca se bloquea: el archivo queda guardado en el servidor y el reclamo se crea igual.

| Situación | Qué pasa |
|---|---|
| Drive sin configurar o sin conexión | Los archivos esperan y se suben solos cuando vuelve. El motivo se ve en la pestaña Multimedia del reclamo, y Ajustes muestra cuántos esperan. |
| Falla un archivo puntual | Se reintenta a los 5, 10, 20 y 40 minutos. Después queda el botón **Reintentar**. |
| La caída va a durar | Pasar **Dónde se guardan** a Odoo. Los archivos nuevos van como adjuntos, con tope de 200 MB. |

:::{important}
Mientras Drive no funcione, los videos ocupan disco en el servidor. Vigilar el espacio si la caída dura días.
:::

:::{seealso}
[Resolver problemas comunes](problemas.md): errores de **Probar conexión**.
:::
