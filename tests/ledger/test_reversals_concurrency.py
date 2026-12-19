"""T-011 : deux contre-passations simultanées de la même pièce (RG-07) : une seule réussit.

Mêmes mécanisme de données committées et de nettoyage que test_posting_concurrency.py.
"""
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.ledger.posting import post_journal
from app.modules.ledger.reversals import reverse_entry
from tests.ledger.test_posting_concurrency import _wipe


@pytest.fixture
def db_session(engine):
    with engine.connect() as c:
        if c.execute(text("SELECT count(*) FROM legal_entity")).scalar():
            pytest.skip("base de test non vide : nettoyage destructif refusé")
    session = Session(bind=engine)
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        _wipe(engine)


def test_rg07_double_contre_passation_concurrente_une_seule_reussit(
        engine, db_session, fr01_ready_to_post):
    post_journal(db_session, "FR01", fr01_ready_to_post["number"])
    db_session.commit()
    outcomes = []
    barrier = threading.Barrier(2)

    def worker():
        with Session(bind=engine) as s:
            try:
                barrier.wait(timeout=10)
                reverse_entry(s, "FR01", "GEN-000001")
                s.commit()
                outcomes.append("ok")
            except (BusinessRuleViolation, BusinessRuleViolations) as exc:
                s.rollback()
                outcomes.append(exc)
            except Exception as exc:  # noqa: BLE001 - échec technique : on le remonte
                s.rollback()
                outcomes.append(exc)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert len(outcomes) == 2
    assert outcomes.count("ok") == 1, outcomes
    err = next(o for o in outcomes if o != "ok")
    codes = [v.code for v in getattr(err, "violations", [err])]
    assert codes == ["RG-07"], outcomes
    with engine.connect() as c:
        assert c.execute(text(
            "SELECT count(*) FROM general_journal_entry WHERE reversed_entry_id IS NOT NULL"
        )).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM general_journal_entry")).scalar() == 2
