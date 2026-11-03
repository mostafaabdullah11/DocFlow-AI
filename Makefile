
.PHONY: db-start db-stop db-up db-status db-rollback

MIGRATIONS_DIR ?= database/migrations

db-start:
	docker compose up -d db

db-stop:
	docker compose down

db-up:
	MIGRATIONS_DIR=$(MIGRATIONS_DIR) bash devops/scripts/migrate.sh up

db-status:
	MIGRATIONS_DIR=$(MIGRATIONS_DIR) bash devops/scripts/migrate.sh status

db-rollback:
	MIGRATIONS_DIR=$(MIGRATIONS_DIR) bash devops/scripts/migrate.sh rollback
