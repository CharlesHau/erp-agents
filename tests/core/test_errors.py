from fastapi.testclient import TestClient

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.main import create_app


def _client() -> TestClient:
    app = create_app()

    @app.get("/_single")
    def single():
        raise BusinessRuleViolation("RG-01", "boom", field="x")

    @app.get("/_many")
    def many():
        raise BusinessRuleViolations(
            [BusinessRuleViolation("RG-01", "a"), BusinessRuleViolation("RG-02", "b", "f")]
        )

    return TestClient(app)


def test_single_violation_422():
    r = _client().get("/_single")
    assert r.status_code == 422
    assert r.json() == {"errors": [{"code": "RG-01", "message": "boom", "field": "x"}]}


def test_grouped_violations_422():
    r = _client().get("/_many")
    assert r.status_code == 422
    errors = r.json()["errors"]
    assert [e["code"] for e in errors] == ["RG-01", "RG-02"]
    assert errors[0]["field"] is None and errors[1]["field"] == "f"
