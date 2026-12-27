# 0043: El filtro por categoría se hace en la web

- **Estado:** aceptada (mejora 07)
- **Fecha:** 2026-12-27
- **Decidida por:** el usuario
- **Relacionada con:** ADR 0008 (lista del mes sin paginación, tope de 500) y 0013 (frontend)

## Contexto
La lista solo se podía filtrar por etiqueta y método de pago, y el uso real pide filtrar por categoría. Además, desde Resumen hace falta ver qué movimientos forman el total de una categoría.

## Decisión
- **La web filtra por categoría** sobre el mes que ya entrega `GET /v1/transacciones`, en la lista y en el detalle de Resumen.
- **El filtro por categoría sustituye al de etiqueta** en la lista. La API conserva el parámetro `etiqueta`.
- **El detalle de Resumen pide el mes al abrirse**, no al entrar en la pantalla, y es solo de consulta.

## Alternativas descartadas
- **Añadir `categoria` a la API:** sus filtros se aplican después del tope de 500, así que daría el mismo resultado, a cambio de tocar el contrato y desplegar una Lambda.
- **Llevar de Resumen a la lista de Inicio ya filtrada:** saca a la persona del resumen que está mirando.

## Consecuencias
- Cambiar de categoría en la lista es instantáneo y no gasta peticiones.
- En un mes con más de 500 movimientos pueden faltar los más antiguos, igual que con los filtros de la API: la web lo avisa.
- El resumen se calcula con eventos: durante unos segundos, su total puede no coincidir con el detalle.
