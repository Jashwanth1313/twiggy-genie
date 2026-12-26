import asyncio, os, socket, subprocess, sys, time
import httpx, httpx2
from sqlalchemy import create_engine, text
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from scripts.seed_database import seed, ROOT

def test_real_client(tmp_path):
    db = f"sqlite:///{tmp_path}/m.db"
    seed(db)
    with create_engine(db).begin() as conn:  # test copy only: make results independent of the clock
        conn.execute(text("UPDATE restaurants SET open_hours = '00:00-23:59'"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        env=os.environ | {"DATABASE_URL": db, "PYTHONPATH": str(ROOT / "backend")})
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try: httpx.get(base + "/docs"); break
            except httpx.TransportError: time.sleep(0.1)
        assert httpx.post(base + "/mcp", json={}).status_code == 401
        token = httpx.post(base + "/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}).json()["token"]
        asyncio.run(flow(base, token))
    finally:
        server.terminate(); server.wait()

async def flow(base, token):
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=20) as http:
        async with streamable_http_client(base + "/mcp", http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert names == {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
                async def run(name, ok=True, **args):
                    result = await session.call_tool(name, args)
                    assert result.is_error is (not ok), (name, result.content)
                    data = result.structured_content
                    return data.get("result", data) if ok else data
                found = await run("search_restaurants")
                assert found
                dish = (await run("get_menu", restaurant_id=found[0]["id"]))[0]
                await run("add_to_cart", dish_id=dish["id"])
                assert (await run("view_cart"))["items"][0]["quantity"] == 1
                await run("place_order", ok=False, confirmation_id="made-up")
                code = (await run("preview_order"))["confirmation_id"]
                order = await run("place_order", confirmation_id=code, approve_over_budget=True)
                assert (await run("track_order", order_id=order["id"]))["status"] == "PLACED"
                assert (await run("cancel_order", order_id=order["id"]))["status"] == "CANCELLED"
