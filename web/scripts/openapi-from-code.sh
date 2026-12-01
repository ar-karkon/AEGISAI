#!/usr/bin/env bash
# Write web/openapi.json straight from api/app (no running server needed), then regenerate lib/api-types.ts.
# Includes WS2's router even while app/main.py does not mount it yet, so the types cover the whole contract.
set -euo pipefail
cd "$(dirname "$0")/../../api"
AEGIS_MOCK=1 PYTHONPATH=.:.. python - > ../web/openapi.json <<'PY'
import json
from app.main import app
from app.agent.api import router
s = app.openapi()
if "/api/v1/documents" not in s["paths"]:
    app.include_router(router)
    app.openapi_schema = None
    s = app.openapi()
print(json.dumps(s, ensure_ascii=False, indent=1))
PY
cd ../web && npx openapi-typescript openapi.json -o lib/api-types.ts
