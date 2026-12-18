from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.main import create_app


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_health_database_unreachable():
    engine = create_engine(
        "postgresql+psycopg://erp:erp@localhost:1/nope", connect_args={"connect_timeout": 2}
    )

    def bad_session():
        with Session(engine) as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_session] = bad_session
    r = TestClient(app).get("/health")
    assert r.status_code == 503
    assert r.json()["database"] == "error"
    assert r.json()["status"] == "error"
