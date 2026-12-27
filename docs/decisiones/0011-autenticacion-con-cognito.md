# 0011: Autenticación con Cognito

- **Estado:** aceptada
- **Ver también:** ADR 0041 (la regla "ningún cliente puede escribir el email" se perdió con el ADR 0030 y se recuperó)
- **Fecha:** 2026-12-03
- **Sustituye:** la decisión 7 del ADR 0008 (identidad temporal `x-usuario-prueba`)

## Contexto
Hasta la etapa 2, la API identificaba al usuario con la cabecera `x-usuario-prueba`: cualquiera con la URL y un UUID podía escribir (ADR 0008). La etapa 3 pone autenticación real. Condiciones de partida:
- La usarán el propietario y unas pocas personas cercanas, con sus datos financieros.
- Plan gratuito: nada de pago sin preguntar (CLAUDE.md, "Coste").
- Sin auto-registro: los usuarios los crea el administrador (CLAUDE.md, "Seguridad").
- El usuario sale **siempre** del token: `requestContext.authorizer.jwt.claims.sub`.

Quedaban por decidir el plan de Cognito, los clientes y sus flujos, qué token se envía a la API, dónde se valida, el MFA, la política de contraseñas, cómo se prueban los tokens desde la CLI y si IAM puede aislar los datos de cada persona.

## Decisión
1. **User Pool `finanzas-usuarios` en el plan Lite.** Incluye todo lo que usamos (SRP, `admin-create-user`, JWT, TOTP) y 10.000 usuarios activos al mes gratis. Si no se indica, los pools nuevos nacen en Essentials.
2. **Cuentas:**
   - Login con el **email** como nombre de usuario, **sin distinguir mayúsculas** (`CaseSensitive=false`).
   - Solo las crea el administrador (`AllowAdminCreateUserOnly`), con una invitación en español que lleva la contraseña temporal (válida 7 días; **3 desde la etapa 4**, revisión de seguridad de la etapa 3) y, desde la etapa 4, la dirección de la web.
   - **El email solo lo cambia el administrador** (`admin-update-user-attributes`): ningún cliente puede escribirlo (decisión 5). Además, un email nuevo no sustituye al viejo hasta verificarse (`AttributesRequireVerificationBeforeUpdate`), pero eso solo protege frente a un email mal escrito: el código va al email **nuevo**, así que quien tuviera el token y pudiera escribir el atributo lo verificaría él mismo y se quedaría la cuenta con "he olvidado mi contraseña" (revisión de seguridad de la etapa 3).
   - Recuperación solo por email verificado. Emails con `COGNITO_DEFAULT` (sin SES).
   - Protección contra borrado del pool.
3. **Contraseñas** (decisión del usuario): mínimo **8 caracteres**, con mayúscula, minúscula y número. Los símbolos no son obligatorios.
4. **MFA `OPTIONAL`, solo TOTP** (decisión del usuario). Nunca SMS, que cuesta dinero. No está activado en ninguna cuenta, tampoco en la del propietario: cada persona podrá activarlo en la suya.
5. **Dos App Clients, sin secreto:**
   - **`finanzas-web`** (el del frontend): público, solo `ALLOW_USER_SRP_AUTH` y `ALLOW_REFRESH_TOKEN_AUTH`, para que la contraseña no viaje.
     - `PreventUserExistenceErrors`: el login no revela qué emails tienen cuenta.
     - Revocación de tokens activada.
     - Access e ID token de 60 min; refresh de 30 días.
     - Lee `email` y `email_verified`; solo escribe `locale`, un atributo inofensivo. La lista tiene que ser explícita: si se omite `WriteAttributes`, Cognito deja escribir **todos** los atributos estándar. Sin OAuth: el formulario será propio (etapa 4).
   - **`finanzas-pruebas`** (tokens desde la CLI para la prueba E2E): solo `ALLOW_ADMIN_USER_PASSWORD_AUTH` y refresh.
     - Ese flujo exige credenciales IAM (`cognito-idp:AdminInitiateAuth`), así que el ID del cliente no basta para usarlo.
     - Tokens de 15 min; refresh de 60 min, el mínimo. Los mismos atributos que `finanzas-web` (solo escribe `locale`).
6. **Authorizer JWT de HTTP API** (`finanzas-cognito`) en las 5 rutas. En HTTP API se asigna **ruta a ruta**, y se comprueba con `get-routes`.
   - Lee el token de `Authorization` (`Bearer <token>`).
   - Valida la firma con las claves públicas del pool (JWKS del `Issuer`), el emisor, el cliente (`aud` en el ID token, `client_id` en el access token, contra los dos clientes) y la caducidad.
   - Sin token, o con uno inválido, responde 401 `{"message":"Unauthorized"}` **sin invocar la Lambda**.
7. **La API recibe el access token, no el ID token.** El access token es el que está pensado para llamar a APIs y no lleva el email: llegan menos datos personales a la Lambda.
   - Como el ID token también lo firma el pool y pasa el authorizer, la Lambda comprueba además `token_use == "access"`.
   - También comprueba que el `sub` tenga forma de UUID canónica (minúsculas y con guiones), porque acaba en la clave `USER#<sub>`.
   - Si algo falla, responde 401 en `problem+json` y deja un aviso en los logs (`Identidad rechazada`) con el **motivo** (`sin-claims`, `token-use` o `sub`), nunca con el valor del claim (CLAUDE.md 3.6).
8. **No se exige UUID v4 en el `sub`.** Los `sub` reales del pool son de versión 7, y alguno ni siquiera tiene la variante del RFC (comprobado con los usuarios de prueba). Exigir v4 habría dejado fuera a usuarios legítimos.
9. **La identidad vive en `compartido/identidad.py`** (`usuario_de_claims`), porque la necesitan igual todas las Lambdas de API de todos los contextos.
   - No importa nada de AWS.
   - La cabecera `x-usuario-prueba` desaparece del código, del contrato (que pasa a `bearerAuth`) y de CORS (que añade `authorization`).
10. **Sin `LeadingKeys` por usuario en IAM.** La Lambda usa un único rol para todos los usuarios, así que IAM no sabe qué persona está detrás de cada petición.
    - La variable `${cognito-identity.amazonaws.com:sub}` solo existe cuando quien llama tiene credenciales de un **Identity Pool**, y no lo usamos.
    - El aislamiento lo garantiza el código: la PK se construye con el `sub` del token y con nada más.
    - Lo vigilan los tests de integración y la prueba E2E: B recibe 404 al leer, editar o borrar lo de A, y no lo ve en su listado.
11. **Usuarios de prueba** `prueba-a@example.com` y `prueba-b@example.com` (dominio reservado, RFC 2606):
    - Creados con `SUPPRESS`: sin email.
    - Sin `email_verified`, para que nadie pueda recuperar su contraseña.
    - El script E2E les pone una **contraseña aleatoria en cada ejecución**, que solo vive en una variable. Al salir cierra sus sesiones (`admin-user-global-sign-out`).
    - No hay ningún secreto guardado en ninguna parte.

## Alternativas descartadas
- **Plan Essentials o Plus.** Essentials añade el login gestionado y el acceso sin contraseña, que no usamos. Plus (detección de credenciales filtradas, autenticación adaptativa) es de pago.
- **Login gestionado de Cognito** (Hosted UI): exige un dominio y flujos OAuth. El formulario propio con Amplify basta, y lo controlamos nosotros.
- **`USER_PASSWORD_AUTH` en el cliente web** para sacar tokens desde la CLI: debilitaría el cliente público.
- **`pycognito` para hacer SRP en las pruebas:** una dependencia más solo para pruebas.
- **Secreto en `finanzas-pruebas`:** el flujo ya está protegido por IAM, y un secreto obligaría a calcular `SECRET_HASH` en cada llamada.
- **Enviar el ID token a la API**: lleva el email (más datos personales en cada petición) y no es para autorizar llamadas, sino para que el cliente sepa quién ha entrado.
- **Un módulo de identidad en `entrada/` de cada contexto**: duplicaría en cada Lambda de API una defensa que debe ser idéntica en todas, y cualquier corrección habría que repetirla.
- **Validar el JWT dentro de la Lambda**, o un authorizer Lambda propio: más código, una dependencia criptográfica, latencia y coste. El authorizer JWT de HTTP API lo hace gratis y antes de invocar nada.
- **`LeadingKeys` por usuario** con un `sts:AssumeRole` por petición y una etiqueta de sesión con el `sub` (`${aws:PrincipalTag/sub}`): latencia de STS en cada petición (o una caché por usuario), un rol más y bastante complejidad. O con un Identity Pool, que cambiaría la arquitectura (ver la decisión 10).
- **MFA obligatorio o por SMS:** el propietario lo prefiere opcional. El SMS cuesta dinero.
- **Contraseñas de 12 caracteres** (la propuesta inicial): el propietario prefirió 8, con mayúscula, minúscula y número.

## Consecuencias
- **Un token revocado sigue valiendo en API Gateway hasta que caduca**, porque el authorizer no consulta a Cognito. Son como mucho 60 minutos con `finanzas-web` y 15 con `finanzas-pruebas`. Cerrar sesión revoca el refresh token, no el access token.
- **Riesgo aceptado:** sin MFA activado, cada cuenta, incluida la del propietario, está protegida solo por una contraseña de 8 caracteres y por el bloqueo temporal de Cognito tras varios intentos fallidos. Lite no detecta credenciales filtradas. Mitigación: cualquiera puede activar TOTP en su cuenta.
- **IAM no impide que un fallo en el código cruce datos entre usuarios** (decisión 10). Toda ruta nueva debe sacar el usuario de `usuario_de_claims` y probar el aislamiento: un test de integración con otro usuario y su comprobación en la prueba E2E.
- `CaseSensitive=false` **no se puede cambiar**: en Terraform, cambiarlo recrearía el pool, y con él todos los usuarios.
- Las peticiones llevan el token en `Authorization`, así que **el evento no se registra nunca** (`log_event=False`). Un test de integración lo vigila: falla si el token aparece en los logs.
- **Lo que permite un access token robado mientras es válido.** Con su scope `aws.cognito.signin.user.admin`, quien lo tenga puede, además de usar la API: activar TOTP con un dispositivo suyo (`AssociateSoftwareToken` + `SetUserMFAPreference`) y dejar fuera al dueño, o borrar la cuenta (`DeleteUser`). En Lite no se puede quitar ese scope. **No** puede cambiar el email (decisión 2) ni la contraseña (`ChangePassword` pide la anterior). Por eso importan la duración corta del token y, en la etapa 4, dónde guarda Amplify los tokens: por defecto `localStorage`, al alcance de un XSS.
- **`finanzas-pruebas` está en la audiencia del authorizer de la única API, la real.** Riesgo aceptado: sus tokens solo se obtienen con credenciales IAM de administrador, que ya tienen acceso total a los datos.
- **El throttling (5/s, ráfaga 10) es de toda la API y se aplica antes del authorizer**: cualquiera con la URL puede agotarlo con peticiones sin token y dejar a los usuarios con 429. No cuesta dinero (los 429 no llegan a la Lambda ni a DynamoDB). Riesgo de disponibilidad aceptado: HTTP API no limita por cliente sin WAF, y WAF está fuera por coste.
- Con `COGNITO_DEFAULT`, Cognito envía como mucho **50 emails al día**. Para invitaciones y recuperaciones de unas pocas personas basta; si se quedara corto, habría que pasar a SES.
- **Etapa 4:**
  - Amplify Auth con `finanzas-web` (SRP).
  - Atender el reto TOTP en el login, y una pantalla para activarlo (`setUpTOTP`).
  - Añadir el dominio de CloudFront a CORS.
- **Etapa 9:** `scripts/borrar-usuario.sh` debe borrar también el usuario de Cognito (`admin-delete-user`).
- **Toda Lambda de API nueva** recibe el authorizer en sus rutas y comprueba lo mismo con `compartido/identidad.py`.
