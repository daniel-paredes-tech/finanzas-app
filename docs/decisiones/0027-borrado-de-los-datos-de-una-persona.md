# 0027: Borrado de los datos de una persona

- **Estado:** aceptada e implementada (etapa 9)
- **Fecha:** 2026-12-13
- **Decidida por:** Claude, con la aprobación del usuario (decisión D6 del plan de la etapa 9)

## Contexto
La app la usarán personas cercanas, y cada una debe poder pedir que se borre todo lo suyo (CLAUDE.md, "Datos de otras personas"; `docs/producto.md`, "Derecho a borrar"). Sus datos están repartidos:
- **DynamoDB**: ítems `PK = USER#<sub>` de **todos** los contextos (transacciones, informes, plantillas, presupuestos, recurrentes, tickets, importación, resumen-ia).
- **S3**: fotos de tickets y CSV de importación bajo `<sub>/`.
- **SNS**: su email, en su suscripción al tema `finanzas-avisos` (ADR 0022).
- **Cognito**: su cuenta.

Hay dos complicaciones. Borrar un `TX#` publica `TransaccionEliminada` (outbox), y los proyectores escriben **después** lápidas, el resumen recalculado, su copia en resumen-ia…: un borrado de una sola pasada deja restos. Y el borrado toca ítems de todos los contextos, mientras que CLAUDE.md dice que solo el dueño escribe los suyos.

## Decisión

### 1. Una herramienta de la plataforma, en local
`backend/plataforma/borrado/` (hexagonal, como un contexto) y `scripts/borrar-usuario.sh` como envoltorio (perfil `finanzas`, variables que desviarían boto3 anuladas, comprobación de `CUENTA_AWS_ESPERADA`), como `migrar.sh`. **No es una Lambda**: no tiene API ni rol propio, se ejecuta con la identidad de administración y no va en ningún zip (`empaquetar-lambda.sh` excluye `plataforma/borrado`).

Es la **excepción a la propiedad de ítems**, como las migraciones (ADR 0006): una operación de la plataforma que borra los ítems de todos los contextos de una persona. Solo borra, nunca escribe ni interpreta los ítems.

### 2. Simular por defecto
- `borrar-usuario.sh <sub>` **simula**: lista la cuenta, los ítems por tipo (el prefijo de la SK), los archivos por bucket, sus suscripciones y los avisos, sin borrar nada.
- `--confirmar` lo lista y pide escribir `BORRAR`; cualquier otra respuesta cancela.
- El `sub` tiene que ser un UUID en minúsculas: un texto vacío o un prefijo haría que `<sub>/` dejara de ser una carpeta exacta.

### 3. El orden
1. **Desactivar la cuenta** y cerrar sus sesiones (`AdminDisableUser` y `AdminUserGlobalSignOut`): que no entre ni escriba mientras se borra.
2. **Dar de baja su suscripción** de email: solo la de filtro **exacto** `{"usuarioId": ["<sub>"]}`. De las compartidas (con más de un `usuarioId`), las que no tienen filtro y las pendientes de confirmar **solo se avisa**: podrían ser de otra persona.
3. **Borrar sus archivos** `<sub>/` en los buckets de tickets e importaciones (`DeleteObjects` por lotes de 1.000; los buckets no tienen versionado).
4. **Borrar sus ítems por rondas**: `Query` de la partición y `BatchWriteItem` por lotes de 25, esperando 20 s entre rondas, hasta ver la partición vacía **dos veces seguidas**. Si tras 10 rondas sigue habiendo ítems, `BorradoIncompleto`.
5. **Verificación final** (revisión de arquitectura de la etapa 9, B1): esperar **5 minutos** y volver a mirar ítems **y archivos**. Los reintentos asíncronos de Lambda llegan al minuto y a los 2 minutos de un fallo: un `TransaccionSolicitada` que falló durante el borrado volvería a crear el `TX#` (su guarda `TXID#` ya no existe), y una subida con el token que aún vale dejaría una foto. Si aparece algo, se borra y se verifica otra vez, hasta 3 verificaciones; si sigue apareciendo, `BorradoIncompleto` sin borrar la cuenta.
6. **Borrar la cuenta**, lo último: si algo falla antes, la cuenta sigue ahí (desactivada) y el borrado se puede repetir entero. Todo es idempotente.
7. **Avisar** de lo que no se puede borrar por persona: las colas del proyecto con mensajes pendientes, **también las de trabajo** (`finanzas-solicitudes-transacciones`, `finanzas-tickets-subidos`: sus mensajes escribirían después), que descubre por el prefijo `finanzas-`; y las suscripciones no propias, también las de filtro **no estándar** (`{"usuarioId":[{"exists":true}]}`, que recibiría los avisos de todos; revisión de seguridad, R1). Siempre recuerda que `finanzas-idempotencia` caduca sola.
8. **Repetir la simulación más tarde** (procedimiento obligatorio): el informe da la hora exacta, **1 h** después (caduca el último access token de la persona) y **24 h** después (acaban los reintentos de EventBridge hacia los consumidores). Debe decir que no hay nada; si encuentra algo, se repite el borrado. Los mensajes de esa persona en las colas de fallidos **no se reinyectan**.

## Alternativas descartadas
- **Una Lambda con su API**: un rol con permiso para borrar los datos de todos, expuesto a internet, para una operación que se hace a mano unas pocas veces.
- **Un evento `UsuarioBorrado` que cada contexto consuma**: respeta la propiedad de ítems, pero son 8 consumidores nuevos y no resuelve S3, SNS ni Cognito. Para una app de pocas personas no compensa.
- **Parar el mapeo de Streams del publicador durante el borrado**: evitaría los ítems que escriben los proyectores, pero afecta a todas las personas, y el stream solo guarda 24 h.
- **Borrar la cuenta lo primero**: si algo fallara después, quedarían datos sin una cuenta con la que encontrarlos fácilmente.
- **Dar de baja cualquier suscripción que mencione el `sub`**: borraría la del propietario ampliada para una prueba (ADR 0022).

## Consecuencias y limitaciones conocidas
- **El access token ya emitido sigue valiendo hasta que caduca** (60 minutos en el cliente de la web, `finanzas-web`; 15 en el de pruebas): el authorizer JWT de API Gateway lo valida sin preguntar a Cognito. Se vio en la prueba E2E: un `GET` con el token de antes del borrado dio 200 (con la partición ya vacía). Si la persona estuviera usando la app en ese momento, podría escribir algo después de la verificación final: conviene borrar cuando no la usa, y la simulación de 1 h después lo muestra. Se descartó bajar la validez del token de la web (revisión de seguridad, R3): empeora la experiencia de todos para un caso que la repetición de la simulación ya cubre.
- **No se borran** (`docs/producto.md`, "Privacidad"): los registros de `finanzas-idempotencia` (la clave es un hash; caducan en 24 h más el retraso del TTL) y los mensajes de las colas de fallidos (4 días). El script avisa de ambos. Desde el mantenimiento 02, también las **copias PITR** de `finanzas-datos` (35 días, ADR 0029): de una restauración nunca se copian ítems de una persona borrada.
- Las pruebas de extremo a extremo que crean datos de `prueba-a` siguen limpiando con `vaciar_particion` y `limpiar_informes`; esta herramienta es para personas.

## Implementación (etapa 9, 13/12/2026)
- Tests: unitarios con dobles (orden, rondas, fallo sin borrar la cuenta, `sub` no válido) y de integración con moto (DynamoDB, S3, SNS y SQS) y con el Stubber de botocore para Cognito (la parte de Cognito de moto necesita `joserfc`, que no usamos).
- Prueba E2E `scripts/probar-borrado.sh` (usuario temporal `prueba-borrado@example.com`): 0 fallos. La simulación contó 24 ítems de 14 tipos sin borrar nada; el borrado quitó **34 ítems en 2 rondas** (10 los escribieron los proyectores tras la primera), la foto, la cuenta, y la partición seguía vacía 30 s después. La baja de la suscripción la cubren los tests de integración.
