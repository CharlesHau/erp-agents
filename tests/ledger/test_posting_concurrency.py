"""T-010 : double validation concurrente du même journal (deux connexions réelles).

Ce test a besoin de données *committées* (visibles depuis deux connexions) : il surcharge donc
la fixture `db_session` du module avec une session réelle, qui sert à la chaîne de fixtures
habituelle (`fr01_ready_to_post`), puis commit.

Nettoyage : écritures validées et combinaisons sont immuables (triggers), donc non supprimables par
DELETE. Le nettoyage désactive **uniquement ici** les triggers utilisateur des tables
protégées (`ALTER TABLE ... DISABLE TRIGGER USER`, permis car `erp` en est propriétaire), vide
toutes les tables de données (sauf `alembic_version`) par TRUNCATE, puis réactive les triggers
dans un `finally`. La base de test est vide au repos (tous les autres tests sont annulés en
fin de transaction) ; si ce n'est pas le cas, le test est ignoré plutôt que d'effacer des données.
"""
import threading
import time

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.ledger.posting import post_journal

PROTECTED = ("general_journal_entry", "general_journal_account_entry", "journal_header",
             "dimension_combination", "dimension_combination_value",
             "journal_line")


@pytest.fixture
def db_session(engine):
    """Surcharge locale : session réelle, qui committe (pas de transaction englobante)."""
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


def _wipe(engine):
    with engine.begin() as c:
        tables = [r[0] for r in c.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename <> 'alembic_version'"))]
        try:
            for t in PROTECTED:
                c.execute(text(f"ALTER TABLE {t} DISABLE TRIGGER USER"))
            c.execute(text("TRUNCATE " + ", ".join(tables) + " CASCADE"))
        finally:
            for t in PROTECTED:
                c.execute(text(f"ALTER TABLE {t} ENABLE TRIGGER USER"))


def test_double_validation_concurrente_une_seule_reussit(engine, db_session,
                                                          fr01_ready_to_post):
    db_session.commit()  # données de la fixture visibles des autres connexions
    number = fr01_ready_to_post["number"]
    conn_a, conn_b, conn_mon = engine.connect(), engine.connect(), engine.connect()
    sess_a, sess_b = Session(bind=conn_a), Session(bind=conn_b)
    outcome = {}

    def worker():
        try:
            post_journal(sess_b, "FR01", number)
            sess_b.commit()
            outcome["b"] = "ok"
        except (BusinessRuleViolation, BusinessRuleViolations) as exc:
            sess_b.rollback()
            outcome["b"] = exc

    try:
        post_journal(sess_a, "FR01", number)  # verrou du journal tenu, non validé
        t = threading.Thread(target=worker, daemon=True)
        t.start()
        blocked = False
        for _ in range(100):
            n = conn_mon.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                "AND datname = current_database()")).scalar()
            conn_mon.rollback()
            if n:
                blocked = True
                break
            time.sleep(0.05)
        assert blocked, "la seconde validation ne semble pas attendre le verrou du journal"
        assert "b" not in outcome
        sess_a.commit()
        t.join(timeout=10)
        assert not t.is_alive(), "timeout : la seconde validation est restée bloquée"
        exc = outcome["b"]
        assert exc != "ok", "les deux validations ont réussi"
        violations = getattr(exc, "violations", [exc])
        assert [v.code for v in violations] == ["REF-INVALID"]
        assert "déjà validé" in violations[0].message
        with engine.connect() as c:
            assert c.execute(text(
                "SELECT status FROM journal_header WHERE journal_number = :n"),
                {"n": number}).scalar() == "POSTED"
            assert c.execute(text(
                "SELECT array_agg(voucher) FROM general_journal_entry")).scalar() == [
                "GEN-000001"]
            assert c.execute(text(
                "SELECT count(*) FROM general_journal_account_entry")).scalar() == 2
            assert c.execute(text(
                "SELECT next_number FROM number_sequence WHERE code = 'VCH-GEN'")).scalar() == 2
    finally:
        sess_a.rollback(); sess_b.rollback()
        sess_a.close(); sess_b.close()
        conn_a.close(); conn_b.close(); conn_mon.close()
