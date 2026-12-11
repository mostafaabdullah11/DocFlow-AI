# ==========================================
# DOCFLOW AI - DEVELOPMENT MAKEFILE
# ==========================================

.DEFAULT_GOAL := help

PROJECT_NAME ?= docflow-ai
TEST_DATABASE ?= docflow_migration_test

COMPOSE = docker compose -p $(PROJECT_NAME)

.PHONY: help build up down start stop restart status \
        logs logs-backend logs-frontend logs-db \
        db-start db-stop db-up db-status db-rollback \
        db-test-up db-test-status db-test-rollback \
        db-seed demo-reset ai-test ai-gate eval-final backend-test frontend-test \
        health config

# ==========================================
# Help
# ==========================================

help:
	@echo "DocFlow AI - Available commands"
	@echo ""
	@echo "Application:"
	@echo "  make build            Build application images"
	@echo "  make up               Build and start application"
	@echo "  make down             Remove application containers"
	@echo "  make start            Start application services"
	@echo "  make stop             Stop application services"
	@echo "  make restart          Restart application services"
	@echo "  make status           Show container status"
	@echo "  make config           Validate Compose configuration"
	@echo ""
	@echo "Logging:"
	@echo "  make logs             Show all application logs"
	@echo "  make logs-backend     Show backend logs"
	@echo "  make logs-frontend    Show frontend logs"
	@echo "  make logs-db          Show PostgreSQL logs"
	@echo ""
	@echo "Database:"
	@echo "  make db-start         Start PostgreSQL"
	@echo "  make db-stop          Stop PostgreSQL"
	@echo "  make db-up            Apply database migrations"
	@echo "  make db-status        Show migration status"
	@echo "  make db-test-up       Migrate disposable test database"
	@echo "  make db-test-status   Show test migration status"
	@echo "  make db-test-rollback Roll back one test migration"
	@echo "  make db-seed          Seed disposable test database"
	@echo "  make demo-reset       Drop, migrate and load the demo (DEMO_DATABASE_URL=..._demo)"
	@echo ""
	@echo "Testing:"
	@echo "  make ai-test          Run isolated AI tests"
	@echo "  make ai-gate          D0 regression gate (header 100%, row F1 >= 94.4%)"
	@echo "  make eval-final       Rebuild datasets/models and run the final AI evaluation"
	@echo "  make backend-test     Run backend tests"
	@echo "  make frontend-test    Run frontend tests"
	@echo "  make health           Check backend readiness"

# ==========================================
# Application lifecycle
# ==========================================

build:
	$(COMPOSE) build backend frontend

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

start:
	$(COMPOSE) up -d

stop:
	$(COMPOSE) stop

restart:
	$(COMPOSE) restart

status:
	$(COMPOSE) ps -a

config:
	$(COMPOSE) config --quiet

# ==========================================
# Application logging
# ==========================================

logs:
	$(COMPOSE) logs --tail=100

logs-backend:
	$(COMPOSE) logs --tail=100 backend

logs-frontend:
	$(COMPOSE) logs --tail=100 frontend

logs-db:
	$(COMPOSE) logs --tail=100 db

# ==========================================
# Database lifecycle
# ==========================================

db-start:
	$(COMPOSE) up -d db

db-stop:
	$(COMPOSE) stop db

db-up:
	bash devops/scripts/migrate.sh up "$(PROJECT_NAME)"

db-status:
	bash devops/scripts/migrate.sh status "$(PROJECT_NAME)"

db-rollback:
	@echo "Rollback of the application database is prohibited."
	@echo "Use db-test-rollback with a disposable test database."
	@exit 1

# ==========================================
# Disposable database migrations
# ==========================================

db-test-up:
	bash devops/scripts/migrate.sh up "$(PROJECT_NAME)" "$(TEST_DATABASE)"

db-test-status:
	bash devops/scripts/migrate.sh status "$(PROJECT_NAME)" "$(TEST_DATABASE)"

db-test-rollback:
	bash devops/scripts/migrate.sh rollback "$(PROJECT_NAME)" "$(TEST_DATABASE)" --allow-rollback

# ==========================================
# Database seed data
# ==========================================

db-seed:
	$(COMPOSE) exec -T db sh -ec '\
		case "$$1" in *_test) ;; *) exit 1 ;; esac; \
		test "$$1" != "$$POSTGRES_DB"; \
		psql -v ON_ERROR_STOP=1 -U "$$POSTGRES_USER" -d "$$1"' \
		sh "$(TEST_DATABASE)" < database/seeds/scenarios.sql

# Synthetic demo: drop, migrate (dbmate), load and verify in < 2 minutes.
# DEMO_DATABASE_URL must name a database ending in _demo or _test.
demo-reset:
	$(PYTHON) database/scripts/demo_reset.py --url "$(DEMO_DATABASE_URL)"

# ==========================================
# Automated tests
# ==========================================

ai-test:
	$(COMPOSE) --profile testing run --rm --build ai-tests

# M2 (AI): offline, deterministic. PYTHON can point at a virtualenv interpreter.
PYTHON ?= python

ai-gate:
	$(PYTHON) ai-eval/d0_gate.py

eval-final:
	$(PYTHON) ai-eval/build_datasets.py --check
	$(PYTHON) ai-eval/build_intel_datasets.py
	$(PYTHON) ai-eval/train_ranker.py
	$(PYTHON) ai-eval/train_intelligence.py
	$(PYTHON) ai-eval/evaluate_final.py

backend-test:
	$(COMPOSE) exec -T \
		-e APP_ENV=testing \
		-e AUTH_STORAGE=memory \
		-e DATABASE_URL= \
		-e DOCFLOW_TEST_DATABASE_URL= \
		-e DOCFLOW_ENABLE_LLM=0 \
		backend python -m pytest -q

frontend-test:
	docker build --target builder \
		-f frontend/Dockerfile \
		-t docflow-frontend:test .
	docker run --rm --network none \
		docflow-frontend:test npx --no-install vitest run

# ==========================================
# Application readiness
# ==========================================

health:
	$(COMPOSE) exec -T backend \
		curl --fail --silent --show-error \
		http://127.0.0.1:8000/ready