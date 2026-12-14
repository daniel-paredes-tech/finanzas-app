# 0014: Hosting de la web (S3 + CloudFront)

- **Estado:** aceptada
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con la aprobación del usuario
- **Modificada por el ADR 0032** (14/12/2026), punto 7: además de la identidad humana, despliegan la web los roles `finanzas-github-staging` y `finanzas-github-produccion` desde GitHub Actions (OIDC), y `scripts/deploy-frontend.sh` recibe el destino por variables.
- **Modificada por el ADR 0033** (14/12/2026), punto 8: el CORS de la API y de los buckets de importaciones y tickets admite también el origen de la web de staging. Hay una segunda distribución, con su bucket y su OAC, que usa la misma política de cabeceras.

## Contexto
La web (ADR 0013) es un sitio estático: un `index.html`, un JavaScript y una hoja de estilos con *hash* en el nombre. `docs/arquitectura.md` fija CloudFront delante de un S3 privado con OAC, sin Amplify Hosting. Condiciones:
- plan gratuito;
- sin Route 53 ni dominios (CLAUDE.md, "Coste");
- nada desde la consola web;
- la CSP más estricta que admita la web, porque los tokens viven en `sessionStorage` (ADR 0013) y un XSS podría leerlos.

## Decisión
1. **Bucket `finanzas-web-79d2d087`** en `eu-south-2`, **privado**:
   - Bloqueo de acceso público completo.
   - ACL desactivadas (`BucketOwnerEnforced`).
   - Cifrado SSE-S3 por defecto.
   - **Sin *static website hosting*:** CloudFront lo lee por la API REST de S3, con firma.
   - **Sin versionado:** la fuente de verdad es Git y el despliegue es reproducible.
   - Sufijo aleatorio (CLAUDE.md, "Convenciones").
2. **OAC (Origin Access Control)** `finanzas-web-oac`, SigV4 siempre: CloudFront firma cada lectura al bucket.
   - La **política del bucket** solo permite `s3:GetObject` a `cloudfront.amazonaws.com` con `AWS:SourceArn` igual a **esta** distribución.
   - Validada con Access Analyzer, y AWS la da por **no pública**.
   - Sin `s3:ListBucket`: un archivo que no existe da 403, no un listado.
   - Descartado el OAI (Origin Access Identity), su antecesor: AWS lo considera heredado y recomienda OAC para todo lo nuevo (entre otras cosas, OAI no admite SSE-KMS).
3. **Distribución CloudFront:**
   - HTTPS obligatorio (redirige desde HTTP), HTTP/2 y HTTP/3, IPv6 y compresión.
   - **`PriceClass_100`** (Europa y Norteamérica): basta para personas en España y es la más barata.
   - `index.html` como raíz.
   - Certificado por defecto `*.cloudfront.net`, porque no hay dominio propio. Con él, la versión mínima de TLS la fija CloudFront.
   - **Sin logs estándar**, por coste y privacidad.
4. **Caché:** política gestionada `CachingOptimized`, que respeta el `Cache-Control` de cada objeto:
   - **`assets/*`:** `public, max-age=31536000, immutable`. El nombre lleva el *hash* del contenido: si cambia, es otro archivo, y nunca hay que invalidarlo.
   - **`index.html`:** `no-cache`. Se revalida siempre y apunta enseguida a los *assets* nuevos. Además, cada despliegue invalida `/` e `/index.html` (las 1.000 primeras rutas al mes son gratis).
5. **Cabeceras de seguridad** (política de respuesta `finanzas-cabeceras-seguridad`, `infra/cloudfront/cabeceras-seguridad.json`), siguiendo Modern Web Guidance:
   - **CSP:**
     - `default-src 'none'`, y `script-src`/`style-src` solo `'self'`.
     - `connect-src` solo a la API y a Cognito (`cognito-idp.eu-south-2`).
     - `object-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`, `form-action 'self'` y `upgrade-insecure-requests`.
     - **`require-trusted-types-for 'script'`** (Trusted Types): comprobado en Safari, que lo aplica desde la versión 26. Entrar, registrar, deshacer y borrar funcionan sin errores en la consola. Si React o Amplify escribieran en un sumidero (`innerHTML`...), el navegador lo bloquearía y esa acción fallaría.
   - **`'self'` en lugar de *hashes* o `nonce` con `'strict-dynamic'`,** que es lo que prefiere la guía. Las listas de orígenes se saltan con JSONP, redirecciones abiertas o contenido de usuarios en el origen permitido. Aquí el origen solo sirve nuestros archivos con *hash*, sin nada de eso, así que `'self'` no se puede aprovechar. Un `nonce` exigiría generar el HTML en cada petición (no hay servidor). Los *hashes* de scripts externos necesitan el atributo `integrity` y no los admiten todos los navegadores.
   - **HSTS** de un año, sin `includeSubDomains` ni `preload`: el dominio padre (`cloudfront.net`) no es nuestro.
   - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y `Referrer-Policy: strict-origin-when-cross-origin`.
   - `Permissions-Policy` sin cámara, micrófono, geolocalización, pagos ni USB. La foto de un ticket (etapa 8) usa un `<input type="file">`, que no necesita el permiso de cámara.
   - COOP y CORP `same-origin`, y fuera la cabecera `Server`.
6. **Sin "errores 403/404 → `/index.html`"** (cambio respecto a `docs/etapas.md`, aprobado por el usuario):
   - Ese truco sirve a las SPA con rutas en la URL, y esta no tiene *router* (ADR 0013).
   - Con él, un *asset* que falta devolvería HTML con un 200, y el error sería confuso.
   - Si algún día hay rutas, se añade.
7. **Despliegue con `scripts/deploy-frontend.sh`:**
   - Lee de AWS la configuración, el bucket y la distribución, sin IDs escritos a mano.
   - Construye, sube primero los *assets* y después `index.html` (nunca apunta a algo que aún no está), borra los *assets* viejos e invalida.
   - Lo ejecuta la identidad humana (`finanzas-admin`), sin roles nuevos.
8. **CORS de la API:** `AllowOrigins` con `http://localhost:5173` (desarrollo) y `https://d2p2v3xreq3qqe.cloudfront.net`.

## Alternativas descartadas
- **S3 con *static website hosting* y bucket público:** más simple, pero el bucket queda abierto, el *endpoint* web de S3 no admite HTTPS y no hay cabeceras de seguridad.
- **Amplify Hosting:** lo hace todo, pero oculta justo lo que el proyecto quiere aprender, y `docs/arquitectura.md` lo excluye.
- **Una función de CloudFront para las cabeceras:** las políticas de respuesta lo hacen sin código y sin coste por invocación.
- **Dominio propio con ACM:** prohibido (Route 53 y dominios, CLAUDE.md).

## Consecuencias
- La web está en `https://d2p2v3xreq3qqe.cloudfront.net`. Si se recrea la distribución, cambia el dominio: hay que actualizar el CORS de la API y la CSP no (la CSP no nombra el dominio de la web).
- **Cambiar la API o la región obliga a cambiar `connect-src`** en `infra/cloudfront/cabeceras-seguridad.json` y en la política. Una URL nueva que no esté ahí falla con un error de CSP en la consola, no en silencio.
- Las etapas que añadan peticiones a otros orígenes deben añadirlos a `connect-src`: subir fotos a S3 con URL prefirmada (etapa 8) o importaciones (etapa 6).
- **Comprobado en el navegador (2026-12-07):** la web funciona desde CloudFront en el ordenador y en el móvil, con todas las cabeceras (`curl -I`), Brotli en el JavaScript (de 396 a 111 kB), HTTP → HTTPS (301), el bucket directo y un archivo inexistente con 403, y el CORS del nuevo origen comprobado por `probar-api-transacciones.sh` (`WEB_ORIGEN`).
- **Riesgos aceptados** (revisión de seguridad de la etapa 4):
  - **TLS mínimo (R8):** con el certificado por defecto `*.cloudfront.net` no se puede fijar `MinimumProtocolVersion`. Un certificado propio exige dominio y Route 53, que están prohibidos.
  - **CORS con `http://localhost:5173` (R4):** sigue admitido para desarrollar. El riesgo es bajo: cualquier petición necesita un access token, y los tokens viven en el `sessionStorage` del origen de CloudFront, que una web en `localhost` no puede leer. Se puede quitar con `update-api` cuando no se desarrolle.
  - **Trusted Types sin restringir políticas (R2):** con solo `require-trusted-types-for 'script'`, un código podría crear su propia política. Añadir `trusted-types 'none'` exige probar antes en el navegador que ni React ni Amplify crean ninguna. Queda pendiente en `docs/estado.md`.
- En la etapa 10, Terraform importará el bucket, su política, el OAC, la política de cabeceras y la distribución (`docs/registro-recursos.md`). Los archivos de `infra/` ya tienen la configuración.
