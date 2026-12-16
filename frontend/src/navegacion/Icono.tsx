// Iconos de la barra de navegación (formas de la maqueta B). Atributos de presentación del SVG,
// no estilos en línea: heredan el color del botón con currentColor y el lector de pantalla los
// ignora, porque el texto del botón ya dice el destino.

export type NombreIcono = "inicio" | "resumen" | "tickets" | "mas";

export function Icono({ nombre }: { nombre: NombreIcono }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="22"
      height="22"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinejoin="round"
      strokeLinecap="round"
      aria-hidden="true"
      focusable="false"
    >
      {nombre === "inicio" && <path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z" />}
      {nombre === "resumen" && <path d="M5 20V11M12 20V4M19 20v-7" />}
      {nombre === "tickets" && (
        <>
          <path d="M3 8h4l2-3h6l2 3h4v12H3z" />
          <circle cx="12" cy="13.5" r="3.5" />
        </>
      )}
      {nombre === "mas" && (
        <>
          <rect x="4" y="4" width="6" height="6" rx="2" />
          <rect x="14" y="4" width="6" height="6" rx="2" />
          <rect x="4" y="14" width="6" height="6" rx="2" />
          <rect x="14" y="14" width="6" height="6" rx="2" />
        </>
      )}
    </svg>
  );
}
