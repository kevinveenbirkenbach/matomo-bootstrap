.DEFAULT_GOAL := help

DEFAULTS := $(shell sed 's/=/?=/' scripts/make.env tests/e2e/e2e.env)
DEFAULTS += $(shell sed -n 's/^version = "\(.*\)"$$/IMAGE_VERSION?=\1/p' pyproject.toml)
$(foreach line,$(DEFAULTS),$(eval $(line)))

E2E_COMPOSE := docker compose --env-file stack/default.env -f tests/e2e/docker-compose.yml

VENV_DIR := .venv
VENV_PY := $(VENV_DIR)/bin/python

COMPOSE_STACK := docker compose -f $(COMPOSE_STACK_FILE)

.PHONY: \
	clean \
	deps-e2e \
	e2e \
	e2e-down \
	e2e-install \
	e2e-logs \
	e2e-nix \
	e2e-test \
	e2e-up \
	e2e-version \
	help \
	image-build \
	image-clean \
	image-push \
	image-run \
	image-shell \
	logs \
	playwright-deps \
	playwright-install \
	stack-bootstrap \
	stack-clean \
	stack-down \
	stack-logs \
	stack-ps \
	stack-rebootstrap \
	stack-reset \
	stack-up \
	test-integration \
	venv

clean: e2e-down
	rm -rf $(VENV_DIR)

deps-e2e: venv
	@$(VENV_PY) -m pip install --require-hashes -r requirements/runtime.txt
	@$(VENV_PY) -m pip install --no-build-isolation --no-deps -e .

e2e: e2e-up e2e-install e2e-test e2e-down

e2e-down:
	$(E2E_COMPOSE) down -v

e2e-install: playwright-install
	MATOMO_URL="$(MATOMO_URL)" \
	MATOMO_ADMIN_USER="$(MATOMO_ADMIN_USER)" \
	MATOMO_ADMIN_PASSWORD="$(MATOMO_ADMIN_PASSWORD)" \
	MATOMO_ADMIN_EMAIL="$(MATOMO_ADMIN_EMAIL)" \
	MATOMO_TOKEN_DESCRIPTION="$(MATOMO_TOKEN_DESCRIPTION)" \
	MATOMO_CONTAINER_NAME="e2e-matomo" \
	PYTHONPATH=src $(VENV_PY) -m matomo_bootstrap

e2e-logs:
	$(E2E_COMPOSE) ps
	$(E2E_COMPOSE) logs --no-color --tail=300 matomo db

e2e-nix:
	$(E2E_COMPOSE) up -d
	$(PYTHON) -m unittest discover -v -s tests/e2e -p test_nix.py
	$(E2E_COMPOSE) down -v

e2e-test: deps-e2e
	PYTHONPATH=src $(VENV_PY) -m unittest discover -s tests/e2e -v

e2e-up:
	$(E2E_COMPOSE) up -d
	@echo "Waiting for Matomo to answer (any HTTP code) on $(MATOMO_URL)/ ..."
	@for i in $$(seq 1 180); do \
		code=$$(curl -sS -o /dev/null -w "%{http_code}" --max-time 2 "$(MATOMO_URL)/" || true); \
		if [ "$$code" != "000" ]; then \
			echo "Matomo answered with HTTP $$code."; \
			exit 0; \
		fi; \
		sleep 1; \
	done; \
	echo "Matomo did not answer on $(MATOMO_URL)"; \
	$(E2E_COMPOSE) ps; \
	$(E2E_COMPOSE) logs --no-color --tail=200 matomo; \
	exit 1

e2e-version: playwright-install
	@test -n "$(MATOMO_MAJOR)" || (echo "Set MATOMO_MAJOR=6 or MATOMO_MAJOR=5."; exit 1)
	MATOMO_MAJOR="$(MATOMO_MAJOR)" \
	MATOMO_PORT="$(MATOMO_VERSION_PORT)" \
	MATOMO_ADMIN_USER="$(MATOMO_ADMIN_USER)" \
	MATOMO_ADMIN_PASSWORD="$(MATOMO_ADMIN_PASSWORD)" \
	MATOMO_ADMIN_EMAIL="$(MATOMO_ADMIN_EMAIL)" \
	PYTHONPATH=src $(VENV_PY) -m unittest discover -v -s tests/versions

help:
	@echo "Targets:"
	@echo "  venv               Create local venv in $(VENV_DIR)"
	@echo "  deps-e2e           Install package + E2E deps into venv"
	@echo "  playwright-deps    Install the system packages of Chromium"
	@echo "  playwright-install Install Chromium for Playwright (inside venv)"
	@echo "  e2e-up             Start Matomo + DB for E2E tests"
	@echo "  e2e-install        Run Matomo bootstrap (product code)"
	@echo "  e2e-test           Run E2E tests (unittest)"
	@echo "  e2e-logs           Show the state and the last logs of the E2E containers"
	@echo "  e2e-down           Stop and remove E2E containers"
	@echo "  e2e                Full cycle: up → install → test → down"
	@echo "  e2e-nix            Run the bootstrap of the flake in the nix container"
	@echo "  e2e-version        Install MATOMO_MAJOR=6 or MATOMO_MAJOR=5 fresh and run a second time"
	@echo "  logs               Show Matomo logs (E2E compose)"
	@echo "  clean              Stop E2E containers + remove venv"
	@echo "  test-integration   Run integration tests (unittest)"
	@echo ""
	@echo "Container image targets:"
	@echo "  image-build        Build matomo-bootstrap container image"
	@echo "  image-run          Run container bootstrap using $(ENV_FILE) (token-only stdout)"
	@echo "  image-shell        Start interactive shell in container"
	@echo "  image-push         Push image tags ($(IMAGE_VERSION) + latest)"
	@echo "  image-clean        Remove local image tags"
	@echo ""
	@echo "docker-compose stack targets (docker-compose.yml):"
	@echo "  stack-up           Start MariaDB + Matomo (no bootstrap)"
	@echo "  stack-bootstrap    Run one-shot bootstrap (prints token to stdout)"
	@echo "  stack-rebootstrap  Re-run bootstrap (forces a fresh one-shot run)"
	@echo "  stack-reset        Full reset: down -v → build → up → bootstrap"
	@echo "  stack-down         Stop stack"
	@echo "  stack-clean        Stop stack and REMOVE volumes (DANGER)"
	@echo "  stack-logs         Follow Matomo logs (stack)"
	@echo "  stack-ps           Show stack status"
	@echo ""
	@echo "Variables, from the environment or behind the target (make e2e-install MATOMO_URL=http://127.0.0.1:8081):"
	@echo "  ALL: PYTHON"
	@echo "  E2E: MATOMO_URL, MATOMO_ADMIN_USER, MATOMO_ADMIN_PASSWORD, MATOMO_ADMIN_EMAIL, MATOMO_TOKEN_DESCRIPTION"
	@echo "  IMG: IMAGE_NAME, IMAGE_VERSION, ENV_FILE"
	@echo "  STK: COMPOSE_STACK_FILE"

image-build:
	docker build -t $(IMAGE_NAME):$(IMAGE_VERSION) -t $(IMAGE_NAME):latest .

image-clean:
	docker rmi $(IMAGE_NAME):$(IMAGE_VERSION) $(IMAGE_NAME):latest || true

image-push:
	docker push $(IMAGE_NAME):$(IMAGE_VERSION)
	docker push $(IMAGE_NAME):latest

image-run:
	@test -f "$(ENV_FILE)" || (echo "Missing $(ENV_FILE). Create it from env.sample."; exit 1)
	docker run --rm \
	  --env-file "$(ENV_FILE)" \
	  --network host \
	  $(IMAGE_NAME):$(IMAGE_VERSION)

image-shell:
	@test -f "$(ENV_FILE)" || (echo "Missing $(ENV_FILE). Create it from env.sample."; exit 1)
	docker run --rm -it \
	  --env-file "$(ENV_FILE)" \
	  --network host \
	  --entrypoint /bin/bash \
	  $(IMAGE_NAME):$(IMAGE_VERSION)

logs:
	$(E2E_COMPOSE) logs -f matomo

playwright-deps: deps-e2e
	@$(VENV_PY) -m playwright install-deps chromium

playwright-install: deps-e2e
	@$(VENV_PY) -m playwright install chromium

stack-bootstrap:
	$(COMPOSE_STACK) run --rm bootstrap

stack-clean:
	$(COMPOSE_STACK) down -v

stack-down:
	$(COMPOSE_STACK) down

stack-logs:
	$(COMPOSE_STACK) logs -f matomo

stack-ps:
	$(COMPOSE_STACK) ps

stack-rebootstrap:
	$(COMPOSE_STACK) rm -f bootstrap || true
	$(COMPOSE_STACK) run --rm bootstrap

stack-reset:
	$(COMPOSE_STACK) down -v
	$(COMPOSE_STACK) build --no-cache bootstrap
	$(COMPOSE_STACK) up -d db matomo
	@echo "Waiting for Matomo to become reachable..."
	@sleep 10
	$(COMPOSE_STACK) run --rm bootstrap

stack-up:
	$(COMPOSE_STACK) up -d db matomo
	@echo "Matomo is starting on http://$$($(COMPOSE_STACK) port matomo 80)"

test-integration:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests/integration -v

venv:
	@scripts/venv.sh "$(VENV_DIR)" "$(PYTHON)"
	@"$(VENV_PY)" -m pip -q install --require-hashes -r requirements/build.txt >/dev/null
