# 0033: Staging de la web contra la API de producción

- **Estado:** aceptada (mejora 02)
- **Fecha:** 14/12/2026
- **Decidida por:** el usuario (staging = solo la web, con bucket y CloudFront nuevos, contra la misma API, el mismo Cognito y los mismos datos; sin distintivo visual hasta la mejora 03), con el diseño propuesto por el `arquitecto`. Plan: `docs/v2/02-cicd.md`.
- **Modifica:** ADR 0014, punto 8 (el CORS admite un segundo origen) y `scripts/cors-desarrollo.sh` (mantenimiento 02, C3)
- **Modificada por:** enmienda "Distintivo de staging" (mejora 03, aceptada el 15/12/2026), que sustituye el punto 8

## Contexto
La mejora 03 cambia toda la interfaz. El usuario quiere verla publicada (en el móvil, por HTTPS, con la CSP real) antes de que la usen las demás personas. Una copia completa de la app (API, Lambdas, tablas, Cognito, buckets, colas y programaciones) duplicaría unos 300 recursos, mantenidos a mano con la CLI (ADR 0028), y obligaría a desplegar dos veces cada Lambda. La web, en cambio, es solo un bucket y una distribución.

## Decisión
1. **Staging es solo la web:**
   - bucket privado `finanzas-web-staging-<sufijo>`, con bloqueo público, `BucketOwnerEnforced` y SSE-S3;
   - OAC propio `finanzas-web-staging-oac`;
   - una distribución con la misma configuración que la de producción;
   - política del bucket solo para esa distribución;
   - etiquetas `Etapa=v2-02` y `Contexto=web`.

   El OAC es aparte para poder borrar staging sin tocar nada de producción.
2. **Mismo backend:** la web de staging se construye con los mismos `VITE_*` que la de producción (API `z95mnpns7e`, User Pool y cliente `finanzas-web`), así que el build es el mismo para los dos.
3. **Misma política de cabeceras** (`finanzas-cabeceras-seguridad`): su `connect-src` nombra la API, Cognito y los buckets de subida, no el dominio de la web, así que vale sin cambios.
4. **CORS con el origen de staging** en la API y en los buckets `finanzas-importaciones-48109cfd` y `finanzas-tickets-340cec2e` (las subidas con URL prefirmada salen del navegador).
   - Estado leído el 14/12/2026: los tres admiten solo `https://d2p2v3xreq3qqe.cloudfront.net`.
   - La configuración completa vive en `infra/apigateway/cors.json` (nuevo, igual a la actual más el origen de staging) y en `infra/s3/*/cors.json`.
   - Como `update-api` y `put-bucket-cors` **sustituyen** toda la configuración, se lee antes, se compara, se envía completa y se vuelve a leer.
   - `scripts/cors-desarrollo.sh` lee los orígenes de esos archivos, en lugar de tener el de producción escrito a mano (que, al desactivar, habría borrado el de staging).
5. **Cognito no cambia:** el cliente `finanzas-web` solo usa SRP, sin OAuth, así que no tiene URLs de callback. Las invitaciones siguen llevando la URL de producción. La sesión es por origen (`sessionStorage`): en staging se entra aparte.
6. **Despliegue de staging:** al fusionar en `main`, con el rol `finanzas-github-staging`, que solo se asume desde `refs/heads/main` (ADR 0032). A mano: `WEB_BUCKET=... WEB_DISTRIBUCION=... scripts/deploy-frontend.sh`.
7. **Normas de uso:**
   - staging lo usa solo el propietario, con su cuenta, y no se comparte la URL;
   - todo lo que se hace en staging es **real** (movimientos, presupuestos que avisan por email, fotos que pasan por la IA y cuentan en el cupo);
   - para comprobar, mejor lecturas; lo que se cree para probar, se borra.
8. **Sin distintivo visual de staging** por ahora (decisión del usuario): queda para la mejora 03, junto al sistema de diseño.
9. **Borrar staging** (al terminar el proyecto o si deja de usarse):
   - quitar el origen de staging de los tres CORS;
   - desactivar la distribución y borrarla;
   - borrar el OAC;
   - vaciar y borrar el bucket;
   - borrar el rol `finanzas-github-staging` y las variables `*_STAGING` del repositorio.

## Alternativas descartadas
- **Staging completo** (API, Cognito y tablas propias): aislamiento total de los datos, pero duplica la infraestructura y el despliegue manual de cada Lambda, y suma coste y cupos. El usuario lo descartó.
- **Staging con la API falsa en memoria** (`src/pruebas/apiFalsa.ts`) en el navegador: no toca datos reales, pero no prueba CORS, Cognito, la CSP con la API ni la latencia real, que es justo lo que staging debe comprobar.
- **Solo `npm run dev` con `cors-desarrollo.sh`:** no prueba CloudFront, las cabeceras ni el móvil, y abre `localhost` en el CORS mientras dura.
- **Un entorno de vista previa por PR:** una distribución por rama. Más recursos, más CORS que mantener y más superficie, para una sola persona que revisa.

## Consecuencias
- **Riesgo aceptado: staging escribe datos reales.** Un fallo de la interfaz nueva puede crear, cambiar o borrar datos de verdad. Mitigaciones que ya existen:
  - la API valida todo en el borde y en el dominio;
  - bloqueo optimista con `If-Match` (412) e idempotencia;
  - cada persona solo toca lo suyo (el usuario sale del token);
  - PITR de 35 días en `finanzas-datos` (ADR 0029) para recuperar un error grave.
- **Más superficie de CORS:** un origen más puede llamar a la API desde el navegador. Si alguien controlara el bucket de staging (por ejemplo, con un push a `main`, que asume el rol de staging), podría servir JavaScript que leyera los tokens de **quien entre en staging**, no los de producción, porque el `sessionStorage` es por origen. Por eso staging no se comparte.
- **El registro con código de invitación también funciona en staging** (mismo User Pool, mismo tope de 8). No es un riesgo nuevo: el código es el mismo que en producción.
- Lo que se haga en staging cuenta en los mismos cupos diarios por persona (ADR 0019), en el de fotos (10 al día) y en el coste de Bedrock.
- Si se recrea la distribución de staging, cambia su dominio: hay que actualizar los tres CORS (la CSP no).
- **Riesgo aceptado: orden de publicación en staging** (añadido el 14/12/2026, tras la revisión). En `cd-staging.yml`, el job `desplegar` usa `concurrency` sin cancelar:
  - GitHub solo mantiene una ejecución pendiente por grupo: una tercera reemplaza a la pendiente;
  - si dos fusiones seguidas en `main` llegan a `desplegar` en distinto orden que sus `construir`, la más antigua puede publicarse encima de la más nueva.

  Impacto bajo: solo afecta a staging y se corrige volviendo a lanzar el workflow o fusionando de nuevo. Alternativa descartada por ahora: en `desplegar`, comprobar que `GITHUB_SHA` sigue siendo la punta de `origin/main` (con `fetch-depth: 0`) y saltar si no. En producción no aplica igual: cada versión es una etiqueta y se publica a propósito, de una en una.
- Las dos webs se ven iguales hasta la mejora 03.
- Nuevos recursos en el registro: el bucket, su política, el OAC, la distribución y los cambios de CORS de la API y de los dos buckets.

## Enmienda (mejora 03, 15/12/2026): distintivo de staging
Estado: **aceptada** (15/12/2026), junto al ADR 0034. Sustituye el punto 8 de la decisión ("sin distintivo visual por ahora"). Plan: `docs/v2/03-interfaz.md`, sección 5.

### Contexto
Con la v2, staging y producción podrían confundirse en el móvil, y en staging todo es real (punto 7). Hace falta una señal visible solo en staging. Pero la mejora 02 dejó una garantía que no se quiere perder: el build es determinista y **producción sirve exactamente los assets que se probaron en staging** (`index-TmK6WfrG.js` en los dos con `v1.0.0`). Si la app leyera `import.meta.env.VITE_ENTORNO`, Vite incrustaría el valor en el JavaScript y los assets de los dos entornos serían distintos.

### Decisión
1. **Se activa con `VITE_ENTORNO=staging` en el build**, y solo así. Sin la variable, vacía o `produccion`, es producción. Cualquier otro valor hace fallar el build.
2. **Solo se marca `index.html`:** un plugin de Vite (`finanzas-entorno`, registrado en `vite.config.ts`) añade `data-entorno="staging"` a `<html>`. Sin la variable, devuelve el HTML sin tocar un byte. El JavaScript y el CSS con hash son **idénticos** en los dos entornos; `index.html` ya se sube aparte y sin caché.
3. **La app lo lee del DOM al arrancar** (`main.tsx`, junto al tema) y, en staging, pinta en la cabecera "Staging · datos reales" (`role="note"`, ámbar fijo ajeno al tema, con su color también en alto contraste) y pone el título "[staging] finanzas-app". Ningún archivo de `src/` lee `import.meta.env.VITE_ENTORNO` (lo vigila un test).
4. **Dónde se fija:**
   - `cd-staging.yml`, en el `env:` del build: `VITE_ENTORNO: staging`, como literal (ninguna variable nueva en GitHub);
   - `cd-produccion.yml` y `ci.yml` no la nombran (lo vigila un test);
   - `scripts/deploy-frontend.sh`, cuando construye en local, la fija según el destino (staging si el bucket es `finanzas-web-staging-*`; si no, la quita), para que una variable olvidada en la terminal no marque producción.
5. **Guarda en `deploy-frontend.sh`:** si el destino es producción y el `index.html` que se va a subir lleva `data-entorno="staging"`, sale con código 2 antes de subir nada.

### Alternativas descartadas
- **Leer `import.meta.env.VITE_ENTORNO` en la app:** lo más directo, pero cambia el hash del JavaScript y rompe "producción = lo probado en staging".
- **Decidirlo por el dominio en tiempo de ejecución** (`location.hostname` del CloudFront de staging): mismo asset, pero el dominio de staging quedaría escrito en el código y cambia si se recrea la distribución (Consecuencias de este ADR). Además, el encargo es que lo active el build.
- **Un archivo aparte que el script suba solo a staging** (por ejemplo, `entorno.json` leído con `fetch`): una petición más en cada carga y un `connect-src 'self'` que hoy la CSP no tiene.
- **Un CSS distinto para staging:** dos builds diferentes, el mismo problema que la primera.

### Consecuencias
- Staging y producción sirven los mismos assets con hash; los dos `index.html` solo difieren en el atributo. La E2E de la mejora 03 lo comprueba.
- La E2E de la mejora 03 vuelve atrás a `v1.0.0`, cuyo build no conoce el distintivo: correcto, porque la v1 no lo tiene.
- Para ver el distintivo en desarrollo: `VITE_ENTORNO=staging npm run dev`.
- `vite.config.ts` es configuración: el registro del plugin lo hace el hilo principal.
