from alembic import context
from sqlalchemy import create_engine
from app.db import Base, url

target = context.config.get_main_option("sqlalchemy.url") or url()
with create_engine(target).connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
