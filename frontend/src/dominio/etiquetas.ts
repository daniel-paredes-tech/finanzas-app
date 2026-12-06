// Etiquetas tal como se escriben en un campo: "viaje, Cena " → ["viaje", "Cena"]. La API las
// normaliza y valida (docs/modelo-datos.md): aquí solo se separan.

export function leerEtiquetas(texto: string): string[] {
  return texto
    .split(",")
    .map((e) => e.trim())
    .filter((e) => e !== "");
}
