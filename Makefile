# finanzas-app — tareas de desarrollo. Se ejecuta desde la raíz del repositorio.
#   make instalar   → crea backend/.venv con Python 3.13 e instala las herramientas
#   make lint       → ruff (estilo e imports) + mypy estricto
#   make test       → tests unitarios y de integración
#   make test-unit  → solo unitarios (rápidos, sin AWS)
#   make contratos  → eventos y API contra sus esquemas
#   make empaquetar → zip de una Lambda (etapa 2)

PYTHON  ?= python3.13
BACKEND := backend
VENV    := $(BACKEND)/.venv
# Rutas relativas a backend/ (las recetas hacen cd backend).
BIN     := .venv/bin
# Paquetes que revisa mypy. migraciones/ se añade en la etapa 1, cuando tenga código.
CODIGO  := compartido contextos tests

# pytest devuelve 5 cuando no encuentra ningún test. Mientras no haya tests, eso no es un fallo.
define pytest
	@cd $(BACKEND) && { $(BIN)/pytest $(1); rc=$$?; \
	  if [ $$rc -eq 5 ]; then echo "Aviso: no hay tests en $(1) todavía."; rc=0; fi; \
	  exit $$rc; }
endef

.DEFAULT_GOAL := ayuda
.PHONY: ayuda instalar lint test test-unit contratos empaquetar

ayuda: ## Lista las tareas disponibles
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-12s %s\n", $$1, $$2}'

$(VENV)/bin/python:
	$(PYTHON) -m venv $(VENV)

instalar: $(VENV)/bin/python ## Crea backend/.venv e instala ruff, mypy y pytest
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet --upgrade pip
	cd $(BACKEND) && $(BIN)/python -m pip install --quiet --group dev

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

empaquetar: ## Empaqueta una Lambda (se implementa en la etapa 2)
	@echo "make empaquetar se implementa en la etapa 2 (scripts/empaquetar-lambda.sh)." >&2; exit 1
