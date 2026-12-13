"""Reconciliación de informes con transacciones (mantenimiento 02, ADR 0017, "Reconciliación").

Informes es un modelo de lectura que se mantiene con eventos. Si se pierde un evento (la cola
`finanzas-publicador-fallidos` solo guarda metadatos, ADR 0015), informes se queda desfasado:
- un alta o una edición perdida: la arregla ya la migración 0002, que reescribe cada copia
  desde su `TX#` (escrituras condicionales por `versionTx`);
- un **borrado**, un **cambio de fecha** o una **etiqueta quitada** perdidos: la 0002 no los
  ve, porque solo recorre lo que existe. Eso es lo que añade esta herramienta.

Se ejecuta con `scripts/reconciliar-informes.sh`: simula por defecto y solo escribe con
`--aplicar`. No es una migración numerada porque no se aplica una vez: se vuelve a ejecutar
cada vez que haga falta (p. ej. cuando la cola de fallidos del publicador reciba un mensaje).

Como la 0002, es una excepción aceptada a "solo el dueño escribe" (ADR 0006): escribe ítems de
informes con el código de informes y solo lee `TX#`.
"""
