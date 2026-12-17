KUBE_CONTEXT ?= docker-desktop
NS ?= agno-demo
ASPIRE_UI_PORT ?= 18888
KUBECTL = kubectl --context $(KUBE_CONTEXT) -n $(NS)
export KUBE_CONTEXT NS

.DEFAULT_GOAL := help
.PHONY: help preflight verify up pull-models down nuke ports logs status image-check check

image-check: preflight ## Find out how local images reach the kind node
	@scripts/image-check.sh

check: ## Lint, type check and unit tests (no cluster needed)
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	uv run pytest -q

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

preflight: ## Refuse any cluster but docker-desktop; warn on low Docker RAM
	@scripts/preflight.sh $(KUBE_CONTEXT) $(NS)

verify: preflight ## Run all M0 checks
	@scripts/verify-m0.sh all

up: preflight ## Deploy everything and wait until ready
	@out=$$(kubectl --context $(KUBE_CONTEXT) apply -k deploy/base 2>&1); rc=$$?; echo "$$out"; \
	if [ $$rc -ne 0 ]; then \
	  echo "$$out" | grep -q 'field is immutable' && echo "Model list changed: run make pull-models"; \
	  exit 1; \
	fi
	@echo "First run downloads container images and ~1.7 GB of models. Follow with: make status / make logs C=ollama-pull"
	$(KUBECTL) wait --for=condition=available deploy --all --timeout=20m
	@scripts/wait-job.sh ollama-pull 15m

pull-models: preflight ## Re-run the model pull after editing deploy/base/models.env
	$(KUBECTL) delete job ollama-pull --ignore-not-found
	kubectl --context $(KUBE_CONTEXT) apply -k deploy/base
	@scripts/wait-job.sh ollama-pull 15m

down: preflight ## Remove workloads; keep PVCs (models and data survive)
	$(KUBECTL) delete deployments,services,jobs --all --ignore-not-found

nuke: preflight ## Delete the namespace and ALL data (asks first)
	@read -r -p "Delete namespace $(NS) and all data? [y/N] " ans; \
	if [ "$$ans" = "y" ]; then kubectl --context $(KUBE_CONTEXT) delete namespace $(NS); else echo "Aborted."; fi

ports: preflight ## Port-forward Aspire, Postgres, Ollama to localhost (Ctrl-C stops)
	@if lsof -nP -iTCP:$(ASPIRE_UI_PORT) -sTCP:LISTEN >/dev/null 2>&1; then \
	  echo "WARN: port $(ASPIRE_UI_PORT) is already in use (another Aspire?). Try: make ports ASPIRE_UI_PORT=18898"; fi
	@echo "Aspire UI   http://localhost:$(ASPIRE_UI_PORT)"
	@echo "Postgres    localhost:5432 (agno/agno, db agno)"
	@echo "Ollama      http://localhost:11434"
	@trap 'kill 0' INT TERM; \
	$(KUBECTL) port-forward svc/aspire-dashboard $(ASPIRE_UI_PORT):18888 & \
	$(KUBECTL) port-forward svc/postgres 5432:5432 & \
	$(KUBECTL) port-forward svc/ollama 11434:11434 & \
	wait

logs: preflight ## Follow logs: make logs C=<deployment-or-job>
	@test -n "$(C)" || { echo "usage: make logs C=<deployment-or-job>"; exit 1; }
	@if $(KUBECTL) get deploy/$(C) >/dev/null 2>&1; then $(KUBECTL) logs -f deploy/$(C); \
	else $(KUBECTL) logs -f job/$(C); fi

status: preflight ## Show pods, PVCs, services
	$(KUBECTL) get pods,pvc,svc
