// Preparación común de los tests (Vitest + Testing Library).
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom no implementa <dialog> (showModal y close). Un sustituto mínimo, solo si faltan, para
// los tests: en el navegador se usan los nativos (foco, Esc, fondo inerte...).
if (typeof HTMLDialogElement.prototype.showModal !== "function") {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement, valor?: string) {
    if (valor !== undefined) this.returnValue = valor;
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
}

// Sin los globales de Vitest, Testing Library no desmonta sola entre tests.
afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
