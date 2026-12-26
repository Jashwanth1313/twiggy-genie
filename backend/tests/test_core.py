from datetime import datetime
import pytest
from app.guardrails import *
from scripts.seed_database import seed

def test_seed_is_complete_and_idempotent(tmp_path):
    url = f"sqlite:///{tmp_path}/t.db"
    assert seed(url) == seed(url) == [120, 3000]

def test_diet_and_allergens():
    egg = {"veg_type": "egg", "allergens": ["egg"]}
    assert violations(egg, "veg", []) and not violations(egg, "eggetarian", [])
    assert violations({"veg_type": "veg", "allergens": ["peanut"]}, "veg", ["peanuts"])
    assert violations({"veg_type": "veg", "allergens": None}, "veg", ["soy"])
    assert violations({"veg_type": "veg", "jain_friendly": False, "allergens": []}, "jain", [])
    with pytest.raises(ValueError):
        normalize_allergens(["sesame"])

def test_hours_and_eta():
    r = {"is_open": True, "open_hours": "18:00-02:00"}
    assert is_open(r, datetime(2026, 1, 1, 1)) and not is_open(r, datetime(2026, 1, 1, 12))
    assert not is_open({**r, "is_open": False}, datetime(2026, 1, 1, 20))
    assert eta_minutes(10, (17.4, 78.4), (17.4, 78.4)) == 10
