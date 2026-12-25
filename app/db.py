from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app import config

engine = create_engine(config.DATABASE_URL, pool_size=5, max_overflow=5, pool_pre_ping=True)


@contextmanager
def tenant_session(tenant_id: str):
    """One transaction locked to one tenant. Row-Level Security reads app.tenant_id."""
    with Session(engine) as session, session.begin():
        session.execute(text("select set_config('app.tenant_id', :t, true)"), {"t": tenant_id})
        yield session


def ping() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("select 1"))
        return True
    except Exception:
        return False
