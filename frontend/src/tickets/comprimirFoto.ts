// Comprime la foto de un ticket en el navegador antes de subirla (ADR 0024).
//
// - La reduce a LADO_MAXIMO px por el lado largo y la vuelve a codificar en JPEG: una foto de
//   móvil de 3 a 5 MB queda en unos cientos de KB, de sobra para que la IA lea un ticket.
// - Volver a codificarla desde un canvas **quita los metadatos EXIF** (ubicación GPS, modelo del
//   móvil, hora): solo viajan los píxeles (docs/producto.md, "Privacidad").
// - createImageBitmap con `imageOrientation: "from-image"` aplica la orientación EXIF antes de
//   perderla: la foto no sale girada.
//
// jsdom no tiene canvas: las pantallas reciben el compresor inyectado (`Compresor`) y en los tests
// se usa uno falso. Aquí solo es pura la cuenta de las medidas.

export type Compresor = (foto: Blob) => Promise<Blob>;

export const LADO_MAXIMO = 1600;
export const CALIDAD_JPEG = 0.8;

/** Las medidas reducidas (sin ampliar nunca una foto pequeña), redondeadas y de al menos 1 px. */
export function medidasReducidas(ancho: number, alto: number, ladoMaximo = LADO_MAXIMO): { ancho: number; alto: number } {
  const escala = Math.min(1, ladoMaximo / Math.max(ancho, alto));
  return { ancho: Math.max(1, Math.round(ancho * escala)), alto: Math.max(1, Math.round(alto * escala)) };
}

/** No se pudo leer la imagen (formato que el navegador no sabe abrir, archivo dañado...). */
export class FotoIlegible extends Error {
  override name = "FotoIlegible";
}

export const comprimirFoto: Compresor = async (foto) => {
  let imagen: ImageBitmap;
  try {
    imagen = await createImageBitmap(foto, { imageOrientation: "from-image" });
  } catch {
    throw new FotoIlegible("El navegador no ha podido abrir la imagen.");
  }
  try {
    const { ancho, alto } = medidasReducidas(imagen.width, imagen.height);
    const lienzo = document.createElement("canvas");
    lienzo.width = ancho;
    lienzo.height = alto;
    const contexto = lienzo.getContext("2d");
    if (contexto === null) throw new FotoIlegible("El navegador no permite dibujar la imagen.");
    contexto.drawImage(imagen, 0, 0, ancho, alto);
    return await new Promise<Blob>((resolver, rechazar) => {
      lienzo.toBlob(
        (jpeg) => {
          if (jpeg === null) rechazar(new FotoIlegible("No se ha podido comprimir la imagen."));
          else resolver(jpeg);
        },
        "image/jpeg",
        CALIDAD_JPEG,
      );
    });
  } finally {
    imagen.close();
  }
};
