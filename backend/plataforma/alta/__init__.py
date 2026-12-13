"""Alta de personas con un código de invitación (mantenimiento 03, ADR 0030).

Dos triggers de Cognito, uno por Lambda:
- `finanzas-pre-registro` (*Pre sign-up*): solo deja registrarse con el código de invitación,
  el mismo para todas las personas, y mientras no se llegue al tope.
- `finanzas-tras-confirmar` (*Post confirmation*): suscribe el email de la persona a sus avisos.

No es un contexto de negocio: es una pieza de la plataforma (como el cupo y el borrado), y no
lee ni escribe `finanzas-datos`.
"""
