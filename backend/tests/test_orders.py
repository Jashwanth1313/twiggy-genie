from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import update
from app import services as s
from app.main import app
from scripts.seed_database import seed

def test_order_security(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/o.db")
    monkeypatch.setattr(s, "is_open", lambda r, now=None: r["is_open"])
    seed()
    c = TestClient(app)
    def user():
        t = c.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}).json()["token"]
        return {"Authorization": f"Bearer {t}"}
    a, b = user(), user()
    r = c.get("/api/restaurants", headers=a).json()[0]
    dish = c.get(f"/api/restaurants/{r['id']}/menu", headers=a).json()[0]
    path = f"/api/cart/items/{dish['id']}"
    def preview(): return c.post("/api/orders/preview", json={}, headers=a).json()["confirmation_id"]
    def place(code, h=a, **kw): return c.post("/api/orders", json={"confirmation_id": code, **kw}, headers=h)

    assert c.post(path, json={"quantity": 1}, headers=a).status_code == 200
    assert c.get("/api/cart", headers=b).json()["items"] == []
    assert c.post("/api/cart/items/D0002", json={"quantity": 1}, headers=a).status_code == 409  # chicken
    assert place("made-up").status_code == 409
    old = preview()
    assert place(old, b).status_code == 409
    c.put(path, json={"quantity": 50}, headers=a)
    assert place(old).status_code == 409  # cart changed
    big = preview()
    assert place(big, approve_over_budget=True).status_code == 409  # over 2000
    c.put(path, json={"quantity": 1}, headers=a)
    code = preview()
    for db in s_db():
        db.execute(update(s.Confirmation).values(expires_at=s.now() - timedelta(seconds=1))); db.commit()
    assert place(code).status_code == 409  # expired
    code = preview()
    order = place(code, approve_over_budget=True)
    assert order.status_code == 201
    assert place(code, approve_over_budget=True).status_code == 409  # reuse
    url = f"/api/orders/{order.json()['id']}"
    assert c.get(url, headers=b).status_code == 404
    seen = []
    for _ in range(2):
        for db in s_db(): s.advance(db, 0)
        seen.append(c.get(url, headers=a).json()["status"])
    assert seen == ["ACCEPTED", "PREPARING"]
    assert c.post(url + "/cancel", headers=a).status_code == 409
    closed = c.post("/api/cart/items/" + closed_dish(), json={"quantity": 1}, headers=user())
    assert closed.json()["detail"] == "restaurant is closed"

def s_db():
    from app.db import get_db
    return get_db()

def closed_dish():
    from sqlalchemy import select
    for db in s_db():
        q = select(s.Dish).join(s.Restaurant).where(s.Restaurant.is_open.is_(False), s.Dish.veg_type == "veg")
        return next(d.id for d in db.scalars(q) if "peanut" not in d.allergens)
