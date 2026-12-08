# Generar una clave de la API

Con una clave, el sistema de un concesionario carga y consulta datos en posventa sin pasar por el portal. La
genera el Administrador de Posventa.

## Antes de empezar

- El usuario con el que va a trabajar el sistema existe, pertenece al concesionario (es contacto de su empresa o
  miembro de su equipo de ventas) y tiene el rol Concesionario. Conviene uno propio para la integración, no el de una persona.
- Para una integración nueva, generar primero la clave en **staging**. La de producción, cuando ya funciona.

## Generar la clave

1. Abrir el concesionario en **Posventa ‣ Configuración ‣ Concesionarios**.
2. En la pestaña **Posventa**, hacer clic en **Generar Clave de API**.
3. Elegir el usuario, escribir qué sistema la va a usar y en cuántos días vence: 90 por defecto, 365 como máximo.
4. Copiar la clave.

:::{important}
La clave se muestra **una sola vez**. Pasarla al concesionario por un medio seguro, nunca por un correo o un chat
compartido.
:::

Para probarla, pedirle al concesionario que consulte `/posventa/api/v1/concesionario`: devuelve el nombre del
concesionario y cuándo vence la clave. Los pasos para quien integra están en [API](../api.md).

## Revocar o renovar

La pestaña **Posventa** lista las claves del concesionario con su vencimiento.

- **Revocar** deja la clave sin efecto en el momento.
- Las claves no se renuevan. Antes de que venza una, generar otra y pasarla.
