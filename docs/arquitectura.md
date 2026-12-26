# Arquitectura

```
Navegador ─► CloudFront ─► S3 privado (web, vía OAC)
    ├─► Cognito (login → JWT)
    └─► API Gateway HTTP API (authorizer JWT) ─► Lambdas de API ─► DynamoDB finanzas-datos
                                                                         │ Streams (con filtro)
                                                                         ▼
                                                            Lambda publicador-eventos
                                                                         │
                                                                         ▼
                                                        EventBridge bus finanzas-eventos
          ┌───────────────────┬───────────────────┬───────────────┴────┐
          ▼                   ▼                   ▼                    ▼
 proyector-resumen   proyector-etiquetas   alertas-presupuesto     copia-resumen-ia (y otros)
          │                                       │
          ▼                                       ▼
   ítems SUMMARY                          SNS finanzas-avisos (email)

Fotos:      Navegador ─(presigned URL)─► S3 tickets ─► procesador-tickets ─► Bedrock
Importar:   Navegador ─(presigned POST)─► S3 importaciones ─► procesador-importacion ─► SOLICITUDTX# (outbox)
            ─► publicador ─► TransaccionSolicitada ─► cola SQS ─► solicitudes-transacciones (ADR 0020)
Programado: EventBridge Scheduler ─► ejecutor-recurrentes (diario), generador-resumen-ia (día 1)

Staging:    Navegador ─► CloudFront E13NVG9NCN8ZIB (ds81h50kdlr13.cloudfront.net) ─► S3 finanzas-web-staging-5edb5483 (vía OAC)
            └─► el mismo Cognito y la misma API que producción (mismos datos), ADR 0033

CI/CD:      push o PR ─► GitHub Actions ci.yml (make lint test contratos, frontend)
            fusión en main ─► cd-staging.yml ──► OIDC ─► rol finanzas-github-staging ─────► bucket y CloudFront de staging
            etiqueta vX.Y.Z ─► cd-produccion.yml ─► OIDC ─► rol finanzas-github-produccion ─► bucket y CloudFront de producción
            (solo la web; las Lambdas se despliegan a mano), ADR 0032
```

| Pieza | Elección |
|---|---|
| Región | `eu-south-2` (España), ADR 0003. En el código, siempre `AWS_REGION` (nunca escrita a mano) |
| Lambdas | Python 3.13, arm64 (Graviton, más barato), Powertools (capa gestionada por AWS) |
| API | API Gateway **HTTP API** con authorizer JWT (`finanzas-cognito`) en todas las rutas |
| Identidad | Cognito User Pool `finanzas-usuarios` (plan Lite, MFA TOTP opcional). Registro con código de invitación y tope de 8 cuentas: triggers `finanzas-pre-registro` y `finanzas-tras-confirmar` (`backend/plataforma/alta/`, ADR 0030); también `invitar-persona.sh`. Clientes `finanzas-web` (SRP, el del frontend) y `finanzas-pruebas` (solo `ADMIN_USER_PASSWORD_AUTH`, para la prueba E2E). La API recibe el **access token**; el usuario es su `sub` (`compartido/identidad.py`). ADR 0011 |
| Datos | DynamoDB bajo demanda: `finanzas-datos` (tabla única con Streams) y `finanzas-idempotencia` |
| Eventos | EventBridge, bus propio `finanzas-eventos` |
| Frontend | React + Vite + TypeScript, `aws-amplify` (solo Auth). Sin Amplify Hosting. Interfaz v2 (ADR 0034): `estilos.css` en 5 capas con tokens teñidos por el tema, sin atributo `style` en JSX (ESLint y test), navegación en `src/navegacion/`; sin dependencias nuevas |
| IA | Bedrock, modelo pequeño con visión mediante perfil de inferencia `eu.` (la inferencia no sale de la UE). ID por variable de entorno |
| CI/CD | GitHub Actions (ADR 0032): CI en cada push y PR; la web se despliega a staging al fusionar en `main` y a producción con una etiqueta `vX.Y.Z`. Sin claves: OIDC y un rol por entorno (`finanzas-github-staging`, `finanzas-github-produccion`), cada uno limitado a su bucket y su distribución |
| Staging | Bucket `finanzas-web-staging-5edb5483` y CloudFront `E13NVG9NCN8ZIB` (OAC propio) contra la API, Cognito y datos de producción (ADR 0033). Su origen está en el CORS de la API y de los buckets de importaciones y tickets. Se distingue por `VITE_ENTORNO=staging` (distintivo y título, solo en `index.html`; mismo JS y CSS que producción) y `deploy-frontend.sh` no sube a producción un `index.html` marcado |
| IaC | Terraform (`infra/terraform/`, ADR 0038): toda la infraestructura importada en la etapa 10, estado remoto en S3 con bloqueo nativo y un módulo propio, `modules/lambda`. Hasta la etapa 9 fue la AWS CLI (`docs/registro-recursos.md` y `docs/comandos/`, ahora historia) |

## Contextos y Lambdas

| Contexto | Lambda | Disparador | Responsabilidad única |
|---|---|---|---|
| transacciones | `finanzas-transacciones-api` | HTTP | Alta, edición, baja y listado de movimientos |
| transacciones | `finanzas-solicitudes-transacciones` | Cola SQS | Crear las transacciones que piden otros contextos (`TransaccionSolicitada`, ADR 0005), a ritmo controlado (ADR 0020, E4) |
| plantillas | `finanzas-plantillas-api` | HTTP | Gestionar plantillas (registrar desde una plantilla lo hace el frontend con la API de transacciones, ADR 0005) |
| plantillas | `finanzas-contador-usos-plantillas` | Evento | Recalcular cuántas veces se ha usado cada plantilla (ADR 0018; etapa 6) |
| informes | `finanzas-informes-api` | HTTP | Leer resúmenes, proyección, comparativas y evolución. **No lee etiquetas**: el filtro por etiqueta lo hace la API de transacciones (`GET /v1/transacciones?etiqueta=`) |
| informes | `finanzas-proyector-resumen` | Evento | Recalcular el resumen mensual afectado |
| informes | `finanzas-proyector-etiquetas` | Evento | Mantener el índice `TAG#`, **que hoy ningún caso de uso lee** (auditoría H-02, ADR 0017 enmendado). Se retirará, con su migración, regla, rol, cola y alarma, en una mejora propia |
| presupuestos | `finanzas-presupuestos-api` | HTTP | Definir presupuestos |
| presupuestos | `finanzas-alertas-presupuesto` | Evento | Avisar al superar un presupuesto: un email por categoría y mes, por el tema SNS `finanzas-avisos` con una *filter policy* por persona (ADR 0022; etapa 7) |
| recurrentes | `finanzas-recurrentes-api` | HTTP | Definir recurrentes |
| recurrentes | `finanzas-ejecutor-recurrentes` | Programado | Marcar el mes de los recurrentes del día; de cada marca sale `TransaccionSolicitada` (EventBridge Scheduler `finanzas-app/finanzas-ejecutor-recurrentes`, 06:00 Europe/Madrid, ADR 0023; etapa 7) |
| tickets | `finanzas-tickets-api` | HTTP | URL de subida, listar, consultar y descartar tickets. Confirmar no: lo hace el cliente con `POST /v1/transacciones` (ADR 0024; etapa 8) |
| tickets | `finanzas-procesador-tickets` | S3 (por una cola SQS) | Extraer datos de una foto con IA. Como mucho 2 a la vez (`MaximumConcurrency` del mapeo de la cola, ADR 0025; etapa 8) |
| tickets | `finanzas-tickets-eventos` | Evento | Pasar a `CONFIRMADO` el ticket de una `TransaccionRegistrada` con `origen = TICKET` (ADR 0024; etapa 8) |
| importacion | `finanzas-importacion-api` | HTTP | URL de subida y estado de la importación |
| importacion | `finanzas-procesador-importacion` | S3 | Convertir un CSV en solicitudes de transacción y su informe (ADR 0020) |
| importacion | `finanzas-proyector-huellas-importacion` | Evento | Mantener las huellas para detectar posibles duplicadas (ADR 0020) |
| resumen-ia | `finanzas-copia-resumen-ia` | Evento | Guardar su copia de cada resumen mensual (`ResumenMensualRecalculado`, solo cifras agregadas) para no leer los `SUMMARY#` de informes (ADR 0026, D1; etapa 9) |
| resumen-ia | `finanzas-generador-resumen-ia` | Programado | Redactar con IA (Nova 2 Lite, perfil `eu.`) y enviar por `finanzas-avisos` el resumen del mes anterior: un email por persona y mes, como mucho (EventBridge Scheduler `finanzas-app/finanzas-generador-resumen-ia`, día 1 a las 08:00 Europe/Madrid, ADR 0026; etapa 9) |
| plataforma | `finanzas-publicador-eventos` | Streams | Traducir cambios de la tabla a eventos de dominio. Código en `backend/plataforma/publicador/`; el formato de cada ítem lo traduce su contexto dueño (`contextos/<x>/publicacion/`, ADR 0015) |
| plataforma | `finanzas-pre-registro` | Trigger de Cognito (pre sign-up) | Dejar registrarse solo con el código de invitación y mientras queden plazas (tope de 8 cuentas). Código en `backend/plataforma/alta/` (ADR 0030) |
| plataforma | `finanzas-tras-confirmar` | Trigger de Cognito (post confirmation) | Suscribir a la persona recién confirmada a los avisos (`finanzas-avisos`), con su filtro. Código en `backend/plataforma/alta/` (ADR 0030) |

En total son **29 Lambdas**, cada una con su rol: en Terraform, una llamada al módulo `modules/lambda` (`infra/terraform/lambdas.tf`), y los 29 roles entran solos en el corte de Budgets (ADR 0019). El código desplegado se comprueba con `scripts/comprobar-deriva.sh` (ADR 0035, punto 8) y la configuración con `terraform plan -detailed-exitcode`.

Cada Lambda tiene **su propio rol IAM** con mínimo privilegio y **su propio grupo de logs** (retención 7 días).

**Borrado de los datos de una persona** (ADR 0027, etapa 9): no es una Lambda, sino una herramienta de la plataforma que se ejecuta en local (`backend/plataforma/borrado/`, lanzada con `scripts/borrar-usuario.sh`), con la identidad de administración y sin ir en ningún zip. Es la excepción a la propiedad de ítems, como las migraciones: borra sus ítems de todos los contextos (por rondas, porque los proyectores escriben después de cada borrado), sus archivos en S3, su suscripción de email y su cuenta de Cognito.

**Trazas sin datos de personas** (ADR 0042): todas las Lambdas crean su `Tracer` con `backend/plataforma/trazas/`, que quita de X-Ray las claves de S3 (llevan el `sub`); va en todos los zips.

**Protección frente a abuso y coste** (ADR 0019): throttling por ruta en API Gateway, cupo diario por persona en las Lambdas de API (código compartido en `backend/plataforma/cupo/`, que cada `entrada/` instala; el zip de cada API lo incluye), alarmas de CloudWatch al tema SNS `finanzas-alarmas`, Cost Anomaly Detection, `scripts/apagar-app.sh` y una acción de Budgets como último recurso.

El mapeo de Streams de `publicador-eventos` lleva **criterios de filtro** (`FilterCriteria`) para que solo le lleguen cambios de los ítems que producen eventos (transacciones, resúmenes, solicitudes de importación y recurrentes). Los ítems `TAG#`, `INFTX#`, `TEMPLATE#`, `EVENTO#`, `RECEIPTQUOTA#`, `SISTEMA`, etc. no generan invocaciones. Configuración completa (filtros, reintentos, bisect, destino de fallos) en el ADR 0015. Ver `docs/etapas.md`, etapa 5.
