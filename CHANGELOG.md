# Cambios

Todos los cambios notables de finanzas-app. Formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones [SemVer](https://semver.org/lang/es/). Fechas en formato europeo.

## [Sin publicar]
Será la `v2.0.0` (interfaz nueva, mejora 03, ADR 0034). La fecha se escribe al publicar la etiqueta (fecha por confirmar). No cambia la API, los datos ni los recursos de AWS: volver a `v1.0.0` sigue siendo seguro.

### Añadido
- Interfaz nueva, dirección B · Hucha: tarjetas, letra redondeada del sistema y colores que siguen el tema en claro y en oscuro.
- Barra de navegación flotante (Inicio, Resumen, Tickets y Más) y hoja "Más" con Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir.
- Registro más rápido: importe grande, interruptor Gasto/Ingreso, chips de las categorías más usadas del mes (con "Otras…") y de método de pago, y un desplegable para fecha, fijo o variable, etiquetas y nota.
- Inicio con la lista del mes agrupada por día ("Hoy", "Ayer", `dd/mm`) y las plantillas como baldosas.
- Resumen con la tasa de ahorro en un anillo.
- Distintivo ámbar "Staging · datos reales" y título "[staging] finanzas-app" en staging, para no confundirlo con producción (ADR 0033, enmienda). Producción no lo lleva.
- Alto contraste (`prefers-contrast` y `forced-colors`) y "Reducir movimiento"; foco visible en los gráficos, que no lo tenían.

### Cambiado
- El tema (verde, rosa o azul) tiñe toda la app y no solo el acento (ADR 0013, enmienda). Se guarda con la misma clave que antes: volver a `v1.0.0` conserva la elección. Se retiró la paleta azul y naranja.
- `scripts/deploy-frontend.sh` construye con `VITE_ENTORNO=staging` solo hacia un bucket `finanzas-web-staging-*` y quita la variable en cualquier otro destino. `cd-staging.yml` la fija con un valor literal.
- Los textos secundarios se atenúan con un color y no con `opacity`.

### Seguridad
- `deploy-frontend.sh` se niega a subir a producción un `index.html` marcado como staging (con o sin comillas, en mayúsculas o minúsculas) y falla cerrado si no puede leerlo.
- Regla de ESLint y test que prohíben el atributo `style` en JSX: un estilo en línea se salta los tokens, el tema y el test de contraste. La CSP no cambia.
- Contraste mínimo de 4,5:1 comprobado por tests para los tres temas en claro y en oscuro.

## [1.0.0] (14/12/2026)
Primera versión publicada desde GitHub (etiqueta `v1.0.0`, `cd-produccion`). Esta sección se escribió tras publicar la etiqueta, que apunta a `b18a1fb`.

### Añadido
- (14/12/2026, mejora 01, ADR 0031) Cinco agentes de trabajo (`arquitecto`, `tester`, `implementador`, `revisor` y `documentador`), cada uno con sus propios hooks: solo escribe en sus carpetas, solo ejecuta los comandos de su lista blanca, el implementador no puede entregar con lint o tests en rojo, el revisor no puede entregar sin veredicto y nadie puede escribir secretos.
- `scripts/probar-hooks-agentes.sh`: prueba el harness sin Claude (hooks de los agentes y guardián de comandos). 260/260 en verde al cerrar la mejora (14/12/2026); el total crece con cada ADR y documento.

- (14/12/2026, mejora 02, ADR 0032 y 0033) CI en GitHub Actions: `make lint test contratos` y las pruebas del frontend en cada push y en cada PR hacia `main`.
- Despliegue de la web desde GitHub sin claves guardadas (OIDC, un rol por entorno): cada fusión en `main` actualiza staging y cada etiqueta `vX.Y.Z` actualiza producción. Volver atrás es relanzar el workflow con una etiqueta anterior.- Staging de la web (https://ds81h50kdlr13.cloudfront.net), contra la API y los datos de producción.
- `backend/pylock.linux.toml`: segundo bloqueo de dependencias para el CI, con un test que vigila que coincide con `pylock.toml`.

### Cambiado
- `scripts/deploy-frontend.sh` acepta destino por variables (`WEB_BUCKET`, `WEB_DISTRIBUCION`, `WEB_DIST`) y sube también los archivos sueltos de `dist/` (como `ejemplo-importacion.csv`).
- `scripts/cors-desarrollo.sh` lee los orígenes de `infra/` y aborta si el estado real difiere de ese estado en algo más que los orígenes.
- El CORS de la API y de los buckets de importaciones y tickets admite también el origen de staging.
- `jsonpath-ng` pasa a 1.18.0 en `pylock.toml` (dependencia transitiva de `moto`, solo desarrollo).
- La confianza de los roles de GitHub usa el `sub` con los ID de la cuenta y del repositorio, que es el que envía GitHub (ADR 0032, corrección).
- `make lint` y `make test` se dividen en `lint-backend`, `lint-frontend`, `test-backend` y `test-frontend`, para que cada agente ejecute solo la parte que toca.
- El `revisor` sustituye a `revisor-arquitectura` y `revisor-seguridad`. `/cerrar-etapa` usa `revisor` y `documentador`.
- El guardián de comandos y `.claude/settings.json` son más estrictos: Git de lectura con lista blanca de opciones por subcomando, reglas exactas de `make`, el harness (`.claude/`) no se puede editar con Edit o Write (`deny`) ni desde ningún agente; desde Bash, el guardián frena los errores habituales (ver los riesgos del ADR 0031). El tester tampoco toca la configuración de las herramientas.

### Corregido
- `ejemplo-importacion.csv` daba 403 en producción porque nunca se subía; ahora se sube con cada despliegue.

### Seguridad
- Los tests del backend y `scripts/empaquetar-lambda.sh` ya no pueden usar credenciales reales de AWS (`backend/tests/conftest.py` y la prueba de humo de `scripts/empaquetar-lambda.sh`).
- `Read` no puede abrir `~/.aws` ni `~/.ssh`.
