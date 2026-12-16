KUBE_CONTEXT ?= docker-desktop
NS ?= agno-demo
KUBECTL = kubectl --context $(KUBE_CONTEXT) -n $(NS)
export KUBE_CONTEXT NS

.DEFAULT_GOAL := help
.PHONY: help preflight verify up pull-models

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

preflight: ## Refuse any cluster but docker-desktop; warn on low Docker RAM
	@scripts/preflight.sh $(KUBE_CONTEXT)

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
	$(KUBECTL) wait --for=condition=complete job/ollama-pull --timeout=15m

pull-models: preflight ## Re-run the model pull after editing deploy/base/models.env
	$(KUBECTL) delete job ollama-pull --ignore-not-found
	kubectl --context $(KUBE_CONTEXT) apply -k deploy/base
	$(KUBECTL) wait --for=condition=complete job/ollama-pull --timeout=15m
