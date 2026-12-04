# Resolver problemas comunes

## Acceso

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El concesionario ve "no está asociado a un concesionario" | Su contacto no tiene como **Empresa** la del concesionario. | Corregir la empresa del contacto. |
| "Estos registros están restringidos … Contacto" en el portal | Una página muestra un dato de otra empresa. | Avisar a quien mantiene el módulo. Ver [Seguridad](../seguridad.md#mostrar-datos-que-el-usuario-no-puede-leer). |
| Los concesionarios no reciben correos | Falta configurar el correo saliente. | **Ajustes ‣ Técnico ‣ Servidores de correo saliente**. |

## Reclamos y archivos

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| No se puede crear un reclamo | Máquina LIBERADA o PENDIENTE, o sin certificado vigente. | Ver el detalle de la máquina en el portal: indica el próximo certificado y su plazo. |
| Un video queda "Sincronizando" mucho tiempo | Drive sin configurar o sin conexión, o la tarea programada no corre. | Ver el motivo en la pestaña Multimedia del reclamo, **Probar conexión** en Ajustes y [revisar la tarea](tareas.md). |
| Error 413 al subir | El fragmento supera el límite del servidor web. | Bajar el **Tamaño de Fragmento** en [Ajustes](ajustes.md). |

## Google Drive

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| Google Cloud no deja crear la clave JSON | La política `iam.disableServiceAccountKeyCreation` de la organización. | Un administrador de la organización la desactiva para ese proyecto. |
| **Probar conexión**: "rclone no está instalado" | El servidor de Odoo no tiene rclone. | Instalarlo o usar la imagen que lo trae. Ver [Despliegue](../despliegue.md). |
| **Probar conexión**: "notFound" o "File not found" | Identificador mal copiado, o la cuenta de servicio no es miembro de la unidad. | Revisar el identificador y los miembros. Ver [Conectar Google Drive](google_drive.md). |
| **Probar conexión**: "insufficientPermissions" | La cuenta de servicio tiene rol de solo lectura. | Darle el rol **Administrador de contenido**. |
