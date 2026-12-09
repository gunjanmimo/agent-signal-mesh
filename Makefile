.PHONY: up down logs status

# Compose reads the checked-in example environment so the demo starts without setup steps.
up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f app

status:
	docker compose ps
