# Twiggy Genie (Phase 1 foundation)

    pip install -r requirements.txt
    PYTHONPATH=backend:. python scripts/seed_database.py
    PYTHONPATH=backend:. pytest backend/tests

Travel time: straight-line distance at 25 km/h. PostgreSQL needs a driver (psycopg) and is untested.

Run the API: `PYTHONPATH=backend uvicorn app.main:app`
Seeding (needs `PYTHONPATH=backend:.`) applies migrations first. Delete any twiggy.db from Phase 1.

REST docs are at /docs. Orders advance one status every ORDER_STEP_SECONDS (30). Delivery fee: Rs 30 + Rs 1 per travel minute. Cancel is allowed while PLACED or ACCEPTED.

## MCP
Endpoint: http://127.0.0.1:8000/mcp (served by the API process). Send `Authorization: Bearer <token>` from /api/eval/token. In MCP Inspector choose Streamable HTTP. When deployed, set MCP_ALLOWED_HOSTS to your host name.

## Web app
Export ANTHROPIC_API_KEY, start uvicorn, open http://127.0.0.1:8000. The .env file is not loaded automatically: run `set -a; . ./.env; set +a`.

To use Groq, set GROQ_API_KEY (it takes priority over Anthropic).
