# finanzas-app — tareas de desarrollo. Se ejecuta desde la raíz del repositorio.
#   make instalar   → crea backend/.venv con Python 3.13 e instala las herramientas
#                     desde backend/pylock.toml (versiones y hashes bloqueados)
#   make bloquear   → regenera backend/pylock.toml tras cambiar el grupo dev de pyproject
#   make lint       → ruff (estilo e imports) + mypy estricto
#   make test       → tests unitarios y de integración
#   make test-unit  → solo unitarios (rápidos, sin AWS)
#   make contratos  → eventos y API contra sus esquemas
#   make empaquetar → dist/<contexto>.zip para Lambda (CONTEXTO=transacciones por defecto)

PYTHON  ?= python3.13
BACKEND := backend
VENV    := $(BACKEND)/.venv
# Rutas relativas a backend/ (las recetas hacen cd backend).
BIN     := .venv/bin
# pip fijado (con su hash, en backend/requirements-pip.txt): `pip lock` y la instalación desde
# pylock.toml (PEP 751) aún son experimentales en pip, así que no queremos que una versión
# nueva cambie su comportamiento sin avisar.
# Paquetes que revisa mypy.
CODIGO  := compartido contextos migraciones tests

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
.PHONY: ayuda instalar bloquear lint test test-unit contratos empaquetar

ayuda: ## Lista las tareas disponibles
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-12s %s\n", $$1, $$2}'

$(VENV)/bin/python:
	$(PYTHON) -m venv $(VENV)

# pip comprueba el hash de cada paquete de pylock.toml y se niega a instalar uno alterado.
# El bloqueo vale para macOS arm64 y Python 3.13 (el equipo de desarrollo): las Lambdas no
# lo usan, porque sus dependencias llegan en el runtime y en la capa de Powertools (ADR 0010).
instalar: $(VENV)/bin/python ## Crea backend/.venv e instala las herramientas desde pylock.toml
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet --require-hashes -r requirements-pip.txt
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet -r pylock.toml

bloquear: $(VENV)/bin/python ## Regenera pylock.toml desde el grupo dev de pyproject.toml
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet --require-hashes -r requirements-pip.txt
	cd $(BACKEND) && $(BIN)/python -m pip lock --quiet --group dev -o pylock.toml

lint: ## ruff check + ruff format --check + mypy --strict
	cd $(BACKEND) && $(BIN)/ruff check .
	cd $(BACKEND) && $(BIN)/ruff format --check .
	cd $(BACKEND) && $(BIN)/mypy $(CODIGO)

test: ## Tests unitarios y de integración
	$(call pytest,tests/unit tests/integracion)

test-unit: ## Solo tests unitarios
	$(call pytest,tests/unit)

contratos: ## Tests de contrato (eventos y API contra sus esquemas)
	$(call pytest,tests/contratos)

# Contexto que se empaqueta (nombre del paquete Python, con guion bajo).
CONTEXTO ?= transacciones

empaquetar: ## Zip reproducible de un contexto en dist/ (CONTEXTO=transacciones)
	scripts/empaquetar-lambda.sh $(CONTEXTO)
