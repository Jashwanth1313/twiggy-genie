"""Run migrations, then import the catalogue (idempotent)."""
import json, os
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, insert, select
from app.db import Dish, Restaurant, url as default_url

ROOT = Path(__file__).resolve().parents[1]

def seed(url=None):
    url = url or default_url()
    cfg = Config()
    cfg.set_main_option("script_location", str(ROOT / "backend/migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    counts = []
    with create_engine(url).begin() as db:
        for model in (Restaurant, Dish):
            rows = json.loads((ROOT / "dataset" / f"{model.__tablename__}.json").read_text())
            have = set(db.scalars(select(model.id)))
            new = [r for r in rows if r["id"] not in have]
            if new:
                db.execute(insert(model.__table__), new)
            counts.append(db.scalar(select(func.count()).select_from(model)))
    return counts

if __name__ == "__main__":
    print("restaurants, dishes:", seed())
