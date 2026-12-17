// Chips de categoría del formulario rápido (mejora 03, plan 4.4 y 8.2 D1; decisión D8).
//
// Firma que fija este test (función pura, sin red ni React):
//
//   categoriasFrecuentes(
//     transacciones: readonly Pick<Transaccion, "tipo" | "categoria">[],
//     tipo: Tipo,
//   ): Categoria[]
//
// - Las transacciones son la lista del mes que PantallaRegistro ya carga (cualquier orden).
// - Devuelve los valores del contrato ("ALIMENTACION"...), no los nombres en español.
// - GASTO: exactamente 4, **en el orden del catálogo** (no por frecuencia). Las 4 con más
//   movimientos del tipo; empate, gana la que va antes en el catálogo; si hay menos de 4 usadas,
//   se completan con las primeras del catálogo que falten, sin repetir.
// - INGRESO (5 categorías): las 5, en el orden del catálogo.
// - Ignora las de otro tipo y las categorías que no son del catálogo del tipo.
import { describe, expect, it } from "vitest";

import type { Transaccion } from "../api/transacciones";
import { CATEGORIAS_GASTO, CATEGORIAS_INGRESO } from "./catalogos";
import { categoriasFrecuentes } from "./categoriasFrecuentes";

type Movimiento = Pick<Transaccion, "tipo" | "categoria">;

/** `n` movimientos de la misma categoría y tipo. */
function veces(n: number, tipo: Transaccion["tipo"], categoria: string): Movimiento[] {
  return Array.from({ length: n }, () => ({ tipo, categoria: categoria as Transaccion["categoria"] }));
}

const gastos = (n: number, categoria: string) => veces(n, "GASTO", categoria);
const ingresos = (n: number, categoria: string) => veces(n, "INGRESO", categoria);

const PRIMERAS_CUATRO = ["ALIMENTACION", "RESTAURANTES", "TRANSPORTE", "OCIO"];

describe("categoriasFrecuentes, gastos", () => {
  it("con la lista vacía, las cuatro primeras del catálogo", () => {
    expect(categoriasFrecuentes([], "GASTO")).toEqual(PRIMERAS_CUATRO);
  });

  it("las cuatro primeras del catálogo son de verdad las del plan (si el catálogo cambia, este test avisa)", () => {
    expect(CATEGORIAS_GASTO.slice(0, 4).map((c) => c.valor)).toEqual(PRIMERAS_CUATRO);
  });

  it("las 4 más usadas salen en el orden del catálogo, no en el de frecuencia", () => {
    const lista = [...gastos(5, "SALUD"), ...gastos(3, "VIVIENDA"), ...gastos(2, "OCIO"), ...gastos(1, "ROPA")];

    expect(categoriasFrecuentes(lista, "GASTO")).toEqual(["OCIO", "VIVIENDA", "SALUD", "ROPA"]);
  });

  it("solo cuentan las 4 primeras por frecuencia: la quinta se queda fuera aunque tenga movimientos", () => {
    const lista = [...gastos(9, "SALUD"), ...gastos(8, "VIVIENDA"), ...gastos(7, "OCIO"), ...gastos(6, "ROPA"), ...gastos(5, "REGALOS")];

    const chips = categoriasFrecuentes(lista, "GASTO");

    expect(chips).toHaveLength(4);
    expect(chips).not.toContain("REGALOS");
  });

  it("no depende del orden de la lista del mes", () => {
    const lista = [...gastos(5, "SALUD"), ...gastos(3, "VIVIENDA"), ...gastos(2, "OCIO"), ...gastos(1, "ROPA")];

    expect(categoriasFrecuentes([...lista].reverse(), "GASTO")).toEqual(categoriasFrecuentes(lista, "GASTO"));
  });

  it("un empate en el corte lo gana la que va antes en el catálogo", () => {
    // Cinco categorías con 2 movimientos: entran 4 y se queda fuera la última del catálogo.
    const lista = [
      ...gastos(2, "EDUCACION"),
      ...gastos(2, "SUSCRIPCIONES"),
      ...gastos(2, "ROPA"),
      ...gastos(2, "SALUD"),
      ...gastos(2, "OCIO"),
    ];

    expect(categoriasFrecuentes(lista, "GASTO")).toEqual(["OCIO", "SALUD", "ROPA", "SUSCRIPCIONES"]);
  });

  it("un empate entre una usada y las que completan: la más usada entra primero", () => {
    // ROPA tiene 1 y es la única usada: entra, y se completa con las del catálogo (no gana por orden).
    expect(categoriasFrecuentes(gastos(1, "ROPA"), "GASTO")).toEqual(["ALIMENTACION", "RESTAURANTES", "TRANSPORTE", "ROPA"]);
  });

  it("con solo 2 usadas: esas dos más las primeras del catálogo que falten, sin repetir, en el orden del catálogo", () => {
    const lista = [...gastos(3, "ROPA"), ...gastos(1, "VIVIENDA")];

    expect(categoriasFrecuentes(lista, "GASTO")).toEqual(["ALIMENTACION", "RESTAURANTES", "VIVIENDA", "ROPA"]);
  });

  it("si una usada ya es de las primeras del catálogo, no se repite al completar", () => {
    const chips = categoriasFrecuentes(gastos(2, "OCIO"), "GASTO");

    expect(chips).toEqual(PRIMERAS_CUATRO);
    expect(new Set(chips).size).toBe(4);
  });

  it("los ingresos no cuentan para los gastos", () => {
    const lista = [...ingresos(9, "NOMINA"), ...ingresos(4, "FREELANCE"), ...gastos(1, "SALUD")];

    expect(categoriasFrecuentes(lista, "GASTO")).toEqual(["ALIMENTACION", "RESTAURANTES", "TRANSPORTE", "SALUD"]);
  });

  it("solo ingresos en el mes: los gastos vuelven a las cuatro primeras", () => {
    expect(categoriasFrecuentes(ingresos(9, "NOMINA"), "GASTO")).toEqual(PRIMERAS_CUATRO);
  });

  it("una categoría desconocida se ignora, y una de ingreso en un gasto también", () => {
    const lista = [...gastos(9, "INVENTADA"), ...gastos(9, "NOMINA"), ...gastos(1, "SALUD")];

    expect(categoriasFrecuentes(lista, "GASTO")).toEqual(["ALIMENTACION", "RESTAURANTES", "TRANSPORTE", "SALUD"]);
  });

  it("siempre 4, aunque se hayan usado las 12", () => {
    const lista = CATEGORIAS_GASTO.flatMap((c, i) => gastos(i + 1, c.valor));

    const chips = categoriasFrecuentes(lista, "GASTO");

    expect(chips).toHaveLength(4);
    // Las 4 más usadas son las 4 últimas del catálogo (más movimientos cuanto más abajo).
    expect(chips).toEqual(["SUSCRIPCIONES", "EDUCACION", "REGALOS", "OTROS_GASTOS"]);
  });

  it("no modifica la lista que recibe", () => {
    const lista = Object.freeze([...gastos(2, "SALUD"), ...gastos(1, "ROPA")]);

    expect(() => categoriasFrecuentes(lista, "GASTO")).not.toThrow();
    expect(lista).toHaveLength(3);
  });

  it("devuelve una lista nueva cada vez (nadie puede estropear la anterior)", () => {
    const una = categoriasFrecuentes([], "GASTO");
    una.pop();

    expect(categoriasFrecuentes([], "GASTO")).toEqual(PRIMERAS_CUATRO);
  });
});

describe("categoriasFrecuentes, ingresos", () => {
  const TODAS = CATEGORIAS_INGRESO.map((c) => c.valor);

  it("las 5 categorías de ingreso, en el orden del catálogo, con la lista vacía", () => {
    expect(categoriasFrecuentes([], "INGRESO")).toEqual(TODAS);
    expect(TODAS).toEqual(["NOMINA", "FREELANCE", "VENTAS", "REGALOS_RECIBIDOS", "OTROS_INGRESOS"]);
  });

  it("las 5 también con movimientos: la frecuencia no reordena ni recorta", () => {
    const lista = [...ingresos(7, "VENTAS"), ...ingresos(1, "OTROS_INGRESOS"), ...gastos(9, "SALUD")];

    expect(categoriasFrecuentes(lista, "INGRESO")).toEqual(TODAS);
  });
});
