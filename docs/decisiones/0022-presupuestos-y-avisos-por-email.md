# 0022: Presupuestos y avisos por email

- **Estado:** aceptada e implementada (etapa 7, bloque A)
- **Fecha:** 2026-12-08
- **Decidida por:** Claude, con la aprobación del usuario (decisiones D1, D2, D6 y D7 del plan de la etapa 7; "haz lo que creas mejor" en la alarma y la prueba del email)

## Contexto
`docs/producto.md` (9) pide presupuestos por categoría con aviso por email, y `docs/etapas.md` (etapa 7) fija el criterio: **superar un presupuesto envía un único email**. Lo gastado en el mes lo calcula informes (`SUMMARY#`) y llega con `ResumenMensualRecalculado`, que puede llegar repetido, varias veces en el mismo mes (cada gasto lo recalcula) y desordenado. Un email no se puede deshacer: hay que impedir el segundo envío antes de enviar (CLAUDE.md 3.5). La app la usan varias personas, y cada aviso solo debe llegar a la suya.

## Decisión

### 1. API: un presupuesto por categoría, con bloqueo optimista (D2)
- `GET /v1/presupuestos`, `GET /v1/presupuestos/{categoria}`, `PUT /v1/presupuestos/{categoria}` y `DELETE /v1/presupuestos/{categoria}`. Solo categorías de gasto; la categoría es la identidad (`BUDGET#<categoria>`).
- El `PUT` **crea con `If-None-Match: *`** (si ya existe, 412) y **cambia con `If-Match`** (404 si no existe, 412 si la versión no es la actual). Sin ninguna, 428; con las dos, 400. Así cada presupuesto tiene su bloqueo optimista y dos dispositivos no se pisan, sin un `POST` ni `Idempotency-Key`: las condiciones ya hacen que repetir no cambie nada dos veces. Crear dos veces da 412 aunque sea idéntico (el cliente lee y sigue).
- Superar es **pasar** del límite (`gastado > límite`): gastar justo el límite es cumplirlo.

### 2. Un ítem de marca por categoría y mes, no `ultimoAvisoMes` en el presupuesto
`docs/modelo-datos.md` preveía `ultimoAvisoMes` dentro de `BUDGET#`. Se cambia a un ítem propio: `PK = USER#<sub>`, `SK = AVISOPRES#<categoria>#<YYYY-MM>`, con `expiraEn`. Motivos:
- Si la marca viviera en `BUDGET#`, el consumidor escribiría en el mismo ítem que edita la persona: o sube `version` (y su siguiente `PUT` da un 412 que no entiende) o no la sube (y un `PutItem` completo de la API la pisa).
- Borrar y volver a crear el presupuesto en el mismo mes perdería la marca y repetiría el email. Con el ítem aparte, no (lo prueba la E2E).
- Deshacer la marca (punto 4) es un `DeleteItem` sin tocar el presupuesto.

La marca no es editable (sin `version`), no está en el filtro del stream (no produce eventos) y caduca el primer día del **segundo** mes siguiente: un mes pasado ya no se avisa (punto 3), así que después no sirve para nada.

### 3. Solo se avisa del mes en curso o posteriores (D6)
Si el resumen es de un mes anterior al actual (en hora peninsular), no se lee nada ni se avisa: corregir un gasto de octubre en diciembre no manda un email de octubre. Un mes futuro sí (gastos con fecha futura).

### 4. Marcar, enviar y, si el envío falla, desmarcar (D7)
Por cada presupuesto superado: `PutItem` de la marca con `attribute_not_exists(PK)`. Si ya estaba, nada más. Si es nueva, se publica en SNS. Si la publicación falla, se borra la marca y se relanza el error: Lambda reintenta y el aviso sale en el reintento. Los avisos ya enviados conservan su marca.
- **Hueco aceptado:** si la Lambda muere justo entre marcar y publicar, ese aviso se pierde (como mucho uno). Es preferible a enviar dos.
- **Hueco aceptado en el otro sentido** (revisión de arquitectura de la etapa 7, R2): `Publish` de SNS no es idempotente en un tema estándar. Si SNS publica pero su respuesta se pierde (un *timeout*), botocore o el reintento de Lambda (tras desmarcar) vuelven a publicar: dos emails. Es muy poco probable y no tiene arreglo completo sin un tema FIFO (que no admite email).
- **Evento atrasado:** un resumen viejo que dijera "superado" cuando el actual ya no lo está podría avisar de más. Es muy improbable (tendría que llegar después del más nuevo) y el coste es un email; no se compara `resumen.version`.

### 5. Email por SNS: un tema y una *filter policy* por persona (D1)
- Tema `finanzas-avisos`, cifrado con `alias/aws/sns` (clave gestionada por AWS, sin KMS propio). Cada mensaje lleva el atributo `usuarioId` (el `sub`) y cada suscripción de email, la *filter policy* `{"usuarioId": ["<sub>"]}`.
- **Riesgo:** una suscripción **sin** filtro recibiría los avisos de todos. Mitigación: se crean solo con el filtro (`docs/comandos/etapa-7.sh`) y `scripts/probar-presupuestos.sh` **comprueba** que cada suscripción confirmada tiene un filtro con exactamente un `usuarioId` y alcance `MessageAttributes` (revisión de seguridad de la etapa 7, B1).
- **Para la próxima prueba del email** (revisión de seguridad R5): en vez de ampliar el filtro de la suscripción real del propietario (un error al editarlo, como dejarlo vacío, le haría recibir los avisos de todos), usar una suscripción aparte con otra dirección (por ejemplo, un alias `+prueba`) filtrada solo al `sub` de `prueba-a`.
- El email lleva la categoría, el mes, el límite y lo gastado; ni transacciones ni notas. El asunto va sin tildes: SNS lo exige en ASCII. Las direcciones no se escriben en `docs/` (`<EMAIL>`).
- La persona confirma la suscripción con el enlace que le manda AWS; hasta entonces no recibe nada.

### 6. Fecha peninsular sin `zoneinfo`
"Mes actual" es el de la España peninsular (D5). El runtime de Python de Lambda no garantiza la base de datos de zonas horarias y las Lambdas no empaquetan dependencias (ADR 0010), así que `compartido/hora_peninsular.py` aplica la regla de la UE (UTC+2 del último domingo de marzo al último de octubre, a la 01:00 UTC). Lo usará también recurrentes (ADR 0023).

## Alternativas descartadas
- **SES:** permite plantillas y un remitente propio, pero exige verificar cada dirección mientras la cuenta está en el *sandbox* y, para salir, un dominio. Sin dominio (CLAUDE.md, "Coste"), SNS basta.
- **Un tema por persona:** sin riesgo de filtro olvidado, pero un recurso (y una política del rol) por persona nueva.
- **`PUT` de la lista entera de presupuestos:** una sola petición, pero sin bloqueo optimista por categoría: editar desde dos dispositivos pisaría cambios.
- **Enviar y después marcar:** nunca pierde un aviso, pero un fallo al marcar (o dos entregas a la vez) manda dos emails.
- **`ultimoAvisoMes` en `BUDGET#`:** ver el punto 2.

## Consecuencias
- Dos Lambdas nuevas (`finanzas-presupuestos-api`, `finanzas-alertas-presupuesto`), con los recursos de un consumidor del ADR 0016 y los 2 roles añadidos al corte de Budgets.
- La cola `finanzas-alertas-presupuesto-fallidos` **no tiene alarma**: ya hay 10 (las gratuitas). La prueba E2E comprueba que está vacía. Si se libera una alarma, es la primera candidata.
- Los avisos dependen de informes: si el proyector del resumen falla, no hay aviso hasta el siguiente recálculo.
- Cada persona nueva necesita su suscripción con su filtro (y confirmarla).

## Implementación (etapa 7, 08/12/2026)
- Código en `backend/contextos/presupuestos/`; contrato en `openapi.yaml` (con la excepción `PUT_QUE_CREAN` en `test_openapi.py`); test de contrato informes → presupuestos en `tests/contratos/test_presupuestos.py`.
- `scripts/probar-presupuestos.sh`: 0 fallos. Tres recálculos por encima del límite, el mismo resumen reenviado dos veces y el presupuesto borrado y vuelto a crear dejan **una** marca y **una** ejecución con aviso (contada en los logs). Ningún importe en los logs.
- Prueba del email: SNS no admite dos suscripciones del mismo email en un tema, así que el filtro de la suscripción del propietario se amplió al `sub` de `prueba-a` durante la E2E (tras 10 minutos: un cambio de filtro tarda hasta 15) y se restauró después. Llegó **un único email** (comprobado por el usuario).
