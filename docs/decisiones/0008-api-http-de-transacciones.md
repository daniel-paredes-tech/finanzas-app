# 0008: API HTTP de transacciones

- **Estado:** aceptada (la decisión 7 la sustituye el ADR 0011, etapa 3; la 9 y la 10 se añaden en la etapa 4)
- **Fecha:** 2026-12-03

## Contexto
La etapa 2 publica la primera API: el CRUD de transacciones. Hay que decidir el tipo de API de API Gateway, cómo se reparten las rutas entre Lambdas, el formato de las rutas y de los errores, y qué identidad se usa mientras no hay login (Cognito llega en la etapa 3).

## Decisión
1. **API Gateway HTTP API** (no REST API), una para toda la app (`finanzas-api`), con:
   - Stage `$default` con despliegue automático.
   - Throttling por defecto de 5 peticiones/s y ráfaga de 10.
   - CORS limitado a `http://localhost:5173` (y al dominio de CloudFront en la etapa 4).
   - Integración `AWS_PROXY` con payload **2.0**.
2. **Una Lambda por contexto y tipo de disparador** (ADR 0001): `finanzas-transacciones-api` atiende las 5 rutas de transacciones con el router de Powertools (`APIGatewayHttpResolver`). Cada ruta solo traduce y llama a su caso de uso.
3. **Rutas `/v1/transacciones/{fecha}/{id}`**: la fecha forma parte de la clave (SK `TX#<fecha>#<id>`). Con ella en la ruta, `GET`, `PUT` y `DELETE` van directos al ítem, sin un índice extra.
   - El `id` de la ruta admite `[A-Za-z0-9-]{1,128}`, no solo UUID v4, porque las transacciones de otros orígenes tendrán ids deterministas (ADR 0005). Solo el `POST` exige UUID v4.
4. **Contrato primero** (`contratos/api/openapi.yaml`, OpenAPI 3.1). Los tests comprueban que:
   - El contrato es válido y sus esquemas aceptan y rechazan lo que deben.
   - Sus listas coinciden con las del dominio y con los tipos de error de `compartido/problemas.py`.
   - Cada respuesta del handler (en los tests de integración) cumple el contrato.
5. **Errores RFC 9457** (`application/problem+json`):
   - `type` es una URN (`urn:finanzas:problema:<codigo>`), que identifica el problema sin inventar un dominio.
   - El 400 incluye `errores` (campo y mensaje), todos a la vez.
   - Los mensajes nunca incluyen importes ni notas.
6. **Validación en dos capas**: la **forma** en el borde (`entrada/peticion.py`: cabeceras, ruta, query, campos que faltan o sobran) y las **reglas** en el dominio (`DatosTransaccion`). Un ítem guardado que no cumple el dominio es un **500**, no un 400. La identidad, desde la etapa 3, la comprueba `compartido/identidad.py` (ADR 0011).
7. ~~**Identidad temporal**: cabecera `x-usuario-prueba` con un UUID v4. Sin ella, o con otro formato, 401. Se declara en el contrato como esquema de seguridad `apiKey`, para que en la etapa 3 baste con cambiarlo por el JWT.~~ **Sustituida por el ADR 0011** (etapa 3): authorizer JWT de Cognito y usuario desde `claims.sub`; la cabecera ya no existe.
8. **Importes en céntimos enteros también en la API** (`importeCentimos`), nunca con decimales.
9. **Tope del listado del mes** (etapa 4, revisión de seguridad de la etapa 3, R1): `GET /v1/transacciones` devuelve como mucho **500** transacciones, las de **fecha más reciente**, con `truncado: true` si hay más. El caso de uso pide 501 al repositorio para saberlo sin contar. El adaptador lee hacia atrás (`ScanIndexForward=False`) y su `Limit` nunca pasa de lo que falta, así que lo que se lee (y se paga) está acotado. Los filtros (`etiqueta`, `metodoPago`) se aplican **después** del tope. Decidido por Claude con la aprobación del usuario.
10. **Origen en el alta** (etapa 4, ADR 0005): el `POST` acepta `origen` `MANUAL` (por defecto) o `PLANTILLA` con su `origenId` (UUID v4). Qué orígenes admite la API lo comprueba el **borde** (`peticion.origen_de_cuerpo`): el dominio admite todos, porque el futuro consumidor de `TransaccionSolicitada` creará `RECURRENTE` e `IMPORTACION`. El `PUT` no admite `origen` ni `origenId`. `origenId` se añadió al ítem **sin subir `schemaVersion`**: es opcional y su ausencia ya significa "sin valor".

## Alternativas descartadas
- **REST API**: más funciones (validación de peticiones, planes de uso, WAF), pero más cara y más compleja. El authorizer JWT, que es lo que necesitamos, lo trae HTTP API de serie.
- **Una Lambda por ruta**: cinco funciones, cinco roles y cinco grupos de logs para un mismo contexto que comparte repositorio y permisos. Más arranques en frío y nada que ganar en mínimo privilegio.
- **SK `TX#<id>` y la fecha en un índice**: ver ADR 0002.
- **`type: about:blank`** o URLs de un dominio propio en los errores: `about:blank` no distingue los problemas, y no tenemos dominio (Route 53 está fuera de este proyecto).
- **Validar el cuerpo con el JSON Schema del contrato dentro de la Lambda**: añadiría una dependencia al zip y duplicaría las reglas del dominio. El contrato se comprueba en los tests.
- **Paginación con `Limit` y un cursor en el contrato** (en lugar del tope): más general, pero el cursor (la `LastEvaluatedKey`) hay que firmarlo o validarlo, y el cliente tiene que ir pidiendo páginas. Un mes personal rara vez llega a 500 movimientos; si llega, `truncado` lo avisa y entonces se valora.
- **Authorizer `AWS_IAM` mientras no hay Cognito** (`curl --aws-sigv4`): más seguro, pero es trabajo que se tira en la etapa 3. Se acepta el riesgo con throttling bajo y datos ficticios (decisión 6 de la etapa 2).

## Consecuencias
- *(Resuelto en la etapa 3, ADR 0011.)* **Hasta la etapa 3, la API no tiene autenticación real**: cualquiera con la URL y un UUID puede escribir. Mitigaciones: throttling bajo, solo datos ficticios y no difundir la URL (el repositorio es privado; antes de hacerlo público, ver `docs/estado.md`).
- Los **429** del throttling y los fallos de integración los genera API Gateway con su propio formato (`{"message": ...}`). Está documentado en el contrato.
- Powertools solo serializa el cuerpo a JSON con `content-type: application/json`. El handler serializa él mismo todas las respuestas (también las `problem+json`), y un test lo comprueba.
- **Límites en el borde** (revisión de seguridad de la etapa 2): el cuerpo, como mucho 16 KB (una transacción válida ocupa unos 2 KB); como mucho 20 errores por respuesta, con los nombres de campo del cliente recortados a 64 caracteres; como mucho 10 etiquetas, contadas antes de normalizar. Así ni el trabajo de la Lambda ni el tamaño de la respuesta crecen con la petición. El cuerpo se lee con `decoded_body`, por si API Gateway lo entrega en base64.
- **Prohibido en AWS** (registran el evento entero, con importes y notas, en CloudWatch): las variables `POWERTOOLS_LOGGER_LOG_EVENT=true`, `POWERTOOLS_DEV` y `POWERTOOLS_EVENT_HANDLER_DEBUG`, y `log_event=True` en el `Logger`. Lo mismo `capture_response=True` en el `Tracer` (guardaría la respuesta en X-Ray). Para depurar, el `correlation_id` y los logs de acceso bastan.
- Con `truncado: true`, un filtro puede no ver coincidencias de los primeros días del mes, y el informe del mes (etapa 5) no debe basarse en este listado: lo calcula el proyector desde los ítems.
- El cliente debe enviar la fecha **actual** de la transacción en la ruta. Si la mueve, la respuesta trae la ruta nueva en `Location`.
