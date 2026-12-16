// Preparación común de los tests (Vitest + Testing Library).
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom no implementa <dialog> (showModal y close). Un sustituto, solo si faltan, para los tests:
// en el navegador se usan los nativos. Imita lo que los tests pueden comprobar de verdad:
//  - showModal abre (`open`), lanza InvalidStateError si ya estaba abierto y lleva el foco al
//    elemento con `autofocus`, o al primero enfocable, o al propio diálogo;
//  - close es un no-op si está cerrado; si no, cierra, guarda `returnValue`, lanza `close` y
//    devuelve el foco a quien lo tenía al abrir.
// NO vuelve inerte el fondo (ni la barra de detrás): eso solo se comprueba en el navegador.
if (typeof HTMLDialogElement.prototype.showModal !== "function") {
  const anteriores = new WeakMap<HTMLDialogElement, Element | null>();
  const ENFOCABLE = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';

  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    if (this.open) throw new DOMException("El diálogo ya está abierto.", "InvalidStateError");
    anteriores.set(this, document.activeElement);
    this.open = true;
    const destino =
      this.querySelector<HTMLElement>("[autofocus]") ?? this.querySelector<HTMLElement>(ENFOCABLE) ?? this;
    if (destino === this && !this.hasAttribute("tabindex")) this.tabIndex = -1;
    destino.focus();
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement, valor?: string) {
    if (!this.open) return;
    if (valor !== undefined) this.returnValue = valor;
    this.open = false;
    const antes = anteriores.get(this);
    anteriores.delete(this);
    if (antes instanceof HTMLElement && antes.isConnected) antes.focus();
    this.dispatchEvent(new Event("close"));
  };
}

// Sin los globales de Vitest, Testing Library no desmonta sola entre tests.
afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
