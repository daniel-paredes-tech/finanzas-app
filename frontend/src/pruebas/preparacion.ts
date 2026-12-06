// Preparación común de los tests (Vitest + Testing Library).
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Sin los globales de Vitest, Testing Library no desmonta sola entre tests.
afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
