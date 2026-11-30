# Resolver conflictos de merge

Guía paso a paso, pensada para quien nunca resolvió uno. Si algo sale mal en cualquier momento,
`git merge --abort` vuelve todo al estado anterior sin perder nada.

## Por qué aparecen
Dos PRs tocaron el mismo lugar de un archivo. En este repo el candidato habitual es **`docs/referencia.md`**: se genera
desde Odoo y cualquier PR que agrega o cambia un campo lo modifica. Cuando se mergea uno, los demás quedan en
conflicto. Es normal y no significa que el código esté mal.

GitHub avisa en el PR: *This branch has conflicts that must be resolved*.

## Cómo se ve un conflicto
```
<<<<<<< mi-rama                    ← lo que agrega la rama del PR
...
=======
...                                ← lo que ya está en master
>>>>>>> origin/master
```
Hay que dejar el texto final correcto y **borrar las tres líneas** `<<<<<<<`, `=======` y `>>>>>>>`.
Casi siempre el texto final es *los dos lados juntos*.

## Paso a paso (en la terminal)
Desde la carpeta del módulo; cambiá `mi-rama` por la rama del PR.

1. **Traer lo último y pararse en la rama del PR**
   ```bash
   git fetch origin
   git checkout mi-rama
   ```
2. **Traer `master` adentro de la rama**
   ```bash
   git merge origin/master
   ```
   Git lista los archivos con `CONFLICTO`. `git status` los muestra como `UU`.
3. **Resolver cada archivo según su tipo** (tabla de abajo).
4. **Verificar que no quedó ningún marcador**
   ```bash
   grep -rnE '^(<<<<<<<|>>>>>>>)' --include='*.py' --include='*.xml' --include='*.md' --include='*.js' .
   ```
   No debe imprimir nada.
5. **Correr los tests** en una base de prueba (nunca la de producción); tienen que dar `0 failed, 0 error(s)`:
   ```bash
   .venv/bin/python odoo-bin -d <base_de_prueba> -i posventa --test-tags /posventa --stop-after-init --http-port 8299
   ```
6. **Cerrar el merge y subirlo**
   ```bash
   git add -A
   git commit          # el mensaje de merge ya viene armado; sirve tal cual
   git push
   ```

## Qué hacer con cada archivo
| Archivo | Tipo | Cómo se resuelve |
|---|---|---|
| `docs/referencia.md` | **Generado** | No se edita a mano. `git checkout --theirs docs/referencia.md` (solo para sacar los marcadores) y regenerar: `.venv/bin/python odoo-bin shell -d <base_de_prueba> --no-http <<< "from odoo.addons.posventa.tools.documentacion import escribir; escribir(env)"`. El test `test_documentacion` compara el texto exacto, incluido el orden. |
| `*.py`, `*.xml`, `*.js` | A mano | Casi siempre *los dos lados*. Revisar que el XML quede bien cerrado y que no se repita una definición. |
| `docs/*.md` | A mano | Dejar los dos textos, en orden lógico. |
| `__manifest__.py` (versión) | A mano | Quedarse con la versión **más alta**; si el PR trae una migración, que su carpeta coincida con esa versión. |

## En la web de GitHub (solo para conflictos chicos)
En el PR, botón **Resolve conflicts**: por cada conflicto, *Accept current change* (la rama), *Accept incoming change*
(`master`) o *Accept both changes*; después *Mark as resolved* y *Commit merge*.
**No sirve para `referencia.md`**, porque ahí no se puede regenerar ni correr los tests. Para ese usá la terminal.

## Cómo evitarlos
- Mergear los PRs de a uno y, antes del siguiente, traer `master` a su rama.
- No mezclar en un PR cambios que no tienen que ver: cuanto más chico, menos choca.
- Si el único conflicto es un archivo generado, la solución es siempre regenerarlo.
- Si algo sale mal en cualquier momento: `git merge --abort` vuelve todo al estado anterior.
