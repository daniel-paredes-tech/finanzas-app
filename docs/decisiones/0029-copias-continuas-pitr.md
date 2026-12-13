# 0029: Copias continuas (PITR) de `finanzas-datos`

- **Estado:** aceptada e implementada (mantenimiento 02)
- **Fecha:** 2026-12-13
- **Decidida por:** Claude, con la aprobación del usuario (punto C1 del plan del mantenimiento 02)
- **Modifica:** el ADR 0007 ("Sin PITR")

## Contexto
El ADR 0007 descartó PITR porque el proyecto era temporal y los datos, de prueba. Con el cierre del proyecto la app pasa a usarse con datos reales de unas pocas personas: un error (una migración, la reconciliación, un borrado equivocado) ya no se arregla volviendo a crear datos de prueba.

## Decisión
- **PITR activado en `finanzas-datos`, 35 días** (el máximo). Se puede volver a cualquier segundo de ese periodo.
- **`finanzas-idempotencia` sin PITR:** sus datos solo valen 24 h.
- **Restaurar crea una tabla nueva** (`restore-table-to-point-in-time`); la original no se toca. De la restaurada se copian a mano los ítems que hagan falta, y se borra ese mismo día. Pasos en `docs/uso.md`, "Recuperar datos".
- **Coste:** unos 0,20 $ por GB y mes del tamaño de la tabla; con unos KB, céntimos.

## Privacidad: el derecho a borrar y las copias
`borrar-usuario.sh` (ADR 0027) vacía `USER#<sub>` de la tabla, pero **las copias PITR conservan sus ítems hasta 35 días** (movimientos con importes y notas, etiquetas, tickets, copias del resumen). No se pueden borrar de forma selectiva. Reglas:
1. Se explica a cada persona junto con el resto de "Privacidad" (`docs/producto.md`): tras pedir el borrado, sus datos desaparecen de la app al momento y de las copias en 35 días.
2. **De una tabla restaurada nunca se copian ítems de una persona ya borrada.** Por eso, al borrar a alguien se anota su `sub` y la fecha en las notas privadas del propietario (fuera del repositorio).
3. Si alguien necesita que desaparezca antes, la única vía es desactivar y volver a activar PITR, lo que tira las copias de todos. Se haría solo a petición expresa.

## Alternativas descartadas
- **Seguir sin PITR:** cualquier error con datos reales sería irrecuperable.
- **Copias bajo demanda (`create-backup`):** solo protegen desde el momento de la copia, hay que acordarse de hacerlas y también conservan los datos de las personas borradas, sin caducar solas.
- **AWS Backup:** más piezas (plan, bóveda, rol) para lo mismo.

## Consecuencias
- Se puede deshacer un error de los últimos 35 días.
- El derecho a borrar tiene una excepción más, documentada y limitada en el tiempo.
- La reconciliación y el borrado no deben ejecutarse a la vez (ADR 0017, punto 7).
