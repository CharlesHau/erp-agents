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


@pytest.fixture
def five_entities(client):
    """Devises EUR/CHF et les 5 entités du groupe (FR01, FR02, BE01, LU01 en EUR ; CH01 en CHF)."""
    for code, name in (("EUR", "Euro"), ("CHF", "Franc suisse")):
        r = client.post("/currencies", json={"code": code, "name": name, "decimals": 2})
        assert r.status_code == 201, r.text
    for code, country, cur in (
        ("FR01", "FR", "EUR"), ("FR02", "FR", "EUR"), ("BE01", "BE", "EUR"),
        ("LU01", "LU", "EUR"), ("CH01", "CH", "CHF"),
    ):
        r = client.post("/legal-entities", json={
            "code": code, "name": f"Entité {code}", "country_code": country,
            "accounting_currency": cur})
        assert r.status_code == 201, r.text


@pytest.fixture
def loaded_dimensions(db_session, five_entities, loaded_chart):
    """Devises, 5 entités, plan PCG-CABINET chargé, puis dimensions/valeurs/autorisations/
    règles d'axes chargées (T-006). Retourne le résumé du chargement."""
    from pathlib import Path

    from app.modules.ledger.services import load_financial_dimensions

    root = Path(__file__).resolve().parent.parent
    summary = load_financial_dimensions(db_session, "PCG-CABINET", root / "data" / "referentiel")
    db_session.flush()
    return summary


@pytest.fixture
def ledgers_ready(client, loaded_dimensions):
    """`loaded_dimensions` + calendrier JUL-JUN + ledgers des 5 entités sur PCG-CABINET.
    Réutilisable par les tests de combinaisons, de journaux (T-009) et d'écritures (T-010)."""
    if client.get("/fiscal-calendars/JUL-JUN").status_code == 404:
        r = client.post("/fiscal-calendars", json={"code": "JUL-JUN", "name": "Juillet-Juin"})
        assert r.status_code == 201, r.text
    for entity in ("FR01", "FR02", "BE01", "LU01", "CH01"):
        r = client.put(
            f"/legal-entities/{entity}/ledger",
            json={"chart_of_accounts": "PCG-CABINET", "fiscal_calendar": "JUL-JUN"},
        )
        assert r.status_code in (200, 201), r.text
    return loaded_dimensions


@pytest.fixture
def fr01_gen_journal(client, ledgers_ready):
    """`ledgers_ready` + FR01 : séquence de pièces VCH-GEN (préfixe GEN-), séquence de journaux
    JRN (préfixe J-) affectée au ledger, journal GEN. Réutilisable par T-009."""
    r = client.post("/legal-entities/FR01/number-sequences",
                    json={"code": "VCH-GEN", "name": "Pièces GEN", "prefix": "GEN-"})
    assert r.status_code == 201, r.text
    r = client.post("/legal-entities/FR01/number-sequences",
                    json={"code": "JRN", "name": "Numéros de journal", "prefix": "J-"})
    assert r.status_code == 201, r.text
    r = client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": "JRN"})
    assert r.status_code == 200, r.text
    r = client.post("/legal-entities/FR01/journal-names",
                    json={"code": "GEN", "description": "Journal général",
                          "journal_type": "GENERAL", "voucher_sequence": "VCH-GEN"})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def fr01_draft_balanced(client, fr01_gen_journal):
    """`fr01_gen_journal` + brouillon J-000001 (journal GEN, FR01) avec une pièce P1 équilibrée
    le 15/07/2026 : 706100 crédit 1 000,00 EUR (PAR / CO_TEN) et 530000 débit 1 000,00 EUR
    (PAR / ENC_CLI). Retourne {"number": ..., "lines": [ligne 1, ligne 2]}. Réutilisable par T-010."""
    r = client.post("/legal-entities/FR01/journals",
                    json={"journal_name": "GEN", "description": "Brouillon équilibré"})
    assert r.status_code == 201, r.text
    number = r.json()["journal_number"]
    base = {"accounting_date": "2026-07-15", "voucher_group": "P1", "currency": "EUR"}
    lines = []
    for body in (
        {"account": "706100", "credit": "1000.00",
         "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"}},
        {"account": "530000", "debit": "1000.00",
         "dimensions": {"Agence": "PAR", "NatureFlux": "ENC_CLI"}},
    ):
        r = client.post(f"/legal-entities/FR01/journals/{number}/lines", json={**base, **body})
        assert r.status_code == 201, r.text
        lines.append(r.json())
    return {"number": number, "lines": lines}


@pytest.fixture
def fr01_ready_to_post(client, fr01_draft_balanced):
    """`fr01_draft_balanced` + exercice 2026-2027 du calendrier JUL-JUN créé et période n° 1
    (juillet 2026) ouverte pour FR01 (les autres restent ON_HOLD). Réutilisable par T-011."""
    r = client.post("/fiscal-calendars/JUL-JUN/years", json={"start_date": "2026-07-01"})
    assert r.status_code == 201, r.text
    year = r.json()["name"]
    r = client.patch(f"/legal-entities/FR01/period-statuses/JUL-JUN/{year}/1",
                     json={"status": "OPEN"})
    assert r.status_code == 200, r.text
    return fr01_draft_balanced
