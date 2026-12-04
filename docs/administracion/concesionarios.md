# Dar acceso a un concesionario

Cada persona de un concesionario entra con su propio usuario y ve solo las máquinas, certificados y reclamos de su
empresa. Lo hace el Administrador de Posventa desde **Posventa ‣ Configuración ‣ Concesionarios**.

:::{important}
Una persona pertenece a un concesionario cuando su contacto tiene como **Empresa** la del concesionario. Si el
portal le dice que "no está asociado a un concesionario", corregir la empresa de su contacto.
:::

## Invitar a una persona al portal

1. Abrir el concesionario.
2. Si la persona no figura en **Contactos / Personal de la Empresa**, crearla primero como contacto de esa empresa.
3. Hacer clic en **Gestionar Acceso al Portal**.
4. En la línea del contacto, hacer clic en **Otorgar acceso**.

El contacto recibe un correo de invitación para elegir su contraseña y entra por `/my/posventa`.

## Sumar a alguien que ya tiene usuario interno

Sirve para quien ya usa otra aplicación de Odoo, por ejemplo el cotizador: entra a posventa con el mismo usuario.

1. Abrir el concesionario.
2. Hacer clic en **Sumar Usuario Interno**.
3. Elegir el usuario y confirmar.

El usuario ve en Odoo una entrada **Posventa** que lo lleva al portal. No se puede sumar a quien es Staff de
Posventa, a quien ya pertenece a otro concesionario ni a quien tiene su contacto en otra empresa.

## El correo ya está en uso

Odoo no admite dos usuarios con el mismo correo, aunque uno esté archivado. Cuando pasa, en la línea del contacto
aparece un ícono rojo en lugar de **Otorgar acceso**. El botón **¿Quién lo usa?** dice qué usuario tiene ese correo.

| Caso | Qué hacer |
|---|---|
| La misma persona está cargada dos veces | Dar el acceso desde el contacto que ya tiene el usuario. |
| El usuario existe pero está archivado | Reactivarlo en **Ajustes ‣ Usuarios**, filtro **Archivados**, y corregir su empresa. |
| Es un correo compartido o de alguien de Crucianelli | Cargarle al contacto otro correo. |

:::{seealso}
[Seguridad](../seguridad.md): qué ve cada rol y cómo se controla.
:::
