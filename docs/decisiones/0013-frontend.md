# 0013: Frontend

- **Estado:** aceptada
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con la aprobación del usuario (los tokens en `sessionStorage`, el 2026-12-06)
- **Modificada por:** ADR 0034 (enmienda "Tema como paleta completa", mejora 03, propuesta el 15/12/2026)

## Contexto
La etapa 4 trae la web: el "registro en 5 segundos" desde el móvil. `docs/arquitectura.md` fija React + Vite + TypeScript y `aws-amplify` solo para Auth, sin Amplify Hosting. Quedaban por decidir:
- las versiones y cómo se fijan;
- cómo conoce la web el contrato de la API;
- dónde viven los tokens;
- cómo llega la configuración;
- cómo se evita duplicar un registro con un doble toque o un reintento.

## Decisión
1. **Pila y versiones exactas** (sin `^`, como `==` en el backend):
   - React 19.3, Vite 8.4, Vitest 5.1, ESLint 10 con `typescript-eslint` 8.74 en modo estricto con tipos, y `aws-amplify` 6.22.
   - **TypeScript 5.9.3, no 7.0:** `typescript-eslint` solo admite hasta la 6.0 y `openapi-typescript` exige la 5. Se sube cuando las dos lo admitan.
   - `package-lock.json` en Git; se instala con **`npm ci`**, que respeta el lock y sus hashes y nunca lo cambia.
   - `.npmrc` con **`ignore-scripts=true`**: ningún paquete ejecuta código al instalarse (cadena de suministro). Ninguna dependencia lo necesita.
2. **Cliente tipado desde el contrato:**
   - `openapi-typescript` genera `src/api/esquema.d.ts` desde `contratos/api/openapi.yaml` **antes de cada `lint`, `test` y `build`**. No se commitea: nunca se desfasa del contrato, y un cambio del contrato que rompa la web no compila.
   - Las peticiones van con `openapi-fetch`, un envoltorio fino de `fetch`, con un *middleware* que añade `Authorization: Bearer <access token>`.
   - Descartado `openapi-generator`: genera mucho código que habría que revisar y mantener.
3. **Idempotencia y bloqueo optimista en el cliente** (CLAUDE.md 3.5, ADR 0009):
   - El `id` de la transacción y su `Idempotency-Key` se preparan **antes** del primer intento y se repiten en cada reintento.
   - Se reintentan los fallos de red (sin respuesta), con 300 y 600 ms de espera, 3 intentos en total. En las altas, además, el 409 `peticion-en-curso` (un reintento que encuentra la primera petición aún guardándose), con 1 y 2 s de espera y la misma clave: al final llega la respuesta de la primera.
   - Un **412 tras un reintento** relee con `GET`: si lo guardado es la versión siguiente con lo que se envió, era nuestra edición. La comparación es prudente: ante la duda, se trata como conflicto y la persona decide.
   - Un **404 tras un reintento** de un borrado es nuestro propio borrado.
   - En el primer intento, un 412 o un 404 son lo que dicen.
4. **Doble toque** (paso 6):
   - Cada botón de plantilla tiene preparados su `id` y su clave. Mientras su petición está en curso, el botón queda desactivado y un segundo toque reutiliza los mismos valores.
   - Después del éxito se preparan otros nuevos, para que el siguiente toque sea otro movimiento.
   - Probado contra AWS: dos `POST` a la vez con la misma clave dejan una sola transacción (`scripts/probar-api-plantillas.sh`).
5. **Tokens en `sessionStorage`**, no en `localStorage` (por defecto de Amplify), con `cognitoUserPoolsTokenProvider.setKeyValueStorage`:
   - Mueren al cerrar la pestaña.
   - Un XSS los vería mientras la pestaña está abierta, pero no días después.
   - ESLint prohíbe `localStorage` en nuestro código, también como `window.localStorage` o `globalThis.localStorage`.
   - Cerrar sesión es **global**: revoca también el refresh token en Cognito.
6. **Autenticación detrás de un puerto** (`autenticacion/servicio.ts`):
   - Las pantallas dependen de `ServicioAuth`, no de Amplify, y se prueban con un servicio falso.
   - Solo `autenticacion/amplify.ts` importa `aws-amplify`.
   - Atiende los retos `NEW_PASSWORD_REQUIRED` (primera entrada) y TOTP; cualquier otro reto no deja entrar.
   - Activar el MFA muestra la clave y un enlace `otpauth://`, **sin código QR**, para no añadir una dependencia.
7. **Configuración por variables de entorno** (`VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENTE_ID`):
   - Vite las incrusta al compilar y la web las valida al arrancar.
   - `scripts/config-frontend.sh` las lee de AWS con comandos de solo lectura. No hay archivos `.env` ni valores puestos a mano.
   - Son IDs públicos: van dentro de la web que descarga cualquier navegador.
8. **Preparada para una CSP estricta** (paso 7):
   - `index.html` sin scripts ni estilos en línea, y un único script de módulo, del mismo origen.
   - El bundle no usa `eval` ni `new Function`.
   - ESLint prohíbe `dangerouslySetInnerHTML`, asignar `innerHTML`/`outerHTML`, `insertAdjacentHTML` y `document.write`: el texto de las personas (notas, nombres) se pinta siempre como texto (revisión de seguridad de la etapa 2, R8).
9. **Formularios** (guías de Modern Web Guidance):
   - `autocomplete` para el gestor de contraseñas (`username`, `current-password`, `new-password`).
   - `inputmode="numeric"` y `autocomplete="one-time-code"` para el código.
   - `enterkeyhint`.
   - Botones de al menos 44 px.
   - El botón se desactiva **mientras** se envía, no para bloquear la validación.

10. **Pantallas del paso 6:**
    - **Inicio:** botones de plantilla (un toque registra con `origen = PLANTILLA`; sin importe, abre el formulario relleno), formulario rápido (hoy, variable y el último método usado del mes) y lista del mes (filtros por etiqueta y método, aviso de `truncado`, borrar con confirmación).
    - **Plantillas:** crear (idempotente), editar (`If-Match`) y borrar; con 30, no deja crear otra.
    - **Confirmaciones** con `<dialog>` nativo y `showModal()`: el navegador da el foco, `Esc`, el fondo inerte y devuelve el foco; el foco empieza en "Cancelar".
    - **El envío idempotente** (`comun/useEnvioIdempotente`) **conserva `id` y clave ante la duda**: tras un fallo de red, un 409 `peticion-en-curso`, un 5xx, un 429 o un 400. La API no guarda las respuestas de error (ADR 0009), así que tras un 400 la misma clave sirve con el cuerpo corregido, y tras los demás no se sabe si se guardó. Solo prepara otros cuando están **gastados**: tras un éxito, tras un 422 (la clave ya se usó con otro cuerpo, así que aquello sí se guardó: "ya se había registrado, revisa la lista") o tras un 409 `conflicto` (el id ya existe). Tras cualquier error, la pantalla **recarga la lista**, para que se vea si en realidad se guardó.
    - *Corrección de la revisión de arquitectura de la etapa 4 (B1, bloqueante):* la primera versión preparaba otros tras **cualquier** respuesta de error, con la idea, falsa, de que reenviar con la misma clave chocaría con un 422. Con un 409 `peticion-en-curso` o un 5xx tardío, el siguiente toque creaba un **segundo** movimiento.
    - **Entrada** (paso 8, a petición del usuario): botón "Mostrar" en los campos de contraseña (conmutador con `aria-pressed`; el campo empieza siempre oculto) y, por eso, la contraseña nueva ya no se pide dos veces (Modern Web Guidance: "Don't double up inputs"). **"¿Has olvidado tu contraseña?"** con `resetPassword` y `confirmResetPassword` de Cognito: código al email verificado; el mensaje no dice si la cuenta existe (`PreventUserExistenceErrors`). Una trampa encontrada por un test: dos formularios en la misma posición de un `? :` comparten los `<input>` si no llevan `key`, y el email acababa en el campo del código.
    - **Editar un movimiento** queda fuera del paso 6: la etapa no lo pide (pendiente en `docs/estado.md`).
    - **El método también en los ingresos** (decisión del usuario, 2026-12-07): el modelo lo exige y sirve para los totales por método (cobrar en efectivo o por Bizum cambia el dinero de cada sitio, `docs/producto.md`, 7). En un ingreso se pregunta "Cómo lo recibes" y, por defecto, es transferencia. El "último método usado" sale del último **gasto**. Un método elegido a mano se respeta al cambiar de tipo. Descartado hacerlo opcional en los ingresos: cambiaría contrato, dominio y validación, y se perdería el caso del efectivo cobrado en mano.
    - **Límite conocido** (revisión de arquitectura de la etapa 4, ya descrito en el ADR 0009): conservar el `id` tras un 5xx no protege si, entre un intento y otro, cambia la **fecha** (la persona la cambia en el formulario, o un botón de plantilla se reintenta pasada la medianoche). La clave de DynamoDB es fecha + id, así que podría quedar el mismo movimiento en dos días. Solo pasa si la primera escritura se aplicó y Powertools no la dio por terminada. Se acepta por rarísimo.
    - Un **409 `conflicto`** en el formulario rápido se trata como un éxito: casi siempre es nuestro intento anterior, ya guardado. Se vacían los datos y la lista lo enseña.

## Alternativas descartadas
- **Tokens en memoria** (sin almacenamiento): lo más seguro, pero obliga a entrar en cada recarga, y en el móvil la pestaña se recarga a menudo.
- **Tokens en una cookie `HttpOnly`:** fuera del alcance de un XSS, pero exige un backend que haga de intermediario con Cognito (un BFF) o el login gestionado con dominio propio, que está prohibido (Route 53).
- **Commitear `esquema.d.ts`:** se vería el cambio de tipos en cada PR, pero puede desfasarse del contrato si alguien olvida regenerarlo.
- **Un router (`react-router`):** tres vistas (Inicio, Plantillas, Mi cuenta) se cambian con estado. Sin rutas, CloudFront tampoco tiene que reescribir ninguna (paso 7). Se valorará si la web crece.
- **Un "toast" flotante para el aviso de registro:** Modern Web Guidance desaconseja los toasts por lo difícil que es hacerlos accesibles y propone un aviso en línea. Se usa una región fija con `aria-live`, que se queda hasta cerrarla o hasta el siguiente aviso. "Deshacer" es un atajo de algo que también se puede hacer desde la lista (borrar).
- **MSW para simular la API en los tests:** con `fetch` inyectable, un `fetch` falso de 50 líneas basta y no añade otra dependencia.

## Consecuencias
- `make lint` y `make test` incluyen el frontend; `make instalar` hace `npm ci`. `make frontend-dev` arranca la web contra la API de AWS (CORS ya admite `http://localhost:5173`).
- El hook de calidad pasa ESLint en cada archivo `.ts`/`.tsx` que se edita.
- El bundle ocupa unos 111 kB comprimido, la mayor parte de Amplify. Aceptable; si crece, se puede cargar Auth por partes.
- **El doble toque tiene dos defensas.** React desactiva el botón antes del siguiente clic, y el *hook* devuelve la misma promesa si llega otro envío con uno en vuelo. Una prueba de mutación mostró que el test de la pantalla solo probaba la primera: el *hook* tiene sus propios tests.
- Los tests de las pantallas usan una **API falsa en memoria** (`src/pruebas/apiFalsa.ts`) con idempotencia, bloqueo optimista y filtros como la real. No sustituye a la prueba de extremo a extremo contra AWS.
- **Riesgo aceptado: abuso de "He olvidado mi contraseña"** (revisión de seguridad de la etapa 4, R5). La petición no necesita sesión y los emails salen del cupo diario pequeño de `COGNITO_DEFAULT`, compartido por toda la cuenta. Alguien que conozca un email podría llenar ese buzón y agotar el cupo del día, y entonces no saldrían invitaciones ni otras recuperaciones. Cognito ya limita estas peticiones por usuario y no hay coste. Si pasa, se espera al día siguiente y se reenvía con `admin-create-user --message-action RESEND`.
- **Trusted Types**: decidido en el paso 7 (ADR 0014): activado y comprobado en Safari. Restringir además las políticas (`trusted-types 'none'`) queda pendiente en `docs/estado.md` (revisión de seguridad de la etapa 4, R2). *(Texto original de esta viñeta:)* Queda para el paso 7 decidir **Trusted Types** en la CSP: React solo usa `innerHTML` para `dangerouslySetInnerHTML` (prohibido por ESLint) y para crear elementos `<script>` (no lo hacemos), pero hay que probarlo en el navegador.

## Enmienda (etapa 7, 09/12/2026): tema de color y la única excepción a `localStorage`
Decidida por el usuario (opción A: en el dispositivo; y la excepción acotada a `localStorage`).

- **Qué:** en "Mi cuenta", la persona elige el color de la app: **verde** (el de siempre), **rosa** o **azul**. Solo cambia `--acento` (`:root[data-tema=…]` en `estilos.css`), en claro y en oscuro. Contraste comprobado de los seis colores con el fondo y con el gris de las listas: 5,5:1 o más (WCAG pide 4,5:1), porque el acento es texto (ingresos) y fondo de botones con texto. Botones de radio nativos con el nombre del color en texto y una muestra con `forced-color-adjust: none` (en alto contraste, la muestra es información).
- **Dónde se guarda:** en `localStorage` de este dispositivo (`src/tema/tema.ts`). Es una preferencia visual, no un dato de la persona. `main.tsx` la aplica **antes** de pintar la app (sin script en línea en `index.html`, por la CSP), así que no parpadea el verde.
- **La excepción al punto 5:** la prohibición de `localStorage` protege los **tokens** (que sigan en `sessionStorage`). ESLint la mantiene en todo el código salvo en `src/tema/tema.ts`, que puede usar `window.localStorage` (no a secas, ni por `globalThis` o `self`) para una sola clave, `finanzas-app.tema`, cuyo valor se valida al leer contra la lista de tres (cualquier otro, o un almacenamiento que falla, da el verde). Los tests usan un almacenamiento en memoria (`src/pruebas/almacenEnMemoria.ts`).
- **Alternativas descartadas:** `sessionStorage` (el color se olvidaría al cerrar la pestaña); un atributo `custom:tema` en Cognito o una ruta de preferencias (seguiría a la persona entre dispositivos, pero con cambios en AWS, un atributo que no se puede borrar del User Pool y un parpadeo del verde al cargar). Si algún día hace falta entre dispositivos, se pasa a una de estas sin tirar el selector.

## Enmienda (mejora 03, 15/12/2026): tema como paleta completa
Estado: **aceptada** (15/12/2026), junto al ADR 0034. Sustituye la frase "Solo cambia `--acento`" de la enmienda anterior.

- **Qué cambia:** el tema ya no es solo el acento. Cada tema fija un **tono** (`--h`: verde 160, rosa 355, azul 260) y el croma del acento en claro y en oscuro, y de ahí salen **todos** los colores de la app (fondo, superficies, texto, texto secundario, acento, texto sobre el acento, líneas y series de los gráficos) con `oklch()`, `light-dark()` y `color-mix()`. El rojo de error y el ámbar del distintivo de staging no dependen del tema. Valores y reglas: ADR 0034 y `docs/v2/03-interfaz.md`, sección 3.1.
- **Contraste:** ya no se comprueba a mano para seis colores, sino con un test que lee `estilos.css` y calcula cada par en uso en los 6 casos (3 temas × 2 modos): texto ≥ 4,5:1 y elementos gráficos ≥ 3:1.
- **Muestras del selector:** dejan de llevar sus colores escritos a mano. Comparten regla con los parámetros de su tema y calculan el acento con la misma expresión, así que no se pueden separar de la paleta. Siguen con `forced-color-adjust: none`.
- **Lo que no cambia:** dónde se guarda (`localStorage`, clave `finanzas-app.tema`), los tres valores (`verde`, `rosa`, `azul`), la validación al leer, `data-tema` en `<html>`, que `main.tsx` lo aplique antes de pintar (sin script en línea, por la CSP) y la excepción acotada de ESLint para `src/tema/tema.ts`. Mantener la clave y los valores permite volver a `v1.0.0` sin perder la preferencia: la v1 solo cambia el acento con los mismos valores.
- **Alternativas descartadas:** paletas escritas a mano por tema y modo (seis paletas que mantener y revisar a ojo); más temas o un selector de color libre (cada tono nuevo exige comprobar el contraste y la gama sRGB; con tres basta); un selector de modo claro u oscuro (el modo sigue al sistema; queda fuera de la mejora 03).
- **Consecuencias:** cambiar de tema cambia el aspecto de toda la app, no solo los botones. Añadir un tema es añadir una regla con tres números y comprobar que el test de contraste sigue en verde.
