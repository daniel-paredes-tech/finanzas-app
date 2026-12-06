# 0013: Frontend

- **Estado:** aceptada
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con la aprobación del usuario (los tokens en `sessionStorage`, el 2026-12-06)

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
   - Solo se reintentan los fallos de red (sin respuesta), con 300 y 600 ms de espera, 3 intentos en total.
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
   - ESLint prohíbe `localStorage` en nuestro código.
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

## Alternativas descartadas
- **Tokens en memoria** (sin almacenamiento): lo más seguro, pero obliga a entrar en cada recarga, y en el móvil la pestaña se recarga a menudo.
- **Tokens en una cookie `HttpOnly`:** fuera del alcance de un XSS, pero exige un backend que haga de intermediario con Cognito (un BFF) o el login gestionado con dominio propio, que está prohibido (Route 53).
- **Commitear `esquema.d.ts`:** se vería el cambio de tipos en cada PR, pero puede desfasarse del contrato si alguien olvida regenerarlo.
- **Un router (`react-router`):** tres pantallas no lo justifican todavía. Se valorará en el paso 6.
- **MSW para simular la API en los tests:** con `fetch` inyectable, un `fetch` falso de 50 líneas basta y no añade otra dependencia.

## Consecuencias
- `make lint` y `make test` incluyen el frontend; `make instalar` hace `npm ci`. `make frontend-dev` arranca la web contra la API de AWS (CORS ya admite `http://localhost:5173`).
- El hook de calidad pasa ESLint en cada archivo `.ts`/`.tsx` que se edita.
- El bundle ocupa unos 111 kB comprimido, la mayor parte de Amplify. Aceptable; si crece, se puede cargar Auth por partes.
- Queda para el paso 7 decidir **Trusted Types** en la CSP: React solo usa `innerHTML` para `dangerouslySetInnerHTML` (prohibido por ESLint) y para crear elementos `<script>` (no lo hacemos), pero hay que probarlo en el navegador.
