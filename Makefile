# Route Weather Planner -- convenience wrappers around the commands in
# CLAUDE.md's "Running it" section. `make help` (or plain `make`) lists
# everything; nothing here replaces reading that section, this just saves
# retyping the docker/npm invocations.

.DEFAULT_GOAL := help
.PHONY: help up db migrate api down restart logs ps psql \
        install frontend build lint \
        test test-backend test-frontend \
        clean

help:
	@echo "Route Weather Planner -- make targets"
	@echo ""
	@echo "Backend (Docker):"
	@echo "  make up             start db, apply migrations, build+start the api"
	@echo "  make db             start postgres only"
	@echo "  make migrate        apply alembic migrations (db must be running)"
	@echo "  make api            build and start postgres + api (no migration step)"
	@echo "  make down           stop all containers"
	@echo "  make restart        down, then up"
	@echo "  make logs           tail docker compose logs"
	@echo "  make ps             show container status"
	@echo "  make psql           open a psql shell against the dev database"
	@echo ""
	@echo "Frontend (local npm, not Docker):"
	@echo "  make install        npm install in frontend/"
	@echo "  make frontend       run the dev server on :5173 (run in its own terminal)"
	@echo "  make build          production frontend build"
	@echo "  make lint           lint the frontend"
	@echo ""
	@echo "Tests:"
	@echo "  make test           run backend + frontend tests"
	@echo "  make test-backend   pytest, in docker"
	@echo "  make test-frontend  vitest"
	@echo ""
	@echo "  make clean          stop containers and DELETE the db volume (destructive)"

# Mirrors CLAUDE.md's three-step "Running it" sequence exactly.
up: db migrate api
	@echo "Backend up: http://localhost:8000/docs"
	@echo "Now run 'make frontend' in another terminal."

db:
	docker compose up -d db

migrate:
	docker compose run --rm api python -m alembic upgrade head

api:
	docker compose up -d --build

down:
	docker compose down

restart: down up

logs:
	docker compose logs -f

ps:
	docker compose ps

# Credentials match docker-compose.yml's own defaults for the dev db.
psql:
	docker compose exec db psql -U $${POSTGRES_USER:-routeweather} -d $${POSTGRES_DB:-routeweather}

install:
	cd frontend && npm install

frontend:
	cd frontend && npm run dev

build:
	cd frontend && npm run build

lint:
	cd frontend && npm run lint

test: test-backend test-frontend

# -m adds the working directory to Python's import path -- the bare
# `pytest`/`alembic` commands fail with ModuleNotFoundError: No module
# named 'app'. See CLAUDE.md's "Running it" section.
test-backend:
	docker compose run --rm api python -m pytest -v

test-frontend:
	cd frontend && npm test

clean:
	docker compose down -v
