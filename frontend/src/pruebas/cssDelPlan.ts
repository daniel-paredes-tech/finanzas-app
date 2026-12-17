// La tabla 3.1 de docs/v2/03-interfaz.md escrita con la gramática obligatoria. Sirve para dos
// cosas: probar el lector de tokens con un CSS que sí cumple la gramática y comprobar que los
// valores del plan, tal cual, cumplen el contraste. No es `estilos.css`: el test de contraste
// también lo lee a él.
export const CSS_DEL_PLAN = `
/* Valores de la tabla 3.1 del plan de la mejora 03. */
@layer tokens, base, componentes, pantallas, ajustes;

@layer tokens {
  :root {
    color-scheme: light dark;
  }

  :root, .muestra-verde { --h: 160; --ca-claro: 0.10; --ca-oscuro: 0.12; }
  :root[data-tema="rosa"], .muestra-rosa { --h: 355; --ca-claro: 0.16; --ca-oscuro: 0.12; }
  :root[data-tema="azul"], .muestra-azul { --h: 260; --ca-claro: 0.16; --ca-oscuro: 0.10; }

  :root {
    --fondo: light-dark(oklch(95.5% 0.03 var(--h)), oklch(19% 0.03 var(--h)));
    --superficie: light-dark(oklch(99.5% 0.006 var(--h)), oklch(25% 0.035 var(--h)));
    --superficie-2: light-dark(oklch(92% 0.045 var(--h)), oklch(31% 0.04 var(--h)));
    --texto: light-dark(oklch(25% 0.04 var(--h)), oklch(96% 0.015 var(--h)));
    --texto-2: light-dark(oklch(44% 0.05 var(--h)), oklch(79% 0.035 var(--h)));
    --acento: light-dark(oklch(50% var(--ca-claro) var(--h)), oklch(78% var(--ca-oscuro) var(--h)));
    --sobre-acento: light-dark(oklch(99.5% 0.006 var(--h)), oklch(20% 0.04 var(--h)));
    --error: light-dark(oklch(50% 0.17 27), oklch(78% 0.12 27));
    --linea: color-mix(in oklch, var(--texto) 12%, var(--superficie));
    --contorno: light-dark(transparent, color-mix(in oklch, var(--texto) 14%, transparent));
    --serie-ingresos: var(--acento);
    --serie-gastos: light-dark(oklch(80% 0.03 var(--h)), oklch(45% 0.03 var(--h)));
    --serie-gastos-trazo: var(--texto-2);
    --distintivo-fondo: oklch(84% 0.16 85);
    --distintivo-texto: oklch(24% 0.05 60);
    --velo: oklch(0% 0 0 / 0.5);
  }

  @media (prefers-contrast: more) {
    :root {
      --texto-2: var(--texto);
      --linea: var(--texto);
      --contorno: var(--texto);
      --serie-gastos-trazo: var(--texto);
    }
  }
}
`;
