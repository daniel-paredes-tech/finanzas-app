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
