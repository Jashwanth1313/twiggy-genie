from fastapi.testclient import TestClient
from app.main import app
from scripts.seed_database import seed

def bearer(t): return {"Authorization": f"Bearer {t}"}

def test_auth_flows(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/a.db")
    seed()
    c = TestClient(app)
    body = {"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 500}
    a, b = (c.post("/api/eval/token", json=body).json()["token"] for _ in range(2))
    assert a != b
    assert c.get("/api/profile", headers=bearer(a)).json()["allergens"] == ["peanut"]
    for bad in ({"diet": "vegan"}, {"allergens": ["sesame"]}, {"budget": 0}):
        assert c.post("/api/eval/token", json=body | bad).status_code == 422
    user = body | {"name": "A", "email": "a@example.com", "password": "secret-pass", "address": "Road 1"}
    assert c.post("/api/auth/register", json=user).status_code == 201
    assert c.post("/api/auth/register", json=user).status_code == 409
    assert c.post("/api/auth/login", json=user | {"password": "wrong-pass"}).status_code == 401
    t = c.post("/api/auth/login", json=user).json()["token"]
    assert c.post("/api/auth/logout", headers=bearer(t)).status_code == 204
    assert c.get("/api/profile", headers=bearer(t)).status_code == 401
