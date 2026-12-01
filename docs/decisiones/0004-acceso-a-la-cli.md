# 0004 — Acceso a la AWS CLI

- **Estado:** aceptada
- **Fecha:** 2026-12-01

## Contexto
Toda la infraestructura se crea con la AWS CLI desde el portátil del desarrollador, y Claude Code también la usa en modo lectura. Las credenciales de esa CLI pueden hacer casi cualquier cosa en la cuenta (el usuario tiene `AdministratorAccess`), así que su robo sería grave. La cuenta está en el **plan gratuito**, que no admite AWS Organizations.

## Decisión
- Usuario IAM `finanzas-admin` con acceso a consola y **MFA**. La cuenta root tiene MFA, no tiene claves de acceso y no se usa.
- La CLI se autentica con **`aws login --profile finanzas`**: se inicia sesión en la consola (con MFA) desde el navegador y la CLI recibe **credenciales temporales** que caducan y se renuevan. No hay claves de acceso permanentes en disco.
- El perfil se llama `finanzas` (el **proyecto**, no la identidad), así que cambiar de usuario o pasar a un rol no obliga a tocar el hook ni los scripts. El hook guardián exige `--profile finanzas` en cada comando `aws`.
- Política en línea `finanzas-denegar-pago` con `Deny` explícito a `organizations:*`, `controltower:*` y `sso:*`, como defensa en profundidad además del hook.

## Alternativas descartadas
- **Claves de acceso (`aws configure`)**: credenciales de larga duración en `~/.aws/credentials`. Si se filtran (un backup, un repositorio o un log), valen hasta que alguien las revoque. Sin MFA en la CLI salvo que se añada `sts get-session-token` a mano.
- **IAM Identity Center (`aws configure sso`)**: la opción recomendada en empresas, pero en modo organización requiere AWS Organizations, que saca la cuenta del plan gratuito.
- **Usar root**: prohibido. Ninguna política IAM puede limitarlo.

## Consecuencias
- **Excepción a "nada se crea desde la consola web"** (CLAUDE.md, sección 4): la MFA de root, el acceso de IAM a la facturación y el usuario `finanzas-admin` (con su MFA y sus políticas) se crearon en la consola, como root. Es el arranque de la cuenta: aún no existía ninguna identidad con la que usar la CLI, y crear claves para root está prohibido. Queda documentado en `docs/comandos/etapa-0.sh`, con el equivalente por CLI para replicarlo.
- Al cerrar la etapa 0 se borró un usuario IAM `Admin` anterior al proyecto (con `AdministratorAccess` y una clave de acceso activa sin usar desde el 3 de octubre de 2026): `finanzas-admin` es la única identidad humana.
- Hay que repetir `aws login --profile finanzas` cuando caduca la sesión (los comandos fallan con un error de credenciales caducadas).
- Requiere AWS CLI 2.32 o posterior (se usa la 2.42).
- La política `AdministratorAccess` del usuario humano no cumple el mínimo privilegio a propósito: el mínimo privilegio se aplica a los roles de las Lambdas, que son el código que se ejecuta solo.
- En la etapa 10, Terraform usa el mismo perfil (`provider "aws" { profile = "finanzas" }`).
