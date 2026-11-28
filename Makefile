.PHONY: dev-api dev-web migrate install test-api deploy-api deploy-web

dev-api:
	cd apps/api && uvicorn main:app --reload --port 8000

dev-web:
	cd apps/web && pnpm dev

migrate:
	cd apps/api && alembic upgrade head

install:
	pnpm install && pip install -r apps/api/requirements.txt

# needs TEST_DATABASE_URL pointing at a disposable database (it is wiped)
test-api:
	cd apps/api && python -m pytest -q

deploy-api:
	scripts/deploy-lightsail.sh api

deploy-web:
	scripts/deploy-lightsail.sh web
