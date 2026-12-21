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

## Enmienda (mejora 05, 20/12/2026): el bucket de portabilidad
Estado: **aceptada** (20/12/2026), ADR 0036. Punto 4 añadido el 21/12/2026 (corrección de la revisión aprobada por el usuario; diseño en el plan, sección 18.4). Plan: `docs/v2/05-exportar-datos.md`, secciones 9 y 18.

- **Contexto:** la mejora 05 crea el bucket `finanzas-portabilidad-<sufijo>`, con los archivos de exportación e importación de cada persona bajo `<sub>/` (partes por contexto, el ZIP descargable, la subida y los resultados). Son todos sus datos financieros juntos.
- **Qué cambia:**
  1. El paso 3 del orden ("borrar sus archivos `<sub>/`") incluye **tres buckets**: tickets, importaciones y portabilidad (`BUCKET_PORTABILIDAD` en `scripts/borrar-usuario.sh`, con el mismo valor por defecto que el registro de recursos). La simulación los lista igual que los otros dos y la verificación final (paso 5) también los vuelve a mirar.
  2. Los ítems nuevos (`EXPORT#`, `IMPORTCOMPLETA#`, `PORTSOLTX#`, `PORTCUPO#`) viven en `PK = USER#<sub>`: el borrado por rondas ya los quita sin cambios.
  3. Las colas nuevas `finanzas-*-portabilidad-fallidos` y `finanzas-portabilidad-fallidos` empiezan por `finanzas-`, así que el aviso de colas con mensajes (paso 7) ya las incluye. Sus mensajes solo llevan identificadores (los eventos de portabilidad no llevan datos), salvo los de S3 de la Lambda de archivos (la clave, con el `sub`, sin contenido).
  4. **Parar antes lo que está en curso** (ampliación del 21/12/2026, revisión de la mejora 05). Una importación de portabilidad grande pide hasta 5.000 transacciones durante unos 8 minutos (`finanzas-portabilidad-eventos`) y cada solicitud pasa después por la cola `finanzas-solicitudes-transacciones`, que crea el `TX#` y su guarda. Si el borrado empieza a mitad, las rondas borran lo que ya hay mientras se siguen creando transacciones, y con 10 rondas puede acabar en `BorradoIncompleto` o dejar ítems para la simulación de 1 h. Entre el paso 2 (suscripción) y el 3 (archivos) entra un paso nuevo, **2b**:
     - Borrar primero los ítems `IMPORTCOMPLETA#` de la persona (por el prefijo de la SK: el borrado sigue sin interpretar los ítems). `PedirTransaccionesImportadas` vuelve a leer su importación cada 100 solicitudes y para si ya no existe (ADR 0036, sección 8): como mucho unos 10 s después. Un reintento asíncrono de esa Lambda tampoco hace nada, porque comprueba la importación al empezar.
     - Esperar 30 s (lo que tarda la última solicitud escrita en pasar por el stream, el publicador y EventBridge hasta la cola) y después esperar a que la cola `finanzas-solicitudes-transacciones` tenga **0 mensajes visibles y 0 en vuelo dos veces seguidas**, mirando cada 15 s, con un máximo de 20 minutos. Se usa el puerto `ColasConMensajes` que ya existe (la cola deja de aparecer en su resultado). Si pasan los 20 minutos, `BorradoIncompleto` **antes** de borrar archivos e ítems: la cuenta ya está desactivada y el borrado se puede repetir entero más tarde.
     - La cola es de todas las personas: si otra persona está importando, el borrado espera a que termine. Con pocas personas es aceptable; el informe dice cuánto ha esperado.
     - La simulación (sin `--confirmar`) informa de las importaciones de portabilidad (ya aparecen como tipo `IMPORTCOMPLETA#`) y de los mensajes de la cola, sin esperar.
- **Alternativas descartadas:** confiar en el ciclo de vida de 1 día del bucket (dejaría todos los datos de la persona hasta unos 2 días después de "borrarla", y la verificación final daría falsos "limpio"); un consumidor `UsuarioBorrado` en portabilidad (descartado en general en este ADR). Para el punto 4: **esperar sin parar la importación** (hasta 8 minutos más la cola, y la persona podría confirmar otra con su token aún válido); **leer el estado de cada `IMPORTCOMPLETA#`** para esperar solo a las `CONFIRMADA` (obligaría al borrado a interpretar ítems de un contexto, y borrar el ítem ya basta para pararla); **desactivar la regla o el mapeo de la cola** (afecta a todas las personas).
- **Consecuencias:** cambian `scripts/borrar-usuario.sh`, el adaptador de archivos de `plataforma/borrado` (si la lista de buckets está en el código) y sus tests (unitarios y moto con tres buckets). `docs/producto.md`, "Derecho a borrar", pasa a decir "en los tres buckets". Una fitness function (FF-29 del plan) comprueba que todo bucket de `infra/s3/` con claves `<sub>/` está en el borrado. Por el punto 4 cambian `plataforma/borrado/aplicacion/borrar_usuario.py` (paso 2b, sin puertos nuevos), el informe (segundos de espera) y sus tests; el borrado puede tardar hasta 20 minutos más si hay importaciones de portabilidad en curso. No es una Lambda: no hay que redesplegar nada.
