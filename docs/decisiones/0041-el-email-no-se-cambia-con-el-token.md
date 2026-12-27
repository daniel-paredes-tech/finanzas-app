# 0041: El email no se puede cambiar con el token de la persona

- **Estado:** aceptada (mantenimiento 08)
- **Fecha:** 2026-12-26
- **Decidida por:** el usuario
- **Relacionada con:** ADR 0011 (autenticación) y 0030 (registro con código de invitación), al que enmienda

## Contexto
El ADR 0011 decidió que ningún cliente de Cognito pudiera escribir `email`. El código de verificación de un email nuevo va al email **nuevo**: quien tuviera un access token robado (60 minutos) podría poner el suyo, verificarlo y quedarse con la cuenta usando "he olvidado mi contraseña". La revisión de seguridad del 26/12/2026 encontró que `finanzas-web` sí podía escribirlo. El alta desde la web (ADR 0030) enviaba `email` como atributo, y para eso hace falta el permiso; ni el ADR 0030 ni ningún test lo avisaron.

## Decisión
- **Ningún cliente escribe `email`:** `write_attributes` es exactamente `["locale"]` en los dos.
- **El alta no envía atributos.** El usuario ya es el email (`username_attributes`) y Cognito lo guarda solo. Comprobado el 26/12/2026 en un pool temporal, ya borrado: el alta sin el atributo guarda el email, y con el token se puede cambiar `locale` pero no `email`.
- **Una barrera en `terraform test`** exige esa lista exacta, y un test de la web, que el alta no envíe atributos.
- **Orden de despliegue:** primero la web y después Terraform. Al revés, la web anterior no podría registrar a nadie.

## Alternativas descartadas
- **Un cliente solo para el registro, sin inicio de sesión:** también cierra el fallo, pero añade otro ID a la configuración de la web y a los dos CD. Era el plan B.
- **Aceptar el riesgo:** la CSP y `sessionStorage` dificultan robar un token, pero convertir un acceso de 60 minutos en permanente es demasiado con datos reales.

## Consecuencias
- Cambiar el email de una persona sigue siendo cosa del administrador (`admin-update-user-attributes`).
- Una pestaña con la web anterior abierta falla al registrarse hasta que se recargue.
- Volver la web a una versión anterior a este cambio rompe el registro, salvo que se devuelva antes el permiso. Entrar y usar la app no se ven afectados.
- Un token robado aún permite lo demás que describe el ADR 0011 (usar la API, activar un TOTP o borrar la cuenta).
