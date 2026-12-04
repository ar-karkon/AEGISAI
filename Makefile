# Targets named in docs/PLAN.md. A target whose owner has not built it yet says so.
# Code under api/ imports the repo's sim/ (rehearsal, oracle), so targets that run it from api/ put the
# repo root on PYTHONPATH, like pytest does (pyproject: pythonpath = [".", ".."]) and compose (/srv).
API_ENV = PYTHONPATH=$(CURDIR)/api:$(CURDIR)
.PHONY: setup fixtures test api-mock up down logs backup migrate worker seed bench demo demo-status submission probe eval results check-numbers e2e

setup:            ## local dev deps
	cd api && pip install -e ".[dev]"

fixtures:         ## regenerate contracts/fixtures from api/app/schemas.py
	cd api && PYTHONPATH=. python scripts/make_fixtures.py

test:             ## all python tests (api, sim, bench)
	cd api && python -m pytest -q

api-mock:         ## API serving fixtures, for web development (WS5)
	cd api && $(API_ENV) AEGIS_MOCK=1 uvicorn app.main:app --reload --port 8000

e2e:              ## demo path + axe WCAG AA in Chromium against the mock API (needs make seed and npm run build first)
	cd web && npm run e2e

migrate:          ## apply database migrations (DATABASE_URL)
	cd api && alembic upgrade head

worker:           ## run the job worker locally
	cd api && $(API_ENV) python -m app.worker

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

demo:             ## reset to the demo start state — WIPES the database (in compose if the stack runs, else locally)
	@if docker compose ps --status running -q api 2>/dev/null | grep -q .; then \
		docker compose exec -T api python -m app.demo reset --yes && docker compose restart api worker; \
	else \
		cd api && $(API_ENV) python -m app.demo reset --yes; \
	fi

demo-status:      ## what the demo database holds now
	@if docker compose ps --status running -q api 2>/dev/null | grep -q .; then \
		docker compose exec -T api python -m app.demo status; \
	else \
		cd api && $(API_ENV) python -m app.demo status; \
	fi

submission:       ## Quera ZIP (ROADMAP ع-۱۷): make submission DECK=… VIDEO=… REPO_URL=…/tree/v0.1 DEMO_URL=https://… [VIDEO_URL=…]
	python api/scripts/make_submission.py --deck "$(DECK)" --video "$(VIDEO)" --repo-url "$(REPO_URL)" --demo-url "$(DEMO_URL)" \
		$(if $(VIDEO_URL),--video-url "$(VIDEO_URL)")

probe:            ## Arvan gateway test (ع-۲): needs ARVAN_* in .env; output kept in docs/results/probe.txt
	cd api && $(API_ENV) python scripts/probe_arvan.py | tee ../docs/results/probe.txt

eval:             ## agent evaluation with the real model, both roles (ع-۵), then refresh docs/RESULTS.md
	@test -f data/generated/demo/ground_truth.jsonl || $(MAKE) seed
	cd api && $(API_ENV) python scripts/eval_agent.py --out ../docs/results
	cd api && $(API_ENV) python scripts/eval_agent.py --role compare --out ../docs/results
	$(MAKE) results

results:          ## docs/RESULTS.md table from docs/results/ (copies the last `make bench` output first, if any)
	@if [ -f bench/out/metrics.json ]; then cp bench/out/metrics.json docs/results/bench_metrics.json; fi
	@if [ -f bench/out_volume/metrics.json ]; then cp bench/out_volume/metrics.json docs/results/bench_metrics_volume.json; \
	  cp bench/out_volume/report.md docs/bench_report_volume.md; fi
	$(API_ENV) python api/scripts/results.py
	$(API_ENV) python api/scripts/check_numbers.py

check-numbers:    ## every number in the deck text and the video script has a source (ع-۲۲; also in CI)
	python api/scripts/results.py --check && python api/scripts/check_numbers.py
