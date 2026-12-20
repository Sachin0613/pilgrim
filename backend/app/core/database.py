from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from typing import Iterator

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    kwargs = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    if "pooler.supabase.com" in url:
        # Supabase transaction-mode pooler: no holding connections open, and
        # server-side prepared statements collide across pooled backends
        # ("prepared statement already exists"), so disable them per connection.
        from sqlalchemy.pool import NullPool
        kwargs["poolclass"] = NullPool
    engine = create_engine(url, **kwargs)
    if "pooler.supabase.com" in url:
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def _disable_prepare(dbapi_conn, _record):
            # psycopg3 auto-prepares statements after N executions; on a
            # transaction pooler those names collide across sessions
            # ("prepared statement _pg3_0 already exists"). None = never prepare.
            try:
                dbapi_conn.prepare_threshold = None
            except Exception:
                pass
    return engine


engine = None
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def get_engine():
    global engine
    if engine is None:
        engine = _make_engine()
    return engine


def init_db() -> None:
    # Tables are created via Supabase migration (alembic-style SQL in docs/).
    from app import models  # noqa: F401  (register mappers)
    Base.metadata.create_all(get_engine())


def get_db() -> Iterator[Session]:
    SessionLocal.configure(bind=get_engine())
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
