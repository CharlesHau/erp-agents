from argparse import Namespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.main import create_app


def alembic_config(db_url: str) -> Config:
    cfg = Config("alembic.ini")
    cfg.cmd_opts = Namespace(x=[f"db_url={db_url}"])
    return cfg


@pytest.fixture(scope="session")
def test_db_url() -> str:
    return get_settings().test_database_url


@pytest.fixture(scope="session")
def engine(test_db_url):
    command.upgrade(alembic_config(test_db_url), "head")
    eng = create_engine(test_db_url)
    yield eng
    eng.dispose()


@pytest.fixture
def db_session(engine):
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def app(db_session):
    application = create_app()
    application.dependency_overrides[get_session] = lambda: db_session
    return application


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def loaded_chart(db_session):
    """Plan PCG-CABINET (40 natures, 168 comptes) chargé depuis data/referentiel/ via le
    service de T-005, dans la transaction de test (annulée en fin de test)."""
    from pathlib import Path

    from app.modules.ledger.services import load_chart_of_accounts

    root = Path(__file__).resolve().parent.parent
    summary = load_chart_of_accounts(
        db_session, "PCG-CABINET", "Plan de comptes cabinet", root / "data" / "referentiel"
    )
    db_session.flush()
    return summary
