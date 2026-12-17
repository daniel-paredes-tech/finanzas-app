// ESLint del frontend (configuración plana). Lo ejecuta `npm run lint` y, tras cada edición de
// Claude, el hook de calidad del harness.
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

// Sumideros de XSS y almacenamiento persistente prohibidos en todo el código.
const PROPIEDADES_PROHIBIDAS = [
  { object: "document", property: "write", message: "Prohibido (sumidero de XSS)." },
  { property: "insertAdjacentHTML", message: "Prohibido (sumidero de XSS)." },
  // ADR 0013: también por cualquier objeto global, no solo escrito a secas (seguridad, R3).
  ...["window", "globalThis", "self"].map((objeto) => ({
    object: objeto,
    property: "localStorage",
    message: "Prohibido (ADR 0013): usa sessionStorage.",
  })),
];
const EVAL_PROHIBIDO = { name: "eval", message: "Prohibido." };

export default tseslint.config(
  { ignores: ["dist", "node_modules", "src/api/esquema.d.ts"] },
  js.configs.recommended,
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  reactHooks.configs.flat["recommended-latest"],
  {
    languageOptions: {
      globals: globals.browser,
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      // Seguridad (revisión de la etapa 2, R8): el texto de las personas (notas, nombres) se
      // pinta siempre como texto. Nada de HTML construido a mano.
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: "Prohibido: pinta el texto como texto (React lo escapa).",
        },
        {
          selector:
            "AssignmentExpression > MemberExpression.left[property.name=/^(innerHTML|outerHTML)$/]",
          message: "Prohibido: usa textContent o deja que React pinte el texto.",
        },
        {
          // ADR 0034: todo el aspecto sale de los tokens y las capas de estilos.css. Un estilo
          // en línea se saltaría el tema, el modo oscuro, forced-colors y el test de contraste,
          // que solo lee estilos.css. (La CSP no lo bloquearía: React aplica `style` por CSSOM.)
          selector: "JSXAttribute[name.name='style']",
          message: "Prohibido (ADR 0034): usa una clase y los tokens de estilos.css.",
        },
      ],
      "no-restricted-properties": ["error", ...PROPIEDADES_PROHIBIDAS],
      // ADR 0013: los tokens van en sessionStorage. Nada en localStorage, que dura para siempre.
      "no-restricted-globals": [
        "error",
        { name: "localStorage", message: "Prohibido (ADR 0013): usa sessionStorage." },
        EVAL_PROHIBIDO,
      ],
    },
  },
  {
    // ADR 0013, enmienda del tema de color: la única excepción. Este archivo puede usar
    // window.localStorage, y solo él, para guardar el color elegido (una de tres palabras,
    // validada al leer). Los tokens siguen en sessionStorage y el resto del código, sin
    // localStorage. Sigue prohibido escribirlo a secas o por globalThis o self.
    files: ["src/tema/tema.ts"],
    rules: {
      "no-restricted-properties": [
        "error",
        ...PROPIEDADES_PROHIBIDAS.filter((r) => !(r.object === "window" && r.property === "localStorage")),
      ],
      "no-restricted-globals": [
        "error",
        { name: "localStorage", message: "Prohibido (ADR 0013): usa window.localStorage solo aquí." },
        EVAL_PROHIBIDO,
      ],
    },
  },
  {
    // Los archivos de configuración en JS no están en el proyecto de TypeScript.
    files: ["**/*.js"],
    ...tseslint.configs.disableTypeChecked,
  },
);
