// Listas de la API con sus nombres en español, para los desplegables y la lista del mes.
//
// Los valores salen del contrato (tipos generados de openapi.yaml). La comprobación de abajo
// hace que la web no compile si el contrato añade un valor que aquí falta (o al revés): las
// listas no pueden separarse sin que se note, igual que las del backend (test de contrato).

import type { components } from "../api/esquema";

type Esquemas = components["schemas"];
export type Tipo = Esquemas["Tipo"];
export type CategoriaGasto = Esquemas["CategoriaGasto"];
export type CategoriaIngreso = Esquemas["CategoriaIngreso"];
export type Categoria = CategoriaGasto | CategoriaIngreso;
export type MetodoPago = Esquemas["MetodoPago"];
export type NaturalezaGasto = Esquemas["NaturalezaGasto"];

export interface Opcion<V extends string> {
  valor: V;
  nombre: string;
}

export const CATEGORIAS_GASTO = [
  { valor: "ALIMENTACION", nombre: "Alimentación" },
  { valor: "RESTAURANTES", nombre: "Restaurantes" },
  { valor: "TRANSPORTE", nombre: "Transporte" },
  { valor: "OCIO", nombre: "Ocio" },
  { valor: "VIVIENDA", nombre: "Vivienda" },
  { valor: "SUMINISTROS", nombre: "Suministros" },
  { valor: "SALUD", nombre: "Salud" },
  { valor: "ROPA", nombre: "Ropa" },
  { valor: "SUSCRIPCIONES", nombre: "Suscripciones" },
  { valor: "EDUCACION", nombre: "Educación" },
  { valor: "REGALOS", nombre: "Regalos" },
  { valor: "OTROS_GASTOS", nombre: "Otros gastos" },
] as const satisfies readonly Opcion<CategoriaGasto>[];

export const CATEGORIAS_INGRESO = [
  { valor: "NOMINA", nombre: "Nómina" },
  { valor: "FREELANCE", nombre: "Freelance" },
  { valor: "VENTAS", nombre: "Ventas" },
  { valor: "REGALOS_RECIBIDOS", nombre: "Regalos recibidos" },
  { valor: "OTROS_INGRESOS", nombre: "Otros ingresos" },
] as const satisfies readonly Opcion<CategoriaIngreso>[];

export const METODOS_PAGO = [
  { valor: "TARJETA", nombre: "Tarjeta" },
  { valor: "EFECTIVO", nombre: "Efectivo" },
  { valor: "BIZUM", nombre: "Bizum" },
  { valor: "TRANSFERENCIA", nombre: "Transferencia" },
] as const satisfies readonly Opcion<MetodoPago>[];

export const NATURALEZAS = [
  { valor: "VARIABLE", nombre: "Variable" },
  { valor: "FIJO", nombre: "Fijo" },
] as const satisfies readonly Opcion<NaturalezaGasto>[];

// --- Comprobación en tiempo de compilación: cada lista tiene todos los valores del contrato.
type Completa<Contrato, Lista extends readonly Opcion<string>[]> = [
  Exclude<Contrato, Lista[number]["valor"]>,
] extends [never]
  ? true
  : { faltan: Exclude<Contrato, Lista[number]["valor"]> };

export const LISTAS_COMPLETAS: [
  Completa<CategoriaGasto, typeof CATEGORIAS_GASTO>,
  Completa<CategoriaIngreso, typeof CATEGORIAS_INGRESO>,
  Completa<MetodoPago, typeof METODOS_PAGO>,
  Completa<NaturalezaGasto, typeof NATURALEZAS>,
] = [true, true, true, true];

/**
 * El método también se guarda en los ingresos: cobrar en efectivo o por Bizum cambia el dinero
 * que tienes en cada sitio (totales por método, docs/producto.md, 7). Pero en un ingreso no se
 * "paga": se pregunta cómo se recibe.
 */
export function etiquetaDelMetodo(tipo: Tipo): string {
  return tipo === "GASTO" ? "Método de pago" : "Cómo lo recibes";
}

/** Un ingreso, por defecto, llega por transferencia (una nómina casi siempre). */
export const METODO_INGRESO_POR_DEFECTO: MetodoPago = "TRANSFERENCIA";

export function categoriasDe(tipo: Tipo): readonly Opcion<Categoria>[] {
  return tipo === "GASTO" ? CATEGORIAS_GASTO : CATEGORIAS_INGRESO;
}

const NOMBRES = new Map<string, string>(
  [...CATEGORIAS_GASTO, ...CATEGORIAS_INGRESO, ...METODOS_PAGO, ...NATURALEZAS].map((o) => [o.valor, o.nombre]),
);

/** El nombre en español de un valor de cualquiera de las listas (o el valor, si no está). */
export function nombreDe(valor: string): string {
  return NOMBRES.get(valor) ?? valor;
}
