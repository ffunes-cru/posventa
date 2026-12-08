# Despliegue

El repo trae un flujo de integración y despliegue (`.github/workflows/ci.yml`) pensado para dos entornos:
**staging**, para probar, y **producción**. Son dos Odoo separados, con su propia base cada uno. El servidor, sus
direcciones y el script que instala el módulo son de quien opera la instancia y no están en este repo.

## Flujo

```mermaid
flowchart LR
    A[push] --> B[tests<br/>runner de GitHub]
    B -->|master o<br/>Run workflow| C[staging<br/>automático]
    B -->|tag vX.Y.Z<br/>sobre master| D[producción<br/>backup antes]
```

1. Se trabaja en una branch y se pushea: GitHub corre los tests (`.github/workflows/ci.yml`).
2. Para probar una branch antes de mergearla: *Actions → CI/CD → Run workflow*, elegir la branch. Se despliega en
   staging si pasan los tests.
3. PR a `master`, que está protegida: solo acepta PRs con los tests en verde. Al mergear se despliega en staging.
4. **Producción**: un tag con la versión del manifest sobre un commit de `master`, con o sin el prefijo de Odoo:
   `v1.2.0` o `v19.0.1.2.0` ↔ `19.0.1.2.0`. Se despliega si pasan los tests y el tag coincide con el manifest.

   ```bash
   # 1. Subir la versión en __manifest__.py en la PR; al mergear se despliega en staging
   # 2. Probar en staging; después, el tag sobre ese commit de master
   git tag v1.2.0 && git push origin v1.2.0
   ```

El despliegue lo hace un script del servidor, que recibe el nombre del módulo y el commit. Se espera que valide el
commit (en producción, solo de `master`), haga un backup de la base antes de actualizar producción y, si la
actualización falla, restaure la versión anterior.

## Qué necesita el servidor

Posventa necesita en el `addons_path` del servidor los módulos `concesionarios` (el concesionario es la empresa; lo
comparte con el cotizador) y `sap_conexion`, igual que en los tests del CI. Al actualizar desde una versión
anterior a la 2.0.0, Odoo instala `concesionarios` solo y la migración (`migrations/19.0.2.0.0/`) pasa cada
`pv.concesionario` a su empresa: revisar en el log las líneas que empiezan con `Posventa:`, en especial los avisos
(contactos que no son una empresa, códigos SAP o nombres que no coinciden con los de la empresa).


- Odoo 19 con `openpyxl`, para importar máquinas desde Excel.
- El programa `rclone`, si los videos se guardan en Google Drive. La imagen oficial de Odoo no lo trae.
- HTTPS, para el portal y para instalarlo como app en el celular.
- Un límite de tamaño de pedido en el servidor web mayor que el fragmento de subida (ver
  [Configurar plazos y límites](administracion/ajustes.md)).

## Primera vez en un entorno

El primer despliegue instala el módulo. Después:

1. Cambiar la contraseña del administrador de la base, si es nueva.
2. En **Ajustes ‣ Usuarios**, dar a los usuarios internos los grupos de Posventa (*Staff* o *Administrador*).
3. Configurar el servidor de correo saliente, para que lleguen las invitaciones del portal.
4. Seguir los tutoriales de [Administración](administracion/index.md): plazos, Google Drive, catálogos,
   importación de máquinas y acceso de los concesionarios.

## Probar

- [ ] Un concesionario recibe la invitación, entra a `/my/posventa` y ve solo sus
      máquinas.
- [ ] Desde el celular, instala el portal como app (ver [Instalar el portal como app](uso/concesionario/app-celular.md))
      y la abre desde el ícono.
- [ ] Crea un reclamo con una foto y un video de más de 20 MB.
- [ ] En el backend, el video pasa de *Sincronizando* a *Disponible* en menos de 5 minutos y el enlace abre el
      archivo en Drive, también desde el portal del concesionario.
- [ ] Con *Probar conexión* fallando (por ejemplo, con un ID de unidad equivocado), un video nuevo se acepta,
      queda *Sincronizando* con el motivo visible, y se sube solo al corregir el ID.
- [ ] El staff toma el reclamo, carga una medida y lo cierra.

## Antes de actualizar producción

Probar la versión nueva en staging sobre una copia de los datos de producción y recorrer la lista de *Probar*.
Recién entonces, pushear el tag de la versión sobre ese commit de `master` (ver *Flujo*).
