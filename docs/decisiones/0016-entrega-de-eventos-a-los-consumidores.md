# 0016: Entrega de eventos a los consumidores

- **Estado:** aceptada
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con la aprobación del usuario (plan de la etapa 5, bloque D)

## Contexto
El ADR 0015 decide cómo **sale** un evento (outbox por Streams hacia el bus `finanzas-eventos`) y el ADR 0017 cómo lo **aplica** informes (copias con `versionTx`, lápidas y recálculo). Quedaba decidir cómo **llega** cada evento del bus a su consumidor y qué pasa cuando no llega:

- EventBridge invoca a Lambda de forma **asíncrona**. Hay dos capas de reintentos: la de la regla (entregar el evento a Lambda) y la de Lambda (ejecutar la función).
- Un evento que no se entrega o que falla siempre no debe perderse en silencio. Pero, a diferencia de la cola de fallidos del mapeo de Streams (ADR 0015), aquí el mensaje lleva el **evento completo, con importes y categorías** de una persona.
- La cuenta solo tiene 10 de concurrencia de Lambda y no se puede reservar (`docs/estado.md`).

## Decisión

### 1. Una regla, un destino y una cola de fallidos por consumidor
- Cada consumidor tiene **su** regla en `finanzas-eventos`, con un patrón que solo deja pasar lo que consume. Para informes son `source = finanzas.transacciones` y los tres `detail-type` de transacción (`infra/eventos/patron-transacciones.json`).
- Cada consumidor tiene **su** cola `…-fallidos`. Así un fallo se ve en la cola del consumidor que falla, cada rol solo puede escribir en la suya, y la política de cada cola solo admite su regla (`aws:SourceArn`).

### 2. Dos capas de reintentos, las dos con salida a la cola
- **Regla → Lambda** (`RetryPolicy`): 185 intentos durante 24 h (los valores por defecto de EventBridge). Cubre los fallos de **entrega**: *throttling* por falta de concurrencia, un permiso que falta o la Lambda que no existe. Si se agotan, `DeadLetterConfig` lleva el evento a la cola.
- **Lambda** (`put-function-event-invoke-config`): 2 reintentos y 1 h de edad máxima. Cubre los fallos **de la función** (un error de DynamoDB, `DemasiadosConflictos`, un evento que no cumple el contrato). Si se agotan, el destino `OnFailure` lleva el evento a la cola.
- Repetir es seguro: los consumidores son **naturalmente idempotentes** y toleran el desorden (ADR 0017), así que un reintento nunca suma dos veces.

### 3. Sin ítems `EVENTO#` en los consumidores de la etapa 5
Ni los proyectores de informes ni el contador de usos (ADR 0018) registran el `idEvento` procesado. Sus escrituras condicionales por `versionTx` ya descartan lo repetido y lo atrasado, y el recálculo es idempotente. `EVENTO#<consumidor>#<idEvento>` queda para un consumidor futuro que no lo sea (por ejemplo, uno que envíe un email).

### 4. Las colas de fallidos guardan datos de personas: poco tiempo y cifradas
- **SSE-SQS** (gratis, clave de AWS: sin KMS propio, CLAUDE.md "Coste").
- **Retención de 4 días** (la de por defecto). Basta para ver un fallo y reprocesarlo, y no conserva importes más de lo necesario. La del publicador es de 14 días porque solo guarda metadatos (ADR 0015).
- **Reprocesar** un mensaje es publicarlo de nuevo en el bus (`put-events` con su `detail`). Es seguro por la idempotencia, salvo un mensaje de más de 30 días, que podría resucitar algo borrado al haber caducado su lápida (ADR 0017): esos se revisan antes. Como alternativa está la migración 0002, que recalcula todo.

## Alternativas descartadas
- **Una sola cola de fallidos para todos los consumidores:** menos recursos, pero un fallo no diría de qué consumidor es, y todos los roles necesitarían escribir en la misma cola.
- **Sin cola de fallidos** (solo reintentos): un evento que falla siempre desaparecería sin rastro, y el resumen quedaría mal sin que nadie lo supiera hasta la siguiente edición de ese mes.
- **Una cola SQS entre el bus y la Lambda** (EventBridge → SQS → Lambda con su mapeo): da control de lotes y concurrencia, pero son más piezas y una cola más con datos de personas. Con el volumen previsto, la invocación asíncrona basta.
- **Retención larga (14 días) en las colas de los consumidores:** más margen para reaccionar, a cambio de conservar importes y categorías más tiempo. Se prefiere poco tiempo y reprocesar o recalcular.
- **Registrar el `idEvento` (`EVENTO#`) en todos los consumidores "por si acaso":** una escritura más por evento, y un ítem más que borrar en `borrar-usuario.sh`, sin ganar nada sobre la idempotencia natural.

## Consecuencias
- Cada consumidor nuevo trae la misma lista de recursos: regla, destino con DLQ, permiso de invocación, configuración asíncrona, cola con su política y `sqs:SendMessage` en su rol. Está en `docs/comandos/etapa-5.sh`, D3.
- Una cola de fallidos con mensajes es una alarma que, de momento, solo se ve mirándola (la prueba E2E comprueba que están vacías). Una alarma de CloudWatch sobre `ApproximateNumberOfMessagesVisible` queda pendiente (`docs/estado.md`).
- Con 10 de concurrencia sin reservar, un pico podría hacer *throttling* de los proyectores. Los reintentos de la regla (24 h) lo absorben sin perder eventos.
