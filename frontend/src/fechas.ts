// Fechas de negocio: en la hora local de la persona, sin zona (docs/modelo-datos.md). Un
// gasto de las 23:30 del 31 es del día 31 aunque en UTC ya sea el 1.

function dosCifras(numero: number): string {
  return String(numero).padStart(2, "0");
}

/** "2026-12-07", en la hora local. */
export function fechaLocal(fecha: Date): string {
  return `${String(fecha.getFullYear())}-${dosCifras(fecha.getMonth() + 1)}-${dosCifras(fecha.getDate())}`;
}

/** "2026-12", en la hora local. */
export function mesLocal(fecha: Date): string {
  return fechaLocal(fecha).slice(0, 7);
}

/** "2026-12" → "2026-11" (y "2026-01" → "2025-12"). */
export function mesAnterior(mes: string): string {
  return desplazarMes(mes, -1);
}

/** "2026-12" → "2027-01". */
export function mesSiguiente(mes: string): string {
  return desplazarMes(mes, 1);
}

function desplazarMes(mes: string, meses: number): string {
  const [anio, numero] = mes.split("-").map(Number);
  // Día 1 a mediodía: ningún cambio de hora ni fin de mes lo mueve a otro mes.
  return mesLocal(new Date(anio ?? 0, (numero ?? 1) - 1 + meses, 1, 12));
}

const NOMBRE_DEL_MES = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const FECHA_CORTA = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" });

function aFecha(texto: string): Date {
  const [anio, mes, dia] = texto.split("-").map(Number);
  return new Date(anio ?? 0, (mes ?? 1) - 1, dia ?? 1, 12);
}

/** "2026-12" → "diciembre de 2026". */
export function nombreDelMes(mes: string): string {
  return NOMBRE_DEL_MES.format(aFecha(`${mes}-01`));
}

const MES_CORTO = new Intl.DateTimeFormat("es-ES", { month: "short" });

/** "2026-12" → "dic" (en los ejes); con `completo`, "diciembre de 2026" (en las ayudas). */
export function mesCorto(mes: string, completo = false): string {
  return completo ? nombreDelMes(mes) : MES_CORTO.format(aFecha(`${mes}-01`)).replace(".", "");
}

/** "2026-12" → "dic 2026": en las tablas, donde el nombre completo no cabe en un móvil. */
export function mesConAnio(mes: string): string {
  return `${mesCorto(mes)} ${mes.slice(0, 4)}`;
}

/** Título de un día de la lista: "Hoy, 16/12", "Ayer, 15/12" o "10/12". */
export function tituloDelDia(fecha: string, hoy: Date): string {
  const diaYMes = diaMes(fecha);
  // Ayer por calendario (día − 1 en hora local), no restando 24 h: el cambio de hora lo rompería.
  const ayer = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() - 1, 12);
  if (fecha === fechaLocal(hoy)) return `Hoy, ${diaYMes}`;
  if (fecha === fechaLocal(ayer)) return `Ayer, ${diaYMes}`;
  return diaYMes;
}

/** "2026-12-07" → "07/12". */
export function diaMes(fecha: string): string {
  return `${fecha.slice(8, 10)}/${fecha.slice(5, 7)}`;
}

/** "2026-12-07" → "7 dic". */
export function fechaCorta(fecha: string): string {
  return FECHA_CORTA.format(aFecha(fecha)).replace(".", "");
}
