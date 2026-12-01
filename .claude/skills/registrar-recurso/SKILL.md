---
name: registrar-recurso
description: Añade un recurso de AWS recién creado a docs/registro-recursos.md y su comando a docs/comandos/etapa-N.sh. Úsala justo después de crear cualquier recurso.
---

1. Obtén el ID o ARN real del recurso con un comando de solo lectura (`describe`/`get`), sin inventarlo.
2. Añade una fila a `docs/registro-recursos.md` con: etapa, contexto, servicio, nombre, ID/ARN y notas (opciones no obvias elegidas y por qué).
3. Añade a `docs/comandos/etapa-<n>.sh` el comando exacto de creación, precedido de un comentario que explique qué hace.
4. **Nunca escribas secretos reales** en el registro ni en `docs/comandos/`: contraseñas temporales, tokens, claves o valores de `.env`. Sustitúyelos por marcadores (`<CONTRASEÑA_TEMPORAL>`) o por variables de entorno (`"$CONTRASENA_TEMPORAL"`). Los IDs y ARNs no son secretos.
5. Revisa si la creación generó recursos implícitos (rol, política, grupo de logs, permiso de invocación, notificación de bucket, destino de regla, filtro de mapeo de eventos) y regístralos también, cada uno en su fila.
6. Comprueba que el recurso tiene las etiquetas obligatorias (`Proyecto`, `Etapa`, `Contexto`, `GestionadoPor`) si el servicio las admite; si faltan, propón añadirlas.
