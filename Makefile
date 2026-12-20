# Lexstrata — points d'entrée. Toutes les commandes depuis la racine du dépôt.

PY ?= python3
VENV := .venv
BIN := $(VENV)/bin

.PHONY: help setup test check

help: ## Liste les cibles
	@grep -h -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-8s %s\n", $$1, $$2}'

setup: ## Crée .venv et installe le paquet en mode éditable (réseau requis)
	test -d $(VENV) || $(PY) -m venv $(VENV)
	$(BIN)/pip install -e ".[dev]"

test: ## Tests unitaires
	$(BIN)/python -m pytest -q

check: test ## À passer avant de proposer un commit
	git status --short

# Cibles du dépôt de travail (backlog, export public) ; ce fichier ne sort pas.
-include travail.mk
