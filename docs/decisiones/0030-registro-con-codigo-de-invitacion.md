# 0030: Registro con un código de invitación

- **Estado:** aceptada e implementada (mantenimiento 03)
- **Fecha:** 2026-12-13
- **Enmendada por:** ADR 0041 (el alta ya no envía el atributo `email` y el cliente web no puede escribirlo)
- **Decidida por:** el usuario (un solo enlace y un solo código; tope de 8 personas), con el diseño propuesto por Claude
- **Modifica:** CLAUDE.md, sección 4 ("Cognito con auto-registro desactivado; usuarios con `admin-create-user`"). El usuario actualiza CLAUDE.md.

## Contexto
Hasta ahora solo entraba quien el propietario daba de alta con `scripts/invitar-persona.sh`: hay que pedir el email a cada persona y ejecutar el script. El propietario quiere pasar **un solo enlace y un solo código**, el mismo para todas, y que cada persona se dé de alta sola. Abrir el registro sin más dejaría que cualquiera con el enlace creara cuentas, guardara datos y gastara Bedrock a su costa.

## Decisión
1. **Registro abierto en Cognito** (`AllowAdminCreateUserOnly=false`), con verificación del email por código (6 cifras, email en español).
2. **Trigger *Pre sign-up*, `finanzas-pre-registro`:** con `PreSignUp_SignUp` exige:
   - el **código de invitación**, que llega en `validationData` (solo lo ve el trigger, no se guarda en la cuenta);
   - que queden plazas: menos de `MAX_PERSONAS` cuentas (8), contando también las sin confirmar.
   Primero el código y después el tope: quien no tiene el código no sabe nada de las plazas. `PreSignUp_AdminCreateUser` (`invitar-persona.sh`) pasa sin más; cualquier otro origen se rechaza.
3. **El código, solo como hash:** SHA-256 en el parámetro SSM estándar `/finanzas/alta/hash-codigo` (gratis, sin KMS ni Secrets Manager). El código tiene unos 79 bits de azar (`scripts/codigo-invitacion.sh`: 4 grupos de 4 caracteres sin ambiguos), así que no hace falta sal ni un hash lento. Se compara sin mayúsculas ni espacios a los lados, en tiempo constante. Sin parámetro, o con un valor que no es un hash, no entra nadie.
4. **Trigger *Post confirmation*, `finanzas-tras-confirmar`:** con `PostConfirmation_ConfirmSignUp` (no al recuperar la contraseña) suscribe el email a `finanzas-avisos` con el filtro `{"usuarioId": ["<sub>"]}`, el mismo que usan `invitar-persona.sh` y el borrado. Si falla, el error se propaga para que cuente en `AWS/Lambda Errors` (no hay sitio para otra alarma). La alarma `finanzas-lambda-errores` salta con **un solo** fallo de esta Lambda (ver R2, abajo); la cuenta ya está confirmada, y la web toma ese error como un alta hecha. Se arregla con `invitar-persona.sh`, que si la cuenta existe solo crea la suscripción.
5. **Mínimo privilegio:** `finanzas-pre-registro` solo puede `ssm:GetParameter` sobre ese parámetro y `cognito-idp:ListUsers` sobre el pool; `finanzas-tras-confirmar`, solo `sns:Subscribe` sobre `finanzas-avisos` con `sns:Protocol = email`. Permisos de invocación limitados al User Pool (`SourceArn` y `SourceAccount`). Sin X-Ray.
6. **Corte de emergencia:** los dos roles entran en la acción de Budgets (22 roles). `apagar-app.sh` cierra el registro poniendo el prefijo `apagado:` al hash (deja de ser un hash y se rechaza todo); `encender-app.sh` lo quita y el mismo código vuelve a valer.
7. **En la web:** "¿No tienes cuenta? Crear una con tu código de invitación" en la pantalla de entrada, con la nota de privacidad y una casilla obligatoria; después, el código del email. "Ya tengo el código del email" para quien vuelve otro día.
8. **`update-user-pool` y `update-user-pool-client` sustituyen toda la configuración:** sus JSON (`infra/cognito/`) se generan desde `describe-*` cambiando solo lo nuevo, y se comprueba después que no se perdió nada.

## Alternativas descartadas
- **Registro abierto sin más:** cualquiera con el enlace entra.
- **Lista de emails permitidos:** sigue haciendo falta añadir cada email a mano.
- **El código dentro del enlace (`?codigo=...`):** cómodo, pero queda en el historial del navegador y en los logs de CloudFront.
- **Un código por persona:** más seguro, pero el usuario quiere uno solo.
- **El tope en un parámetro SSM:** es una variable de entorno (CLAUDE.md 3.3); cambiarlo es un `update-function-configuration`.

## Consecuencias y riesgos aceptados
- El propietario solo comparte el enlace de siempre y un código. Si el código se filtra, `codigo-invitacion.sh` genera otro y el anterior deja de valer; las cuentas ya creadas siguen.
- **Averiguar si un email ya tiene cuenta:** se asume lo peor (no comprobado, porque haría falta probarlo con el email de una cuenta real): que Cognito comprueba si el usuario existe **antes** de llamar al trigger y responde `UsernameExistsException`, y que entonces cualquiera con el enlace, sin el código, puede saber si un email está registrado. `PreventUserExistenceErrors` no cubre el registro. No tiene un arreglo barato; con 8 personas cercanas, aceptado (revisión de seguridad, R1).
- **Dos altas a la vez** pueden pasar el tope en 1 (se cuenta y después se crea).
- **Las cuentas sin confirmar ocupan plaza** hasta que se borran (`docs/uso.md`).
- Cognito envía como mucho 50 emails al día con su remitente por defecto: sobra para este uso. **Pero** `ResendConfirmationCode` no pide el código de invitación: quien conozca el email de una cuenta sin confirmar podría gastar ese cupo, y dejarían de llegar también los de recuperar la contraseña. Riesgo bajo; por eso las cuentas sin confirmar se borran pronto (`docs/uso.md`) (R4).
- **Las cuentas sin confirmar no caducan solas** (`UnusedAccountValidityDays` solo vale para las que crea el administrador): quien tenga el código podría ocupar las plazas con emails que no controla. Se revisan a mano (`docs/uso.md`) (R5).
- **`ListUsers` no se puede limitar a no devolver emails** con IAM; el código pide `AttributesToGet=[]`. La alternativa sin datos personales (`EstimatedNumberOfUsers` de `DescribeUserPool`) es aproximada y no sirve para un tope de 8 (R7).
- **El hash se guarda 60 s en memoria** de la Lambda (R3): una ráfaga de intentos no lee SSM cada vez. Un código nuevo o `apagar-app.sh` tardan hasta un minuto en aplicarse.
- **Los registros rechazados cuentan como errores de Lambda** (Cognito exige lanzar una excepción para rechazar), y la alarma `finanzas-lambda-errores` mide `AWS/Lambda Errors` de toda la cuenta: unos cuantos intentos con un código malo la disparan y la dejan en ALARM, lo que puede tapar un fallo real (R2). **Decidido (usuario):** la alarma pasa a una expresión (`infra/cloudwatch/alarma-lambda-errores.json`): `IF(errores de tras-confirmar > 0, 10, errores de todas − errores de pre-registro) ≥ 10` en 5 minutos. Usa 3 métricas, así que la cuenta pasa de 10 a 12 "métricas de alarma" (la capa gratuita cubre 10): unos **0,20 $ al mes**, aceptado por el usuario frente a no enterarse de que alguien se ha quedado sin avisos.
- **Contraseña de 8 caracteres como mínimo** con el registro abierto (R6). **Decidido (usuario): se queda en 8**, con mayúscula, minúscula y número; riesgo aceptado.
- Ahora el cliente web puede escribir `email` (el registro lo necesita). La web no ofrece cambiarlo, pero con la API de Cognito una persona podría hacerlo (verificando el nuevo); su suscripción a los avisos seguiría en el email antiguo hasta arreglarla a mano: baja de la antigua y `invitar-persona.sh` con el nuevo (R8).

## Comprobado (13/12/2026)
- Sin código configurado, el trigger rechaza ("El registro no está disponible").
- Alta real de una persona invitada: admitida, cuenta confirmada, suscripción creada con el filtro de su `sub`, y logs sin su email, su `sub` ni el código.
- Tope bajado a 2 con 2 cuentas: la web dijo "no quedan plazas", log `SIN_PLAZAS`, ninguna cuenta nueva.
