KUBE_CONTEXT ?= docker-desktop
NS ?= agno-demo
ASPIRE_UI_PORT ?= 18888
APP_PORT ?= 7777
PG_PORT ?= 5432
# Not OLLAMA_PORT: only the port of make ports, not the one of Ollama on this machine.
OLLAMA_LOCAL_PORT ?= 11434
APP_IMAGE ?= localhost:5001/agno-demo-app:dev
KUBECTL = kubectl --context $(KUBE_CONTEXT) -n $(NS)
export KUBE_CONTEXT NS

.DEFAULT_GOAL := help
.PHONY: help demo demo-down preflight verify up pull-models down nuke ports logs status image-check check app image smoke profile evaluate feedback review auth-on auth-off evals feedback-mode model-server test-fast test-branch docs docs-dev docs-check docs-videos video-takes videos videos-check videos-test

image-check: preflight ## Find out how local images reach the kind node
	@scripts/image-check.sh

check: ## Lint, type check and unit tests (no cluster needed)
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	uv run pytest -q

test-fast: ## Fast tests of the code, the site and the whole app, with a fake model (needs Postgres in the cluster)
	@scripts/test-fast.sh

test-branch: ## Two live evaluations of the app in this folder, on qwen3:1.7b, with a new database (limit 15 min)
	@scripts/verify-chain.sh local

docs: ## Build the learning site into site/dist
	@scripts/site-lock.sh sh -c 'cd site && { test -d node_modules || npm ci; } && npm run build' 3>&2

docs-dev: ## Serve the learning site locally (Ctrl-C stops)
	@cd site && { test -d node_modules || npm ci; } && npm run dev

docs-videos: ## Copy the built lesson videos into the site
	@scripts/site-videos.sh

docs-check: ## Check the site: types, tests, samples, capability map, pages, videos, links
	@scripts/site-lock.sh scripts/check-docs.sh all map_complete pages_strict 3>&2

# Stops unless L names a folder under videos/ that has a script.
video_lesson = { printf "%s" "$(L)" | grep -Eqx "[a-z0-9]+" && test -f "videos/$(L)/script.md"; } || { echo "usage: make $@ L=<lesson>  (a folder under videos/ with a script.md)"; exit 1; }

video-takes: ## Record the screen takes of one lesson (needs the cluster): make video-takes L=m1
	@$(video_lesson)
	@scripts/video-takes.sh "$(L)"

videos: ## Build one lesson video from its script and its takes: make videos L=m1
	@$(video_lesson)
	@node videos/scripts/build.ts "$(L)"

videos-check: ## Measure one rendered video: make videos-check L=m1
	@$(video_lesson)
	@node videos/scripts/check.ts "$(L)"

videos-test: ## Unit tests and type check of the video scripts
	@test -d site/node_modules || (cd site && npm ci)
	@node --test "videos/scripts/*.test.ts"
	@site/node_modules/.bin/tsc -p videos/scripts

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

preflight: ## Refuse any cluster but docker-desktop; warn on low Docker RAM
	@scripts/preflight.sh $(KUBE_CONTEXT) $(NS)

verify: ## All M0-M8 checks in the cluster on qwen3:1.7b, with three shared live evaluations (15 to 20 min)
	@scripts/verify-all.sh

image: preflight ## Build the app image and push it to the local registry
	@scripts/registry.sh
	docker build -t $(APP_IMAGE) .
	docker push -q $(APP_IMAGE)

app: image ## Build, push, and restart the app on the new image
	@if $(KUBECTL) get deploy/app >/dev/null 2>&1; then \
	  $(KUBECTL) rollout restart deploy/app && $(KUBECTL) rollout status deploy/app --timeout=3m; \
	else echo "deploy/app not found: run make up"; fi

smoke: preflight ## One real Market Analyst run through the cluster
	@scripts/verify-m1.sh smoke

profile: preflight ## Company Profile for one ticker: make profile T=NVDA
	@test -n "$(T)" || { echo "usage: make profile T=<ticker>"; exit 1; }
	@$(KUBECTL) port-forward svc/app 27777:7777 >/dev/null 2>&1 & pf=$$!; \
	trap 'kill $$pf 2>/dev/null' EXIT; \
	for _ in $$(seq 1 30); do curl -s -o /dev/null localhost:27777/health && break; sleep 0.5; done; \
	scripts/app-curl.sh -sS -m 180 "localhost:27777/profile/$(T)" | python3 -m json.tool

evaluate: preflight ## Evaluate one company with the workflow (2-8 min): make evaluate T=NVDA
	@test -n "$(T)" || { echo "usage: make evaluate T=<ticker>"; exit 1; }
	@scripts/evaluate.sh "$(T)"

review: preflight ## Approve or reject an evaluation: make review R=<run_id> D=approve|reject
	@test -n "$(R)" -a -n "$(D)" || { echo "usage: make review R=<run_id> D=approve|reject"; exit 1; }
	@$(KUBECTL) port-forward svc/app 27777:7777 >/dev/null 2>&1 & pf=$$!; \
	trap 'kill $$pf 2>/dev/null' EXIT; \
	for _ in $$(seq 1 30); do curl -s -o /dev/null localhost:27777/health && break; sleep 0.5; done; \
	scripts/app-curl.sh -sS -m 60 -X POST "localhost:27777/review/$(R)" --data-urlencode "decision=$(D)"; echo

evals: preflight ## Run the M7 evals in the app pod and print the report (~12 min; make app first after code changes)
	@$(KUBECTL) exec deploy/app -- python -m agno_demo.evals

feedback-mode: preflight ## How feedback reaches the Analysts: make feedback-mode M=digest|learning (restarts the app)
	@case "$(M)" in digest|learning) ;; *) echo "usage: make feedback-mode M=digest|learning"; exit 1 ;; esac
	$(KUBECTL) patch configmap app-config --type merge -p '{"data":{"FEEDBACK_MODE":"$(M)"}}'
	$(KUBECTL) rollout restart deploy/app && $(KUBECTL) rollout status deploy/app --timeout=3m
	@echo "FEEDBACK_MODE=$(M). make up resets it to deploy/base/app.yaml (digest)."

feedback: preflight ## Open the feedback form for one run: make feedback R=<run_id> (Ctrl-C stops)
	@test -n "$(R)" || { echo "usage: make feedback R=<run_id>  (run_id from make evaluate)"; exit 1; }
	@echo "Feedback form  http://localhost:$(APP_PORT)/feedback/$(R)"
	@$(KUBECTL) port-forward svc/app $(APP_PORT):7777

model-server: preflight ## Where the models run: make model-server M=cluster|host (host: your own Ollama; saved)
	@scripts/model-server.sh set "$(M)"

# The choice (cluster or host) comes from scripts/model-server.sh show: the variable
# MODEL_SERVER first, then the file deploy/.model-server, then cluster.
.PHONY: check-choice
check-choice: # refuses a wrong choice before a target does any work
	@scripts/model-server.sh show >/dev/null

# The script calls make itself. Without export, it would not see the ports.
demo: export APP_PORT := $(APP_PORT)
demo: export ASPIRE_UI_PORT := $(ASPIRE_UI_PORT)
demo: export PG_PORT := $(PG_PORT)
demo: export OLLAMA_LOCAL_PORT := $(OLLAMA_LOCAL_PORT)
demo: ## Start the whole demo: Docker Desktop, make up, make ports, the pages (Ctrl-C closes the ports)
	@scripts/demo.sh

demo-down: preflight ## Stop the pods of the demo; models and data survive (make demo starts them again)
	$(KUBECTL) scale deploy --all --replicas=0

up: check-choice image ## Build the app image, deploy everything, wait until ready
	@server=$$(scripts/model-server.sh show) || exit 1; \
	dir=deploy/base; if [ "$$server" = host ]; then dir=deploy/host; fi; \
	out=$$(kubectl --context $(KUBE_CONTEXT) apply -k $$dir 2>&1); rc=$$?; echo "$$out"; \
	if [ $$rc -ne 0 ]; then \
	  echo "$$out" | grep -q 'field is immutable' && echo "The pull job or its model list changed: run make pull-models, then make up"; \
	  exit 1; \
	fi; \
	if [ "$$server" = host ]; then \
	  $(KUBECTL) delete deploy/ollama svc/ollama job/ollama-pull --ignore-not-found || exit 1; \
	fi
	@# Same image tag on every push: restart so the pod runs the image just built.
	$(KUBECTL) rollout restart deploy/app
	@if [ "$$(scripts/model-server.sh show)" = host ]; then \
	  echo "First run downloads container images. Follow with: make status. The models run in Ollama on this machine"; \
	else echo "First run downloads container images and ~1.9 GB of models. Follow with: make status / make logs C=ollama-pull"; fi
	$(KUBECTL) wait --for=condition=available deploy --all --timeout=20m
	@if [ "$$(scripts/model-server.sh show)" = cluster ]; then scripts/wait-job.sh ollama-pull 15m; fi
	@# "available" is already true for the old pod; wait until the new one serves.
	$(KUBECTL) rollout status deploy/app --timeout=5m

auth-on: preflight ## Turn on OS_SECURITY_KEY (lesson, ADR 0007): scripts send it; browser forms get 401
	@$(KUBECTL) create secret generic os-security \
	  --from-literal=OS_SECURITY_KEY="$$(openssl rand -hex 24)" --dry-run=client -o yaml | $(KUBECTL) apply -f - >/dev/null
	@$(KUBECTL) rollout restart deploy/app && $(KUBECTL) rollout status deploy/app --timeout=3m
	@echo "Auth on. Read the key: kubectl --context docker-desktop -n agno-demo get secret os-security -o jsonpath='{.data.OS_SECURITY_KEY}' | base64 --decode"

auth-off: preflight ## Turn OS_SECURITY_KEY off again (the default)
	@$(KUBECTL) delete secret os-security --ignore-not-found
	@$(KUBECTL) rollout restart deploy/app && $(KUBECTL) rollout status deploy/app --timeout=3m

pull-models: preflight check-choice ## Re-run the model pull after editing deploy/base/models.env
	@server=$$(scripts/model-server.sh show) || exit 1; \
	if [ "$$server" = host ]; then scripts/model-server.sh pull; exit; fi; \
	set -ex; \
	$(KUBECTL) delete job ollama-pull --ignore-not-found; \
	kubectl --context $(KUBE_CONTEXT) apply -k deploy/base; \
	scripts/wait-job.sh ollama-pull 15m

down: preflight ## Remove workloads; keep PVCs (models and data survive)
	$(KUBECTL) delete deployments,services,jobs --all --ignore-not-found

nuke: preflight ## Delete the namespace and ALL data (asks first)
	@read -r -p "Delete namespace $(NS) and all data? [y/N] " ans; \
	if [ "$$ans" = "y" ]; then kubectl --context $(KUBE_CONTEXT) delete namespace $(NS); else echo "Aborted."; fi

ports: preflight check-choice ## Port-forward the app, Aspire, Postgres, Ollama to localhost (Ctrl-C stops)
	@if lsof -nP -iTCP:$(APP_PORT) -sTCP:LISTEN >/dev/null 2>&1; then \
	  echo "WARN: port $(APP_PORT) is already in use. Try: make ports APP_PORT=7778"; fi
	@if lsof -nP -iTCP:$(ASPIRE_UI_PORT) -sTCP:LISTEN >/dev/null 2>&1; then \
	  echo "WARN: port $(ASPIRE_UI_PORT) is already in use (another Aspire?). Try: make ports ASPIRE_UI_PORT=18898"; fi
	@if lsof -nP -iTCP:$(PG_PORT) -sTCP:LISTEN >/dev/null 2>&1; then \
	  echo "WARN: port $(PG_PORT) is already in use (another Postgres?). Try: make ports PG_PORT=5433"; fi
	@if [ "$$(scripts/model-server.sh show)" = cluster ] && lsof -nP -iTCP:$(OLLAMA_LOCAL_PORT) -sTCP:LISTEN >/dev/null 2>&1; then \
	  echo "WARN: port $(OLLAMA_LOCAL_PORT) is already in use (your own Ollama?). Try: make ports OLLAMA_LOCAL_PORT=11435"; fi
	@echo "App         http://localhost:$(APP_PORT)  (connect os.agno.com to it)"
	@echo "Aspire UI   http://localhost:$(ASPIRE_UI_PORT)"
	@echo "Postgres    localhost:$(PG_PORT) (agno/agno, db agno)"
	@server=$$(scripts/model-server.sh show) || exit 1; \
	if [ "$$server" = host ]; then echo "Ollama      http://localhost:11434 (on this machine)"; \
	else echo "Ollama      http://localhost:$(OLLAMA_LOCAL_PORT)"; fi; \
	trap 'kill 0' INT TERM; \
	$(KUBECTL) port-forward svc/app $(APP_PORT):7777 & \
	$(KUBECTL) port-forward svc/aspire-dashboard $(ASPIRE_UI_PORT):18888 & \
	$(KUBECTL) port-forward svc/postgres $(PG_PORT):5432 & \
	if [ "$$server" = cluster ]; then $(KUBECTL) port-forward svc/ollama $(OLLAMA_LOCAL_PORT):11434; fi & \
	wait

logs: preflight ## Follow logs: make logs C=<deployment-or-job>
	@test -n "$(C)" || { echo "usage: make logs C=<deployment-or-job>"; exit 1; }
	@if $(KUBECTL) get deploy/$(C) >/dev/null 2>&1; then $(KUBECTL) logs -f deploy/$(C); \
	else pod=$$($(KUBECTL) get pods -l job-name=$(C) --sort-by=.metadata.creationTimestamp -o name | tail -1); \
	$(KUBECTL) logs -f $${pod:-job/$(C)}; fi

status: preflight ## Show pods, PVCs, services
	$(KUBECTL) get pods,pvc,svc
