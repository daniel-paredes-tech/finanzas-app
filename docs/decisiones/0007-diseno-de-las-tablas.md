# 0007: Diseño de las tablas de DynamoDB

- **Estado:** aceptada
- **Fecha:** 2026-12-02

## Contexto
La arquitectura (ADR 0001, `docs/arquitectura.md`) usa DynamoDB y un outbox mediante Streams. Falta decidir cuántas tablas, con qué claves e índices, en qué modo de capacidad y con qué protecciones. Condicionantes:
- Tráfico mínimo y a ratos (unas pocas personas registrando gastos), en una cuenta del plan gratuito con presupuesto de $3.
- Datos financieros reales de personas cercanas, que deben poder borrarse por completo (`scripts/borrar-usuario.sh`, etapa 9).
- Proyecto temporal, que acabará en Terraform (etapa 10).

## Decisión
1. **Tabla única `finanzas-datos`** para los ítems de todos los contextos, con claves genéricas `PK`/`SK` (texto). Los datos de un usuario comparten `PK = USER#<sub>`, y el tipo de ítem va en el prefijo de la `SK` (`docs/modelo-datos.md`). El contexto dueño de cada prefijo está en la columna "Dueño".
2. **Tabla aparte `finanzas-idempotencia`**, con el esquema que espera Powertools (clave `id`, TTL en `expiration`). Es una pieza técnica, no del dominio: no debe generar eventos ni mezclarse con los ítems de negocio.
3. **Modo bajo demanda** (`PAY_PER_REQUEST`) en las dos.
4. **Un índice genérico `GSI1`** (`GSI1PK`/`GSI1SK`), **disperso** y con **proyección `ALL`**. Hoy solo lo usan los recurrentes (`REC#DIA#<dd>`). Un ítem sin `GSI1PK` no entra en el índice ni cuesta escrituras en él.
5. **Stream `NEW_AND_OLD_IMAGES`** solo en `finanzas-datos`.
6. **TTL**: `expiraEn` en `finanzas-datos` y `expiration` en `finanzas-idempotencia`, en segundos desde epoch.
7. **Protecciones y coste:**
   - **Protección contra borrado** activada en las dos tablas.
   - Cifrado con la **clave propiedad de AWS**, la opción por defecto.
   - Clase de tabla `STANDARD`.
   - **Sin PITR** (copias continuas). *Modificado por el ADR 0029: activado en `finanzas-datos` (35 días) al empezar a usar la app con datos reales.*

## Alternativas descartadas
- **Una tabla por contexto**: la propiedad de los ítems quedaría reforzada por IAM, porque cada rol tendría acceso solo a su tabla. A cambio habría un stream y un mapeo del publicador por tabla, y borrar a un usuario obligaría a recorrer todas las tablas. Con tabla única, un `Query` por `PK = USER#<sub>` encuentra todo lo suyo.
- **Capacidad aprovisionada**: obliga a estimar lecturas y escrituras por segundo, y a configurar *autoscaling* o aceptar errores de *throttling*. Con un tráfico tan bajo e irregular, bajo demanda es más simple y no paga capacidad que no se usa.
- **Proyección `KEYS_ONLY` en GSI1**: índice más pequeño, pero el ejecutor de recurrentes tendría que hacer un `GetItem` por cada recurrente del día. `INCLUDE` obligaría a mantener la lista de atributos a mano cada vez que cambie el recurrente.
- **Índices con nombre de negocio** (`porDiaDelMes`): un GSI genérico se puede reutilizar para otro patrón de acceso sin crear un índice nuevo.
- **Stream `NEW_IMAGE` o `KEYS_ONLY`**: `TransaccionModificada` necesita el "antes" y el "después", y un `REMOVE` solo trae la imagen antigua.
- **PITR activado**: permite volver a cualquier segundo de los últimos 35 días, pero se paga por GB y mes. Para un proyecto temporal con pocos datos, se cubre el riesgo de otra forma (ver consecuencias).
- **Clave KMS propia**: tiene coste mensual y está prohibida sin preguntar (CLAUDE.md, sección 4). La clave propiedad de AWS ya cifra los datos guardados.
- **Clase `STANDARD_INFREQUENT_ACCESS`**: abarata el almacenamiento y encarece las peticiones. Compensa con muchos datos poco leídos, que no es el caso.

## Consecuencias
- **La propiedad de los ítems no la garantiza IAM.** La condición `dynamodb:LeadingKeys` solo restringe la clave de partición (`PK`), no los prefijos de la `SK`. Que cada contexto escriba solo sus prefijos lo vigilan los tests, el `revisor-arquitectura` y el ADR 0005. Lo que sí podrá limitar IAM, desde la etapa 3, es que cada usuario acceda solo a su `PK`.
- **Todos los cambios de la tabla pasan por un único stream.** El publicador necesita criterios de filtro (etapa 5) para no invocarse con ítems que no generan eventos (`TAG#`, `EVENTO#`, `SISTEMA`...). Los borrados por TTL también llegan como `REMOVE`.
- **Coste:** se paga por petición y por GB guardado. Con este volumen, céntimos al mes; el presupuesto de $3 avisa si no.
- **Sin PITR, el riesgo principal es una migración que estropee datos.** Mitigación: las migraciones se prueban antes con moto, y antes de una que **reescriba** ítems se hace una **copia bajo demanda** (`aws dynamodb create-backup`), que solo se paga mientras se conserva.
- **Borrar una tabla exige dos pasos** (`update-table --no-deletion-protection-enabled` y después `delete-table`). En la etapa 10, `terraform destroy` de la réplica necesitará `deletion_protection_enabled = false` en ella.
- **El ARN del stream lleva una marca de tiempo** y cambia si se desactiva y se reactiva. Quien lo use lo leerá de `describe-table` (o de Terraform), nunca escrito a mano.
