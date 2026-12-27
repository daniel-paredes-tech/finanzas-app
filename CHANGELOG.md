# Cambios

Todos los cambios notables de finanzas-app. Formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones [SemVer](https://semver.org/lang/es/). Fechas en formato europeo.

## [Sin publicar]

### Añadido
- Licencia MIT y README nuevo, para hacer público el repositorio.

## [2.4.0] (27/12/2026)
Mejora 07. Solo cambia la web.

### Añadido
- Mejora 07: en Resumen, al pulsar una categoría de gasto o de ingreso se despliegan sus movimientos del mes, con fecha, importe, método de pago y nota.

### Cambiado
- Mejora 07 (ADR 0043): la lista del mes se filtra por **categoría** (gastos e ingresos) en lugar de por etiqueta. Las etiquetas se siguen guardando y viendo. Solo frontend.

## [2.3.1] (27/12/2026)
Etapa 10 y mantenimientos 07 y 08. En la web solo cambia lo que envía el alta.

### Añadido
- Etapa 10 (ADR 0038, sustituye al 0028): **la infraestructura pasa a Terraform por importación**. Sub-bloque 10.0: código base en `infra/terraform/` (proveedor AWS 6.75.0 fijado, backend S3 parcial con bloqueo nativo `use_lockfile`), bucket del estado `finanzas-terraform-estado-81810f4e` (versionado, solo TLS) y `make terraform` (`fmt -check` y `validate`). No cambia nada de la app.
- Etapa 10, sub-bloque 10.1: **los datos, importados a Terraform** sin tocarlos (69 recursos): tablas de DynamoDB (`datos.tf`), colas SQS y sus políticas (`colas.tf`), buckets S3 con sus piezas y el bloqueo público de la cuenta (`buckets.tf`) y temas SNS (`temas.tf`). Protección contra borrado del lado de AWS con `var.proteger_datos`. Las suscripciones de email quedan fuera (datos personales).
- Etapa 10, sub-bloque 10.2: **las 29 Lambdas, importadas a Terraform** (135 recursos) con un módulo propio, `modules/lambda` (rol, política en línea, logs a 7 días, función e invocación asíncrona), más los 3 mapeos de eventos. Las políticas son plantillas de `templatefile` sin la cuenta ni la región escritas a mano. El código sigue desplegándose con `scripts/empaquetar-lambda.sh` (`ignore_changes`).
- Etapa 10, sub-bloque 10.3: **API Gateway y Cognito, importados a Terraform** (59 recursos): API HTTP con sus 34 rutas, integraciones, autorizador JWT, stage con throttling y log de acceso; User Pool con protección contra borrado, sus 2 clientes y los permisos de invocación de la API y de los triggers.
- Etapa 10, sub-bloque 10.4: **los eventos, importados a Terraform** (51 recursos): bus y 13 reglas de EventBridge con sus destinos y permisos, las 2 programaciones del Scheduler con sus roles y las 3 notificaciones de S3. Las políticas de las colas y las Lambdas ya apuntan a las reglas y al bus por referencia.
- Etapa 10, sub-bloque 10.5: **la importación a Terraform, completa** (342 recursos; el plan de toda la cuenta sale sin cambios): CloudFront de producción y staging con su política de cabeceras, presupuesto y acción de corte, detección de anomalías de coste, despliegue desde GitHub por OIDC, alarmas y Access Analyzer. Los emails de los avisos van en un archivo local fuera del repositorio. La acción de corte recibe las etiquetas que le faltaban.
- Etapa 10, sub-bloque 10.6: **`GestionadoPor=terraform`** en los 159 recursos etiquetables (un único `apply` de solo etiquetas, comprobado con el plan en JSON). CLAUDE.md, README, arquitectura y la guía de uso pasan a "todo con Terraform": el inventario es el código y `docs/registro-recursos.md` queda como historia.
- Etapa 10, sub-bloque 10.7 (ADR 0039): **réplica completa en `eu-west-1`** con un workspace de Terraform (328 recursos), probada de extremo a extremo y destruida. El código deriva el entorno del workspace (`entorno.tf`), prefija solo los nombres globales y crea los recursos de cuenta solo en producción (`count` y `moved`). La URL de la API en la CSP sale de un data source. Arreglos que solo aparecían al crear desde cero: el SMS de la invitación de Cognito y el origen web fijo en `probar-api-transacciones.sh` (ahora `WEB_ORIGEN`).
- **Etapa 10 cerrada** (25/12/2026): `terraform plan -detailed-exitcode` = 0 en toda la cuenta y deriva de código 29 de 29.
- Mantenimiento 07 (ADR 0040): **las barreras de arquitectura vigilan Terraform** y no los JSON congelados: `terraform test` con proveedor simulado, dentro de `make terraform` y de la CI. La cuenta nueva tiene sus propios nombres de bucket en `entorno.tf`.

### Seguridad
- Mantenimiento 08 (ADR 0041): **el email de una cuenta ya no se puede cambiar con el token de la persona**. Un token robado bastaba para poner otro email y quedarse con la cuenta. El alta deja de enviar el atributo y el cliente web pierde el permiso de escribirlo; lo vigila una barrera de `terraform test`.
- Mantenimiento 08 (ADR 0042): **las trazas de X-Ray ya no guardan las claves de S3**, que empiezan por el `sub` de la persona. Todas las Lambdas crean su `Tracer` con `plataforma/trazas`; lo vigila FF-31.

### Corregido
- Mantenimiento 08: un ZIP con la compresión dañada se rechaza con su motivo, y un JSON con miles de niveles responde 400 en vez de 500.
- Mantenimiento 07: `apagar-app.sh` y `encender-app.sh` ya no restauran la programación antigua, solo cambian su estado; los planes guardados (`*.plan`) quedan fuera de Git; una Lambda nueva espera a los permisos de su rol.

## [2.3.0] (22/12/2026)
Mejora 06: editar movimientos desde la lista del mes. Solo frontend; la API no cambia.

### Añadido
- Mejora 06: **editar movimientos desde la lista del mes**. El botón Editar abre el formulario rápido relleno en el sitio del movimiento y guarda con `PUT` e `If-Match`; un cambio hecho en otro dispositivo (412) se avisa y la lista se recarga. Solo frontend: la API ya lo permitía (ADR 0002 y 0009).

### Cambiado
- Mantenimiento 06 (ADR 0037, sustituye al 0031): Claude trabaja sin subagentes, en el hilo principal, con una regla de eficiencia de tokens y autorrevisión del diff. Se retiran los cinco agentes, sus hooks, `scripts/probar-hooks-agentes.sh` y el trabajo `harness` del CI. No cambia nada de la app.

### Corregido
- CI en rojo tras el mantenimiento 06: la fitness function de secretos (FF-24) leía sus patrones del hook borrado; ahora viven en `backend/tests/arquitectura/patrones_secretos.sh`. Los tests de contratos del CI ya no exigen el job `harness`.

## [2.2.0] (sin publicar)
Mejora 05 (ADR 0036): cada persona puede descargar todos sus datos y volver a cargarlos en otra instalación de la app. Motivo: la app se moverá a otra cuenta de AWS hacia 03/2027. La API sigue en `/v1`; solo se añaden rutas. Pendiente de etiqueta `v2.2.0` (la crea el usuario).

### Añadido
- **Mi cuenta > Tus datos:** exportar tus datos en un ZIP (`mis-datos-finanzas.zip`, con `datos.json` y `transacciones.csv`) e importar un archivo así en otra instalación sin duplicar nada. Incluye movimientos, plantillas, presupuestos y recurrentes.
- Al importar, la web muestra qué elementos no se cargaron y por qué (datos no válidos, repetido, mes posterior, límite alcanzado, parte no encontrada).
- Aviso al exportar si hay más de 5.000 movimientos y alerta si un tipo de datos no se pudo leer.
- Cupo de 3 exportaciones y 3 importaciones al día por persona.
- Contexto `portabilidad` con 7 Lambdas nuevas (29 en total), un bucket propio y 5 rutas nuevas en la API.

### Corregido
- **El ZIP rehecho por el Mac se importa** (mantenimiento 05): Safari descomprime la descarga y el Finder, al recomprimirla, la mete en una carpeta con entradas `__MACOSX/`. El lector las ignora y acepta una única carpeta común; sigue rechazando `..`, `\`, rutas absolutas y carpetas anidadas o distintas.

### Cambiado
- La importación carga lo válido y descarta por elemento. Solo rechaza el archivo entero si está roto o tiene más de 5.000 movimientos. La exportación siempre sale completa.
- `IMPORTCOMPLETA#` pasa a `schemaVersion` 2 (`resumen.descartes`), con upcaster de la v1 a la v2.
- Borrar a una persona también vacía su carpeta del bucket de portabilidad (enmienda del ADR 0027).
- Las 22 Lambdas anteriores se redesplegaron con el código nuevo (`compartido/partes_portables.py`).

### Seguridad
- Descarga y subida con URL prefirmadas de corta duración; el bucket es privado y los archivos caducan al día.
- Permisos de cada rol limitados a las acciones y recursos concretos; corregidos los `GetItem` que faltaban y un `DeleteObject`.
- En los logs, ante un 403 al leer una parte solo se escribe el código de S3, sin datos de la persona.

### Documentación
- ADR 0036 y enmiendas a los ADR 0005 (`portabilidad` también pide transacciones) y 0027 (borrado con 3 buckets).
- `docs/uso.md` con la sección "Exportar e importar tus datos" y `docs/modelo-datos.md` con `IMPORTCOMPLETA#` v2.

## [2.1.0] (20/12/2026)
Actualización v2.1 (mejora 04, ADR 0035): auditoría con pruebas de las buenas prácticas, 20 comprobaciones automáticas de arquitectura y las correcciones que salieron. La API sigue en `/v1` y no cambia de forma incompatible. Etiqueta `v2.1.0` sobre el commit `7bffea7` (PR #23). Las 22 Lambdas llevan este código desde el 20/12/2026 (se despliegan a mano); la web es idéntica a la `v2.0.0`.

### Arreglado
- El job `harness` del CI omite (e informa de ello) los casos que necesitan el frontend o ruff instalados: 353/353 con 2 omitidos en el CI y 355/355 con 0 omitidos en local.
- **Crear un presupuesto desde la web** funciona: el CORS de la API no admitía la cabecera `if-none-match`, que usa la web para crear (cambiar uno existente ya funcionaba).

### Añadido
- 20 comprobaciones automáticas de arquitectura (*fitness functions*, `backend/tests/arquitectura/`) que corren en cada `make test` y en el CI: dependencias entre capas, un caso de uso por archivo, paridad entre la API y su contrato, permisos y confianzas de IAM, CORS frente al contrato, ausencia de secretos en el repositorio, entre otras.
- Job `harness` en el CI: ejecuta las pruebas de las barreras del harness (`scripts/probar-hooks-agentes.sh`, 354/354 con 32 casos nuevos).
- `scripts/comprobar-deriva.sh`: solo lectura; compara el código de las 22 Lambdas desplegadas con el del repositorio.
- Métrica `CupoAgotado` en CloudWatch (dimensión `tipo`, lectura o escritura; sin datos de personas) cada vez que alguien llega al tope diario.
- `infra/apigateway/stage.json`: la configuración del stage de la API (límites de peticiones y logs de acceso) guardada en el repositorio y vigilada por un test.
- Seguridad en la cuenta de AWS: IAM Access Analyzer (analizador de acceso externo `finanzas-acceso-externo`, con una regla que archiva los accesos esperados de GitHub) y bloqueo de acceso público de S3 en toda la cuenta.
- Informe de auditoría `docs/v2/04-auditoria.md`: 12 principios, 25 hallazgos (0 bloqueantes) y su resultado final.

### Cambiado
- Los errores que se escriben en los logs llevan solo un resumen del error, sin los mensajes de las excepciones de AWS (`compartido/errores_en_logs.py`), en 6 APIs y en el consumidor de solicitudes de transacciones (tickets ya lo hacía y ahora usa la misma pieza).
- `log_event=False` escrito de forma explícita en las 7 APIs, para que ninguna variable de entorno pueda volcar los eventos a los logs.
- El cálculo del día de la invocación del ejecutor de recurrentes pasa al dominio (`recurrentes/dominio/calendario.py`) y tiene tests de los casos límite (fin de mes, meses cortos, cambio de hora).
- Las 22 Lambdas se redespliegan con el código del repositorio (antes, 19 llevaban una versión anterior de `compartido/ids.py`); deriva 0.
- Comentarios desfasados corregidos (cupo en las 7 APIs, recurrentes pendientes).

### Documentación
- ADR 0035, fitness functions de arquitectura en CI.
- Enmiendas al ADR 0001 (qué reglas se comprueban de forma automática), al 0005 (la condición `<` de la marca de recurrentes, como el 0023) y al 0017 (el índice `TAG#` no tiene lector y se retirará en una mejora propia).
- `docs/arquitectura.md` con las 22 Lambdas; `docs/modelo-datos.md` con las excepciones a la cadena de upcasters y el cupo en las 7 APIs; `docs/uso.md` con la comprobación de deriva, Access Analyzer y las pruebas E2E.

## [2.0.0] (17/12/2026)
Interfaz nueva (mejora 03, ADR 0034), etiqueta `v2.0.0` sobre el commit `c27644e`. No cambia la API, los datos ni los recursos de AWS: volver a `v1.0.0` está ensayado el 17/12/2026.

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
