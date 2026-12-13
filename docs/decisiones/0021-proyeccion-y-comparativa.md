# 0021: Proyección a fin de mes, "cuánto puedo gastar hoy" y comparativa

- **Estado:** aceptada
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con la aprobación del usuario (decisiones B1 a B7 del plan del bloque B de la etapa 6)

## Contexto
`docs/producto.md` pide la **proyección a fin de mes**, el **"cuánto puedo gastar hoy"** que sale de ella y una **comparativa** con el mes anterior y con la media de los 3 anteriores, por categoría. Las fórmulas están en `docs/api.md`, "Cálculos del dominio":

- Proyección = fijos del mes (registrados + recurrentes pendientes) + (variables hasta hoy ÷ días transcurridos) × días del mes.
- Puedo gastar hoy = (ingresos del mes − fijos totales − variables hasta hoy) ÷ días restantes, incluido hoy.
- Media de 3 meses: solo con los meses que tengan datos.

Hay tres cosas que las fórmulas no resuelven:
1. El `SUMMARY#` guarda los variables **de todo el mes**, y la fórmula pide los de **hasta hoy**: un gasto apuntado hoy con fecha del día 25 ya está en el resumen.
2. **"Hoy"** depende de la zona horaria de la persona, y el servidor no la conoce. No está comprobado que el runtime de Lambda traiga la base de datos de zonas horarias (`zoneinfo`).
3. A principio de mes, antes de apuntar la nómina, no hay ingresos, y la fórmula daría un "puedo gastar" negativo que no significa nada.

## Decisión

### B1. La proyección sale de las copias `INFTX#` del mes
Informes ya tiene una copia de cada movimiento, con su fecha (su modelo de lectura, ADR 0017). Es lo único que distingue lo que ya ha pasado de lo que tiene fecha futura. Son ítems de informes, así que no se rompe ninguna regla de propiedad. Cuesta una `Query` por petición (`movimientos_del_mes`, la misma que usa el recálculo).

### B2. "Hoy" lo envía el cliente
`GET /v1/informes/proyeccion?hoy=AAAA-MM-DD`, con la fecha local del dispositivo. Es el mismo criterio que `/evolucion?hasta=` (ADR 0017): el cliente sabe qué día es para la persona; el servidor, no. La API solo acepta **el día UTC actual ±1**: cubre todas las zonas horarias (de UTC−12 a UTC+14) y rechaza con 400 una fecha absurda. El mes de la proyección es el de `hoy`. El dominio recibe un `date` y sigue siendo puro.

### B3. Los variables con fecha futura se suman, sin extrapolarlos
- **Variables hasta hoy:** gastos variables con fecha ≤ hoy. Son los únicos que se extrapolan.
- **Variables futuros:** gastos variables del mes con fecha > hoy. Ya se sabe que se gastarán, así que se suman tal cual a la proyección.
- **Fijos:** todos los del mes, tengan la fecha que tengan.
- **Ingresos:** todos los del mes. Si la persona apuntó la nómina con fecha del día 28, es porque cuenta con ella.

Fórmulas definitivas:
- `proyeccion = fijos + recurrentesPendientes + redondear(variablesHastaHoy × diasDelMes ÷ diasTranscurridos) + variablesFuturos`
- `puedoGastarHoy = suelo((ingresos − fijos − recurrentesPendientes − variablesHastaHoy − variablesFuturos) ÷ diasRestantes)`

Con `diasTranscurridos = día de hoy` (el día 1 vale 1) y `diasRestantes = diasDelMes − día de hoy + 1` (incluido hoy: el último día vale 1). Nunca se divide entre cero.

### B4. Sin ingresos en el mes, no hay "puedo gastar hoy"
`puedoGastarHoy = null` y `motivoSinPuedoGastar = "SIN_INGRESOS"`. Con ingresos y un resultado negativo, se devuelve el negativo y el frontend lo muestra como aviso.

### B5. Redondeo, solo con enteros
- La extrapolación se redondea al céntimo más cercano, con los ,5 lejos del cero (como la tasa de ahorro).
- "Puedo gastar hoy" se redondea **hacia abajo** (suelo, también con negativos): nunca se sugiere gastar un céntimo más de lo que hay.
- Ni floats ni `Decimal`: `divmod` de enteros, como en `tasa_ahorro.py`.

### B6. Recurrentes pendientes: 0 hasta la etapa 7
La respuesta lleva `recurrentesPendientes` desde ya, con valor 0. En la etapa 7, informes tendrá su propia copia de los recurrentes (por eventos, nunca leyendo `REC#`) y el campo tendrá valor sin cambiar el contrato. El caso de uso lo recibe por un puerto (`RecurrentesPendientes`) que hoy devuelve 0.

### B7. Comparativa desde los `SUMMARY#`
`GET /v1/informes/comparativa?mes=AAAA-MM` (obligatorio, como en `/resumen`):
- lee los resúmenes de `mes − 3` a `mes` (una `Query`, `listar`);
- **mes anterior**: el `SUMMARY` de `mes − 1`, o todo a 0 si no existe;
- **media de 3 meses**: la de `mes − 3`, `mes − 2` y `mes − 1`, **solo los que tienen datos** (`numTransacciones > 0`). La respuesta dice cuántos se usaron (`mesesEnLaMedia`, de 0 a 3). Con 0, la media es `null`. Se redondea al céntimo, con los ,5 lejos del cero;
- por categoría: la unión de las categorías de los cuatro meses, en orden alfabético. Una categoría que falta en un mes vale 0 en ese mes. Informes no conoce el catálogo (ADR 0017), así que no separa las de ingreso y las de gasto: lo hace el frontend, que sí lo conoce;
- además, los totales de ingresos y gastos con la misma estructura.

## Alternativas descartadas
- **Proyección desde el `SUMMARY`:** no distingue lo de hoy de lo futuro (contexto, punto 1).
- **"Hoy" en el servidor con la hora de Madrid:** daría el día equivocado a quien viaja y depende de `zoneinfo` en el runtime (sin comprobar). Una regla propia de horario de verano sería código que mantener sin necesidad.
- **Un "puedo gastar" negativo sin ingresos:** un aviso falso cada principio de mes.
- **Extrapolar también los variables futuros:** se contarían dos veces.
- **Media con los meses vacíos a 0:** con 1 mes de historia, la media saldría dividida entre 3.

## Consecuencias
- `/proyeccion` cuesta una `Query` de las copias del mes. Con el uso previsto, irrelevante. Sus datos dependen de que las copias estén bien: si se pierden eventos, se corrigen con `scripts/reconciliar-informes.sh` (ADR 0017, punto 7).
- Las dos rutas nuevas necesitan su entrada en `RouteSettings` (5 / 10). Sin ella, heredan el límite estricto de las escrituras (ADR 0019).
- Se actualizan `docs/api.md` (las fórmulas definitivas) y el contrato.
