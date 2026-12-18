"""Invariant ADR-003 : une ligne de statut et une seule par entité × période du calendrier
de son ledger, aucune pour une entité sans ledger, quel que soit l'ordre de création des
exercices, des entités et des ledgers (revue T-004, adaptée à T-005)."""
from sqlalchemy import func, select

from app.modules.foundation.models import FiscalPeriod, LedgerPeriodStatus, LegalEntity


def test_one_status_row_per_entity_and_period_after_mixed_sequence(
    db_session, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger
):
    make_currency("EUR", "Euro", 2)
    make_currency("CHF", "Franc suisse", 2)
    assert make_calendar().status_code == 201
    assert make_fiscal_year(start_date="2026-07-01").status_code == 201
    make_entity("FR01", "Cabinet France", "FR", "EUR")
    make_ledger("FR01")  # le ledger crée les 14 lignes de l'exercice existant
    assert make_fiscal_year(start_date="2027-07-01").status_code == 201
    make_entity("CH01", "Cabinet Suisse", "CH", "CHF", is_active=False)
    make_entity("BE01", "Cabinet Belgique", "BE", "EUR")  # jamais de ledger
    make_ledger("CH01")
    assert make_fiscal_year(start_date="2025-07-01").status_code == 201

    entities = db_session.scalar(select(func.count()).select_from(LegalEntity))
    periods = db_session.scalar(select(func.count()).select_from(FiscalPeriod))
    rows = db_session.scalar(select(func.count()).select_from(LedgerPeriodStatus))
    distinct_pairs = db_session.scalar(
        select(func.count()).select_from(
            select(LedgerPeriodStatus.legal_entity_id, LedgerPeriodStatus.fiscal_period_id)
            .distinct()
            .subquery()
        )
    )
    be01_rows = db_session.scalar(
        select(func.count())
        .select_from(LedgerPeriodStatus)
        .join(LegalEntity, LegalEntity.id == LedgerPeriodStatus.legal_entity_id)
        .where(LegalEntity.code == "BE01")
    )
    assert (entities, periods) == (3, 42)
    # 2 entités avec ledger × 42 périodes ; BE01 (sans ledger) n'en a aucune.
    assert rows == distinct_pairs == 2 * periods
    assert be01_rows == 0
