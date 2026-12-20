import os
import sys
import pathlib

BACKEND = pathlib.Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

os.environ["DATABASE_URL"] = "sqlite:////tmp/reconcileiq_test.db"
os.environ["WEBHOOK_SECRET"] = "test-secret"
os.environ["DATA_DIR"] = str(ROOT / "data")

import pytest


@pytest.fixture(scope="session", autouse=True)
def _init_tables():
    from app.core.database import init_db
    init_db()


@pytest.fixture(scope="session")
def db():
    from app.core.database import init_db, get_engine, SessionLocal
    init_db()
    SessionLocal.configure(bind=get_engine())
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture(scope="session")
def dataset():
    from app.services.loader import Dataset
    return Dataset.from_csv(ROOT / "data")
