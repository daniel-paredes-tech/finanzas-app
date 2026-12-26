# finanzas-app — tareas de desarrollo. Se ejecuta desde la raíz del repositorio.
#   make instalar   → crea backend/.venv con Python 3.13 e instala las herramientas
#                     desde backend/pylock.toml (versiones y hashes bloqueados)
#   make bloquear   → regenera backend/pylock.toml tras cambiar el grupo dev de pyproject
#   make lint       → ruff (estilo e imports) + mypy estricto (lint-backend | lint-frontend)
#   make test       → tests unitarios y de integración (test-backend | test-frontend)
#   make test-unit  → solo unitarios (rápidos, sin AWS)
#   make contratos  → eventos y API contra sus esquemas
#   make empaquetar → dist/<contexto>.zip para Lambda (CONTEXTO=transacciones por defecto)
#   make frontend-dev → la web en http://localhost:5173 contra la API de AWS
# lint y test incluyen el frontend (ESLint, tsc y Vitest); instalar, su npm ci.

PYTHON  ?= python3.13
BACKEND := backend
FRONTEND := frontend
VENV    := $(BACKEND)/.venv
# Rutas relativas a backend/ (las recetas hacen cd backend).
BIN     := .venv/bin
# pip fijado (con su hash, en backend/requirements-pip.txt): `pip lock` y la instalación desde
# pylock.toml (PEP 751) aún son experimentales en pip, así que no queremos que una versión
# nueva cambie su comportamiento sin avisar.
# Paquetes que revisa mypy.
CODIGO  := compartido contextos migraciones plataforma tests

# Carpetas de tests que todavía pueden estar vacías. pytest devuelve 5 cuando no encuentra
# ningún test: en estas carpetas eso es solo un aviso. Cuando una carpeta reciba su primer
# test, se quita de aquí, y desde entonces quedarse sin tests en ella es un fallo.
# Vacía desde la etapa 2: todas las carpetas tienen tests.
PERMITIR_SIN_TESTS ?=

# Ejecuta pytest carpeta a carpeta para aplicar PERMITIR_SIN_TESTS a cada una por separado.
# Sigue con las demás aunque una falle, y termina con error si alguna ha fallado.
define pytest
	@cd $(BACKEND) && fallo=0; for carpeta in $(1); do \
	  $(BIN)/pytest $$carpeta; rc=$$?; \
	  if [ $$rc -eq 5 ]; then \
	    case " $(PERMITIR_SIN_TESTS) " in \
	      *" $$carpeta "*) echo "Aviso: no hay tests en $$carpeta todavía (PERMITIR_SIN_TESTS)."; rc=0 ;; \
	      *) echo "Error: $$carpeta no tiene tests y ya no está en PERMITIR_SIN_TESTS." >&2 ;; \
	    esac; \
	  fi; \
	  [ $$rc -eq 0 ] || fallo=1; \
	done; exit $$fallo
endef

.DEFAULT_GOAL := ayuda
.PHONY: ayuda instalar instalar-backend instalar-frontend bloquear lint lint-backend lint-frontend test test-backend test-frontend test-unit contratos empaquetar frontend-dev terraform

ayuda: ## Lista las tareas disponibles
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-14s %s\n", $$1, $$2}'

$(VENV)/bin/python:
	$(PYTHON) -m venv $(VENV)

# pip comprueba el hash de cada paquete del bloqueo y se niega a instalar uno alterado.
# pylock.toml vale para macOS arm64 y Python 3.13 (el equipo de desarrollo); el CI, en Linux,
# usa pylock.linux.toml (BLOQUEO=pylock.linux.toml, ADR 0032), que genera el workflow
# bloqueo-linux.yml. Las Lambdas no usan ninguno: sus dependencias llegan en el runtime y en la
# capa de Powertools (ADR 0010).
BLOQUEO ?= pylock.toml

instalar: instalar-backend instalar-frontend ## Instala el backend y el frontend

instalar-backend: $(VENV)/bin/python ## Crea backend/.venv e instala las herramientas desde $(BLOQUEO)
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet --require-hashes -r requirements-pip.txt
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet -r $(BLOQUEO)

# npm ci instala exactamente package-lock.json (con sus hashes) y nunca lo cambia.
# .npmrc: sin scripts de instalación (ignore-scripts), por la cadena de suministro.
instalar-frontend: ## npm ci del frontend
	cd $(FRONTEND) && npm ci --no-fund

bloquear: $(VENV)/bin/python ## Regenera $(BLOQUEO) desde el grupo dev de pyproject.toml
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet --require-hashes -r requirements-pip.txt
	cd $(BACKEND) && $(BIN)/python -m pip lock --quiet --group dev -o $(BLOQUEO)

# lint y test se dividen en backend y frontend para que el hook del implementador (ADR 0031)
# compruebe solo la parte que ha cambiado, y el CI pueda lanzarlas en trabajos separados.
lint: lint-backend lint-frontend ## ruff + mypy --strict (backend) y ESLint + tsc (frontend)

lint-backend: ## ruff + mypy --strict
	cd $(BACKEND) && $(BIN)/ruff check .
	cd $(BACKEND) && $(BIN)/ruff format --check .
	cd $(BACKEND) && $(BIN)/mypy $(CODIGO)

lint-frontend: ## ESLint + tsc
	cd $(FRONTEND) && npm run --silent lint

test: test-backend test-frontend ## Tests unitarios y de integración (backend) y Vitest (frontend)

test-backend: ## Tests unitarios y de integración del backend
	$(call pytest,tests/arquitectura tests/unit tests/integracion)

test-frontend: ## Vitest
	cd $(FRONTEND) && npm test --silent

test-unit: ## Solo tests unitarios
	$(call pytest,tests/arquitectura tests/unit)

contratos: ## Tests de contrato (eventos y API contra sus esquemas)
	$(call pytest,tests/contratos)

# Contexto que se empaqueta (nombre del paquete Python, con guion bajo).
CONTEXTO ?= transacciones

# Carpeta de datos propia: la normal está conectada al estado remoto y pediría credenciales.
terraform: export TF_DATA_DIR = $(CURDIR)/infra/terraform/.terraform/pruebas
terraform: ## Formato, validación y barreras de infra/terraform (proveedor simulado, sin credenciales)
	terraform -chdir=infra/terraform fmt -check -recursive
	terraform -chdir=infra/terraform init -backend=false -input=false >/dev/null
	terraform -chdir=infra/terraform validate
	terraform -chdir=infra/terraform test

empaquetar: ## Zip reproducible de un contexto en dist/ (CONTEXTO=transacciones; plataforma = publicador)
	scripts/empaquetar-lambda.sh $(CONTEXTO)

# La configuración sale de AWS en cada arranque (scripts/config-frontend.sh, ADR 0013).
frontend-dev: ## La web en http://localhost:5173 contra la API de AWS (con la sesión de la CLI)
	eval "$$(scripts/config-frontend.sh)" && cd $(FRONTEND) && npm run dev
