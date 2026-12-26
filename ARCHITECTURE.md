# Architecture
One FastAPI process: web page, REST API, MCP server at `/mcp`, chat agent and order simulator.
`services.py` holds all business logic; REST and MCP are thin wrappers over it.

**Request flow.** Browser → `/api/chat` → agent → model. Tool calls go from the agent over Streamable HTTP
to `/mcp` with the user's token. Results stream back as server-sent events. The menu browser uses REST.

**Authentication.** Passwords use scrypt. Bearer tokens are random, stored as SHA-256, expire after 30 days.
The user ID always comes from the token, never from a tool argument.

**Confirmation IDs.** Random, stored hashed, 10-minute expiry, single use, tied to user, cart version and an
order snapshot that is recomputed at placement. Conditional updates stop double placement.
The chat model is not given `place_order`. External MCP clients can call it, so user approval there
depends on the client.

**Guardrails.** `guardrails.py` checks diet, allergens (unknown = unsafe) and hours when adding, previewing and
placing. Restaurant text is never treated as instructions. Orders over Rs 2000 or over budget need explicit flags.

**Order lifecycle.** PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED, advanced by a background
task. Cancel is allowed in the first two states.

**Evaluation.** `evaluation/run_evals.py`: `tools` mode checks rules through a real MCP client with a scripted
planner; `agent` mode sends intent text to the model and judges outcomes with simple heuristics.

**Limits.** SQLite tested, PostgreSQL untested. Pending chat approvals live in memory (one server process).
Delivery starts from the city centre because the data has no user coordinates.

**Failures and changes.** First tools run: 33 of 34 passed. Case 5 failed because the planner chose a cheap dish, so 10 of them stayed under Rs 2000. The planner now picks an expensive dish for that case. It substitutes another dish if no paneer biryani is available, so the case tests the approval gate, not dish matching.
