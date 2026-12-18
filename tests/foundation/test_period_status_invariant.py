"""Invariant ADR-002 : une ligne de statut et une seule par entité × période,
quel que soit l'ordre de création des exercices et des entités (revue T-004)."""
from sqlalchemy import func, select

from app.modules.foundation.models import FiscalPeriod, LedgerPeriodStatus, LegalEntity


def test_one_status_row_per_entity_and_period_after_mixed_sequence(
    db_session, make_currency, make_entity, make_calendar, make_fiscal_year
):
    make_currency("EUR", "Euro", 2)
    make_currency("CHF", "Franc suisse", 2)
    assert make_calendar().status_code == 201
    assert make_fiscal_year(start_date="2026-07-01").status_code == 201
    make_entity("FR01", "Cabinet France", "FR", "EUR")
    assert make_fiscal_year(start_date="2027-07-01").status_code == 201
    make_entity("CH01", "Cabinet Suisse", "CH", "CHF", is_active=False)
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
    assert (entities, periods) == (2, 42)
    assert rows == distinct_pairs == entities * periods
