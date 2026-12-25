import os

from alembic import context
from sqlalchemy import create_engine

# Migrations run as the database owner; the app itself uses a restricted role.
url = os.environ["MIGRATION_DATABASE_URL"]
with create_engine(url).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
