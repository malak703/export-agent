.PHONY: up down logs api-shell

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f api worker frontend

api-shell:
	docker compose exec api sh
