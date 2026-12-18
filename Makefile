up:
	docker compose up --build
migrate:
	docker compose exec backend alembic upgrade head
test:
	docker compose exec backend python -m pytest tests
	cd frontend && npm test && npm run typecheck && npm run lint
