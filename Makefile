KUBE_CONTEXT ?= docker-desktop
NS ?= agno-demo
KUBECTL = kubectl --context $(KUBE_CONTEXT) -n $(NS)
export KUBE_CONTEXT NS

.DEFAULT_GOAL := help
.PHONY: help preflight verify up

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

preflight: ## Refuse any cluster but docker-desktop; warn on low Docker RAM
	@scripts/preflight.sh $(KUBE_CONTEXT)

verify: preflight ## Run all M0 checks
	@scripts/verify-m0.sh all

up: preflight ## Deploy everything and wait until ready
	kubectl --context $(KUBE_CONTEXT) apply -k deploy/base
	$(KUBECTL) wait --for=condition=available deploy --all --timeout=5m
