# Targets named in docs/PLAN.md. A target whose owner has not built it yet says so.
.PHONY: setup fixtures test api-mock up down logs backup migrate worker seed bench demo

setup:            ## local dev deps
	cd api && pip install -e ".[dev]"

fixtures:         ## regenerate contracts/fixtures from api/app/schemas.py
	cd api && PYTHONPATH=. python scripts/make_fixtures.py

test:             ## all python tests (api, sim, bench)
	cd api && python -m pytest -q

api-mock:         ## API serving fixtures, for web development (WS5)
	cd api && AEGIS_MOCK=1 uvicorn app.main:app --reload --port 8000

migrate:          ## apply database migrations (DATABASE_URL)
	cd api && alembic upgrade head

worker:           ## run the job worker locally
	cd api && python -m app.worker

up:               ## whole stack on the server
	docker compose up -d --build

down:
	docker compose down

logs:             ## follow logs of the running stack
	docker compose logs -f --tail=100

backup:           ## pg_dump now, as root like the nightly cron (docs/DEPLOY.md step 9)
	sudo AEGIS_BACKUP_REMOTE="$(AEGIS_BACKUP_REMOTE)" deploy/backup.sh

seed:             ## synthetic data, seed 42 (WS4)
	@test -f sim/generate.py || (echo "sim/generate.py not built yet — owner WS4 (docs/TEAM.md)"; exit 1)
	python -m sim.generate --seed 42

bench:            ## numbers for slides 5 and 6 (WS4)
	@test -f bench/run.py || (echo "bench/run.py not built yet — owner WS4"; exit 1)
	python -m bench.run

demo:             ## reset to the demo start state (WS3)
	@test -f api/app/demo.py || (echo "api/app/demo.py not built yet — owner WS3"; exit 1)
	cd api && python -m app.demo reset
