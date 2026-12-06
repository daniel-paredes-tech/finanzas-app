// ESLint del frontend (configuración plana). Lo ejecuta `npm run lint` y, tras cada edición de
// Claude, el hook de calidad del harness.
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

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
      ],
      "no-restricted-properties": [
        "error",
        { object: "document", property: "write", message: "Prohibido (sumidero de XSS)." },
        { property: "insertAdjacentHTML", message: "Prohibido (sumidero de XSS)." },
        // ADR 0013: también por cualquier objeto global, no solo escrito a secas (seguridad, R3).
        ...["window", "globalThis", "self"].map((objeto) => ({
          object: objeto,
          property: "localStorage",
          message: "Prohibido (ADR 0013): usa sessionStorage.",
        })),
      ],
      // ADR 0013: los tokens van en sessionStorage. Nada en localStorage, que dura para siempre.
      "no-restricted-globals": [
        "error",
        { name: "localStorage", message: "Prohibido (ADR 0013): usa sessionStorage." },
        { name: "eval", message: "Prohibido." },
      ],
    },
  },
  {
    // Los archivos de configuración en JS no están en el proyecto de TypeScript.
    files: ["**/*.js"],
    ...tseslint.configs.disableTypeChecked,
  },
);
