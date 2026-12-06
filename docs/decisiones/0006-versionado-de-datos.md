# 0006: Versionado de datos

- **Estado:** aceptada
- **Fecha:** 2026-12-02

## Contexto
DynamoDB no tiene esquema: no existe un `ALTER TABLE`, y en la misma tabla conviven ítems escritos por versiones distintas del código. El modelo va a cambiar etapa a etapa (la etapa 5 añade proyecciones, el ADR 0005 puede cambiar cómo se crean las transacciones), y la app es para uso real: los datos de abril tienen que seguir leyéndose en diciembre.

Hay tres problemas distintos:
1. **Forma**: un ítem antiguo puede no tener un atributo nuevo, o tenerlo con otro nombre o formato.
2. **Cambios que no se arreglan al leer**: si cambia una clave (PK, SK, GSI1) o hay que rellenar o borrar datos, un `Query` no ve lo que solo se corrige en memoria.
3. **Ediciones concurrentes**: la app se usa desde varios dispositivos; dos ediciones del mismo ítem no deben pisarse en silencio.

Además, desplegar una Lambda no es atómico con los datos: durante un momento (o tras volver a una versión anterior) conviven el código viejo y el nuevo.

## Decisión
Tres niveles, cada uno para uno de los problemas (CLAUDE.md 3.4, reglas en `docs/modelo-datos.md`):

1. **`schemaVersion` por ítem y upcasters al leer.**
   - Cada `tipoEntidad` tiene una versión actual; el contexto dueño siempre escribe en ella.
   - Al leer, el adaptador de infraestructura pasa el ítem por una **cadena de upcasters** (`v1 → v2 → v3`), funciones puras `dict → dict`, una por paso. El dominio solo conoce la versión actual.
   - La cadena es una clase de `compartido/upcasters.py` que **cada contexto construye** en su `infraestructura/` con sus propios pasos. No hay registro global.
   - Leer **nunca reescribe** el ítem (*upcasting* perezoso): queda en la versión actual la próxima vez que se guarde por una edición real.
   - Sin `schemaVersion`, o con una versión mayor que la actual: **error**.
2. **Migraciones numeradas para lo que no se arregla al leer.**
   - `backend/migraciones/NNNN_descripcion.py`, contiguas desde `0001`, con `subir()` idempotente.
   - `scripts/migrar.sh` las ejecuta **en local** con `AWS_PROFILE=finanzas`, aplica solo las pendientes y en orden, y registra cada una en `SISTEMA`/`MIGRACION#<NNNN>` **después** de que `subir()` termine bien, con `attribute_not_exists(PK)`.
   - Una migración aplicada no se edita ni se renumera.
3. **Bloqueo optimista para las ediciones concurrentes** (se implementa en la etapa 2).
   - Los ítems editables llevan `version` (desde 1). Cada actualización usa `ConditionExpression: version = :esperada` y la incrementa.
   - En la API: `ETag` en el `GET`, `If-Match` obligatorio en `PUT`/`DELETE`, y **412** si no coincide.

Los **eventos** se versionan aparte, con `detail.version`, y sus consumidores aceptan la versión actual y la anterior (CLAUDE.md 3.4, `docs/eventos.md`).

## Alternativas descartadas
- **Solo migraciones, sin upcasters** (reescribir toda la tabla en cada cambio de forma): cada cambio exigiría un `Scan` completo y coordinar a la vez el despliegue del código y el de los datos. Con upcasters, el código nuevo lee los dos formatos desde el primer momento.
- **Upcaster que reescribe el ítem al leerlo** (*read-repair*): cada lectura podría convertirse en una escritura. Eso emitiría un `MODIFY` en el stream, y por tanto un `TransaccionModificada` falso y un recálculo del resumen, y además subiría `version` y rompería el `If-Match` de otro dispositivo sin que nadie hubiera editado nada.
- **Registro global de upcasters** (decoradores que se apuntan al importar un módulo): estado oculto que depende del orden de los imports, y cualquier contexto podría registrar upcasters para entidades de otro, en contra de la propiedad de los ítems (ADR 0001).
- **Suponer v1 si falta `schemaVersion`**: escondería un fallo del escritor en lugar de mostrarlo.
- **Rebajar o ignorar una versión futura**: al volver a una versión anterior de la Lambda, guardar ese ítem borraría los atributos que el código viejo no conoce.
- **Registrar la migración antes de ejecutarla** (o con un estado `EN_CURSO`): si el proceso muere a mitad, la migración quedaría marcada como aplicada sin estarlo, o habría que gestionar bloqueos que caducan. Exigir `subir()` idempotente es más simple y cubre también los reintentos.
- **Ejecutar las migraciones en una Lambda o en Step Functions**: más recursos y otro rol IAM para algo que se ejecuta pocas veces y a mano. Se reconsiderará si llega un despliegue automático (CI/CD).
- **"Gana la última escritura"** en vez de bloqueo optimista: un dispositivo pisaría en silencio los cambios del otro. El bloqueo pesimista (ítems de bloqueo con TTL) es más complejo y bloquea a un dispositivo que se queda sin conexión.

## Consecuencias
- Todo adaptador de lectura pasa por su cadena de upcasters, y cada paso tiene sus tests.
- En la tabla conviven versiones antiguas **de forma indefinida**. Un upcaster no se puede borrar mientras queden ítems en la versión que convierte. Para retirarlo, primero una migración reescribe esos ítems y después se borra el paso.
- Una migración que reescriba ítems `TX#` o `SUMMARY#` emitirá un `MODIFY` por ítem en el stream y, desde la etapa 5, eventos de dominio. Las proyecciones se recalculan, así que el resultado es correcto, pero cuesta invocaciones: hay que tenerlo en cuenta al escribir esas migraciones. Los ítems `SISTEMA` no generan eventos (filtro del publicador, `docs/arquitectura.md`).
- **Actualización de la etapa 5 (2026-12-06):**
  - **Upcasters de ítems leídos fuera de su contexto** (el publicador lee `TX#` y `SUMMARY#`): no se copian ni se exportan sueltos. Cada contexto dueño expone un traductor público (`contextos/<x>/publicacion/`) que aplica su cadena. Solo lo importan `plataforma/` y `migraciones/` (ADR 0015).
  - **Atributos opcionales sin subir `schemaVersion`:** añadir un atributo opcional que el código ya trata como ausente (`origenId`, ADR 0005; `correlationId`, ADR 0015) no cambia la forma de forma incompatible, así que no lleva upcaster. Subir la versión queda para cambios que el código anterior no sabría leer.
  - **Las migraciones son una excepción aceptada a "solo el dueño escribe"** (ADR 0001, `docs/modelo-datos.md`): escriben ítems de cualquier contexto con el código de ese contexto. La primera que escribe en bloque es la 0002 (relleno de informes, ADR 0017).
- Volver a una versión anterior de una Lambda falla con un error claro en los ítems escritos por la versión nueva, en lugar de corromperlos.
- Si dos ejecuciones de `migrar.sh` coinciden, las dos pueden ejecutar `subir()`. Es aceptable porque es idempotente, y solo una registra la migración.
- Las migraciones quedan fuera de Terraform: son un paso manual que el README (etapa 10) tendrá que explicar.
