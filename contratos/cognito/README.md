# Eventos de los triggers de Cognito (mantenimiento 03, ADR 0030)

No son JSON Schema, como los de `contratos/eventos/`: el formato lo define AWS, no nosotros. Son
ejemplos con la forma real, para que los tests fallen si el handler deja de leerlos.

Ejemplos de lo que Cognito envía a las Lambdas del alta, con datos ficticios. Los tests de
`backend/tests/contratos/test_triggers_cognito.py` comprueban que los handlers los leen.

- `pre-registro.json` → `finanzas-pre-registro` (*Pre sign-up*). El código de invitación llega
  en `request.validationData.codigoInvitacion`: `validationData` solo lo ve el trigger, no se
  guarda en la cuenta. Solo se actúa con `triggerSource = PreSignUp_SignUp` (registro desde la
  web); `PreSignUp_AdminCreateUser` (invitar-persona.sh) pasa sin código.
- `tras-confirmar.json` → `finanzas-tras-confirmar` (*Post confirmation*). Solo se actúa con
  `PostConfirmation_ConfirmSignUp`; `PostConfirmation_ConfirmForgotPassword` no hace nada.

Las dos Lambdas devuelven el evento tal cual: así lo exige Cognito. Para rechazar el registro,
`finanzas-pre-registro` lanza una excepción cuyo mensaje ve la persona.
