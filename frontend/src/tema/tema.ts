// Tema de color de la app (ADR 0013, "Tema de color"): verde (el de siempre), rosa o azul.
//
// Es una preferencia visual de este dispositivo, no un dato de la persona: se guarda en
// localStorage, sin API. Se aplica como `data-tema` en <html>, y estilos.css mueve con él el tono
// `--h`, del que sale toda la paleta (acento, fondos, superficies y bordes, en claro y en oscuro,
// con contraste 4,5:1 o más en el texto). main.tsx lo aplica
// antes de pintar la app, así que no se ve un instante el verde al entrar.

export type Tema = "verde" | "rosa" | "azul";

export const TEMA_POR_DEFECTO: Tema = "verde";

export const TEMAS: readonly { valor: Tema; nombre: string }[] = [
  { valor: "verde", nombre: "Verde" },
  { valor: "rosa", nombre: "Rosa" },
  { valor: "azul", nombre: "Azul" },
];

const CLAVE = "finanzas-app.tema";

function esTema(valor: unknown): valor is Tema {
  return TEMAS.some((t) => t.valor === valor);
}

/** El almacenamiento del navegador, o null si no hay (o si acceder a él ya falla). No se exporta:
 * fuera de este archivo solo se puede leer y guardar el tema (revisión de seguridad, R6). */
function almacenDelNavegador(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** El tema guardado; si no hay, si no se conoce o si el almacenamiento falla, el verde. */
export function leerTemaGuardado(almacen: Storage | null = almacenDelNavegador()): Tema {
  try {
    const valor = almacen?.getItem(CLAVE);
    return esTema(valor) ? valor : TEMA_POR_DEFECTO;
  } catch {
    return TEMA_POR_DEFECTO;
  }
}

/** Lo guarda si se puede. Si no (modo privado, almacenamiento lleno), dura hasta recargar. */
export function guardarTema(tema: Tema, almacen: Storage | null = almacenDelNavegador()): void {
  try {
    almacen?.setItem(CLAVE, tema);
  } catch {
    // Sin almacenamiento, el tema se aplica igual en esta sesión.
  }
}

export function aplicarTema(tema: Tema, raiz: HTMLElement = document.documentElement): void {
  raiz.dataset.tema = tema;
}
