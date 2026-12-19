"""Chargement complet du référentiel et données de démonstration (T-012).

Tout passe par les services existants (aucune insertion SQL directe). Les deux fonctions sont
idempotentes : ce qui existe déjà est compté « unchanged ». Elles n'effectuent pas de commit
(c'est à l'appelant de le faire) et sont atomiques : une erreur annule tout ce qu'elles ont
écrit (savepoint).
"""
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation
from app.modules.foundation import services as foundation
from app.modules.ledger import journals, posting, reversals
from app.modules.ledger import services as ledger
from app.modules.ledger.models import JournalLine

CHART_CODE = "PCG-CABINET"
CHART_NAME = "Plan de comptes cabinet"
CALENDAR_CODE = "JUL-JUN"
CALENDAR_NAME = "Juillet-Juin"
CURRENCIES = (("EUR", "Euro"), ("CHF", "Franc suisse"), ("USD", "Dollar américain"))
COUNTRIES = {"France": "FR", "Belgique": "BE", "Luxembourg": "LU", "Suisse": "CH"}
# (début, statut initial) : exercices passés CLOSED, exercice en cours OPEN (spec 00 §6.2).
FISCAL_YEARS = (
    (date(2024, 7, 1), "CLOSED"),
    (date(2025, 7, 1), "CLOSED"),
    (date(2026, 7, 1), "OPEN"),
)
DEMO_TAG = "[DEMO]"


def _counter() -> dict[str, int]:
    return {"created": 0, "unchanged": 0}


def _read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# --- Référentiel ------------------------------------------------------------

def load_referential(session: Session, referentiel_dir: Path = Path("data/referentiel"),
                     allow_mass_deactivation: bool = False) -> dict:
    """Charge devises, entités, plan, calendrier, ledgers, exercices, dimensions, séquences
    et noms de journaux. Renvoie un résumé par objet."""
    referentiel_dir = Path(referentiel_dir)
    entity_rows = _read_csv(referentiel_dir / "legal_entities.csv")
    summary: dict = {}
    with session.begin_nested():
        # 1. Devises.
        cur = _counter()
        existing = {c.code for c in foundation.list_currencies(session)}
        for code, name in CURRENCIES:
            if code in existing:
                cur["unchanged"] += 1
            else:
                foundation.create_currency(session, code, name, 2)
                cur["created"] += 1
        summary["currencies"] = cur

        # 2. Entités.
        ent = _counter()
        known_entities = {e.code for e in foundation.list_legal_entities(session)}
        codes = []
        for row in entity_rows:
            code = row["code"].strip()
            country = COUNTRIES.get(row["country"].strip())
            if country is None:
                raise BusinessRuleViolation(
                    "REF-INVALID", f"[entité {code}] pays {row['country']!r} non géré.",
                    "country")
            codes.append(code)
            if code in known_entities:
                ent["unchanged"] += 1
                continue
            foundation.create_legal_entity(
                session, code, f"{row['country'].strip()} ({code})", country,
                row["accounting_currency"].strip())
            ent["created"] += 1
        summary["legal_entities"] = ent

        # 3. Plan de comptes.
        chart = ledger.load_chart_of_accounts(
            session, CHART_CODE, CHART_NAME, referentiel_dir,
            allow_mass_deactivation=allow_mass_deactivation)
        summary["reporting_natures"] = chart["reporting_natures"]
        summary["main_accounts"] = chart["main_accounts"]
        summary["deactivated_accounts"] = chart["deactivated"]
        summary["reappeared_inactive_accounts"] = chart["reappeared_inactive"]
        summary["manual_entry_divergences"] = chart["manual_entry_divergences"]

        # 4. Calendrier.
        cal = _counter()
        if any(c.code == CALENDAR_CODE for c in foundation.list_fiscal_calendars(session)):
            cal["unchanged"] += 1
        else:
            foundation.create_fiscal_calendar(session, CALENDAR_CODE, CALENDAR_NAME)
            cal["created"] += 1
        summary["fiscal_calendars"] = cal

        # 5. Ledgers (avant les exercices : le statut initial des périodes s'applique ensuite).
        led = _counter()
        for code in codes:
            _, created = ledger.create_ledger(session, code, CHART_CODE, CALENDAR_CODE)
            led["created" if created else "unchanged"] += 1
        summary["ledgers"] = led

        # 6. Exercices.
        years = _counter()
        known = {y.start_date for y in foundation.list_fiscal_years(session, CALENDAR_CODE)}
        for start, status in FISCAL_YEARS:
            if start in known:
                years["unchanged"] += 1
            else:
                foundation.create_fiscal_year(
                    session, CALENDAR_CODE, start, initial_status=status)
                years["created"] += 1
        summary["fiscal_years"] = years

        # 7. Dimensions, valeurs, entités autorisées, règles d'axes.
        dims = ledger.load_financial_dimensions(session, CHART_CODE, referentiel_dir)
        summary.update(dims)

        # 8. Séquences et noms de journaux, par entité.
        seqs, names = _counter(), _counter()
        for code in codes:
            have = {s.code for s in ledger.list_number_sequences(session, code)}
            for seq_code, seq_name, prefix, padding in (
                ("JRN", "Numéros de journal", "J-", 6),
                ("GEN", "Pièces du journal général", "GEN-", 6),
                ("OD", "Pièces des opérations diverses", "OD", 5),
            ):
                if seq_code in have:
                    seqs["unchanged"] += 1
                else:
                    ledger.create_number_sequence(
                        session, code, seq_code, seq_name, prefix=prefix, padding=padding,
                        is_continuous=True)
                    seqs["created"] += 1
            if ledger.read_ledger(session, code).journal_sequence_id is None:
                ledger.set_ledger_journal_sequence(session, code, "JRN")
            have_names = {j.code for j in ledger.list_journal_names(session, code)}
            for jcode, description in (("GEN", "Journal général"), ("OD", "Opérations diverses")):
                if jcode in have_names:
                    names["unchanged"] += 1
                else:
                    ledger.create_journal_name(
                        session, code, jcode, description, "GENERAL", jcode)
                    names["created"] += 1
        summary["number_sequences"] = seqs
        summary["journal_names"] = names
        session.flush()
    return summary


# --- Démonstration ----------------------------------------------------------

# Agence principale et agence du siège par entité (données de démonstration).
_MAIN_AGENCY = {"FR01": "PAR", "BE01": "BRU", "LU01": "LUX", "CH01": "GEN"}
_OVERHEAD_AGENCY = {"FR01": "SIEGE", "BE01": "BRU", "LU01": "LUX", "CH01": "GEN"}
_DEMO_ENTITIES = ("FR01", "BE01", "LU01", "CH01")
_RATE_START = date(2024, 7, 1)
_RATE_MONTHS = 36  # juillet 2024 à juin 2027


def _demo_rates(session: Session) -> dict[str, int]:
    """Taux mensuels fictifs EUR->CHF et EUR->USD (type DEFAULT)."""
    counter = _counter()
    for target, base, step in (("CHF", Decimal("0.9400"), Decimal("0.0025")),
                               ("USD", Decimal("1.0600"), Decimal("0.0040"))):
        have = {r.valid_from for r in foundation.list_exchange_rates(session, "EUR", target,
                                                                     "DEFAULT")}
        for i in range(_RATE_MONTHS):
            start = foundation.add_months(_RATE_START, i)
            if start in have:
                counter["unchanged"] += 1
                continue
            # Oscillation déterministe autour de la base (cycle de 8 mois).
            rate = base + step * Decimal(abs(i % 8 - 4))
            foundation.create_exchange_rate(
                session, "EUR", target, start, rate.quantize(Decimal("0.0001")))
            counter["created"] += 1
    return counter


def _has_demo(session: Session, entity: str) -> bool:
    return any((h.description or "").startswith(DEMO_TAG)
               for h in journals.list_journals(session, entity))


def _has_real_journal(session: Session, entity: str) -> bool:
    """Journal sans préfixe [DEMO]. Les journaux de contre-passation générés par le module
    (description « Contre-passation de ... ») sont de démonstration si leurs lignes le sont."""
    for h in journals.list_journals(session, entity):
        if (h.description or "").startswith(DEMO_TAG):
            continue
        has_demo_line = session.scalar(
            select(JournalLine.id).where(
                JournalLine.header_id == h.id,
                JournalLine.description.startswith(DEMO_TAG)).limit(1)) is not None
        if not has_demo_line:
            return True
    return False


def _journal(session, entity, journal_name, description, pieces) -> posting.PostingResult:
    """Crée un brouillon, y saisit les pièces (liste de listes de lignes) et le valide."""
    header = journals.create_journal(session, entity, journal_name, f"{DEMO_TAG} {description}")
    for group, lines in pieces:
        for line in lines:
            journals.add_line(session, entity, header.journal_number, voucher_group=group,
                              **line)
    return posting.post_journal(session, entity, header.journal_number)


def _pair(day: date, debit_acc: str, debit_dims: dict, credit_acc: str, credit_dims: dict,
          amount: str, text: str, currency: str = "EUR", **extra) -> list[dict]:
    """Deux lignes équilibrées ; `extra` : reversal_date (appliqué aux deux lignes)."""
    base = {"accounting_date": day, "currency": currency, "description": f"{DEMO_TAG} {text}"}
    return [
        {**base, "account": debit_acc, "debit": Decimal(amount), "dimensions": debit_dims,
         **extra},
        {**base, "account": credit_acc, "credit": Decimal(amount), "dimensions": credit_dims,
         **extra},
    ]


def _entity_demo(session: Session, entity: str, currency: str) -> dict:
    main, overhead = _MAIN_AGENCY[entity], _OVERHEAD_AGENCY[entity]
    cash_in = {"Agence": main, "NatureFlux": "ENC_CLI"}
    cash_out = {"Agence": overhead, "NatureFlux": "DEC_FRS"}
    fees = {"Agence": main, "TypeMission": "CO_TEN"}
    created = {"journals": 0, "entries": 0, "reversals": 0}

    def run(name, description, pieces):
        res = _journal(session, entity, name, description, pieces)
        created["journals"] += 1
        created["entries"] += len(res.entries)
        return res

    # Juillet : honoraires et frais généraux (journal général).
    pieces = [
        ("P1", _pair(date(2026, 7, 15), "530000", cash_in, "706100", fees, "12000.00",
                     "Honoraires de tenue comptable", currency)),
        ("P2", _pair(date(2026, 7, 20), "606400", {"Agence": overhead}, "530000", cash_out,
                     "800.00", "Fournitures de bureau", currency)),
    ]
    if entity == "CH01":  # RG-05 : pièce en EUR dans une entité tenue en CHF
        pieces.append(("P3", _pair(date(2026, 7, 22), "530000", cash_in, "706100", fees,
                                   "3000.00", "Honoraires facturés en EUR", "EUR")))
    run("GEN", "Honoraires et frais généraux - juillet 2026", pieces)

    # Juillet : salaires et encours FAE extourné au 1er août (opérations diverses).
    fae = _pair(date(2026, 7, 31), "418200", {"Agence": main}, "706300", fees, "5000.00",
                "Facture à établir - missions en cours", currency,
                reversal_date=date(2026, 8, 1))
    salary = _pair(date(2026, 7, 31), "641100", {"Agence": main}, "421000",
                   {"Agence": main}, "9000.00", "Salaires de juillet", currency)
    od = run("OD", "Salaires et factures à établir - juillet 2026",
             [("P1", salary), ("P2", fae)])

    # Août : honoraires.
    run("GEN", "Honoraires - août 2026", [
        ("P1", _pair(date(2026, 8, 14), "530000", cash_in, "706100", fees, "15000.00",
                     "Honoraires d'août", currency))])

    # Extourne à date de la FAE (RG-22) : écriture datée du 01/08/2026.
    result = reversals.run_scheduled_reversals(session, entity, date(2026, 8, 1))
    if result.refused:
        raise BusinessRuleViolation(
            "REF-INVALID", f"Extourne de démonstration refusée pour {entity} : "
            f"{[v.message for r in result.refused for v in r.violations]}")
    created["reversals"] += len(result.created)

    # FR01 : contre-passation de la pièce de salaires (RG-07 : jamais de modification).
    if entity == "FR01":
        salary_entry = next(e for e in od.entries if e.voucher_group == "P1")
        reversals.reverse_entry(
            session, entity, salary_entry.voucher, accounting_date=date(2026, 8, 5),
            text=f"{DEMO_TAG} Contre-passation des salaires de juillet (erreur de saisie)")
        created["reversals"] += 1
    return created


def load_demo(session: Session) -> dict:
    """Taux de change fictifs, puis journaux validés de juillet-août 2026 pour FR01, BE01,
    LU01 et CH01 (jamais FR02). Rejouable : une entité qui a déjà des journaux `[DEMO]` est
    laissée telle quelle. Refuse (REF-INVALID) de s'exécuter si une entité de démonstration a
    un journal qui n'est pas de démonstration : la démo est réservée à une base de démo."""
    summary: dict = {}
    with session.begin_nested():
        for code in _DEMO_ENTITIES:
            if _has_real_journal(session, code):
                raise BusinessRuleViolation(
                    "REF-INVALID",
                    f"Démonstration refusée : l'entité {code} contient des journaux qui ne sont "
                    f"pas de démonstration (sans préfixe {DEMO_TAG}). La démonstration est "
                    "réservée à une base de démonstration.")
        summary["exchange_rates"] = _demo_rates(session)
        entities = {}
        for code in _DEMO_ENTITIES:
            if _has_demo(session, code):
                entities[code] = {"status": "unchanged"}
                continue
            currency = foundation.get_accounting_currency(session, code).code
            entities[code] = {"status": "created",
                              **_entity_demo(session, code, currency)}
        summary["entities"] = entities
        session.flush()
    return summary
