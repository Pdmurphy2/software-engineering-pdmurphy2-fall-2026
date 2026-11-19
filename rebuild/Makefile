# Treat as commands
.PHONY: up down frontend test

# Build and start backend
up:
	docker compose up --build

# Stop docker container
down:
	docker compose down --remove-orphans

# Start frontend development server
frontend:
	cd frontend && npx vite

# Check backend behavior, including isolated PostgreSQL schemas, in a temporary API container
test:
	docker compose run --rm --build -e TEST_DATABASE_URL=postgresql://routeweather:routeweather@db:5432/routeweather api python -m unittest discover -s backend/tests -v
