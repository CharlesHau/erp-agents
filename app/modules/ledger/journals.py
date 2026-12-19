"""Saisie du journal général en brouillon (T-009) : RG-02, RG-04 (saisie manuelle), RG-17.

Les contrôles de ligne sont groupés (RG-10). La validation comptable (équilibre, période,
numéros de pièce) relève de T-010. Aucun commit ici : la transaction est celle de l'appelant.

Relecture des dimensions : la combinaison est relue en base ; la provenance (ENTERED,
DEFAULT, FIXED, DERIVED) n'est pas conservée, elle est recalculée à la lecture à partir des
règles du compte (`dimensions.read_stored_combinations`).
"""

import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.core.money import round_amount
from app.modules.foundation import services as foundation
from app.modules.foundation.models import Currency, LegalEntity
from app.modules.ledger import dimensions as combos
from app.modules.ledger.models import (
    DimensionCombinationValue,
    DimensionValue,
    FinancialDimension,
    JournalHeader,
    JournalLine,
    JournalName,
    Ledger,
    MainAccount,
)
from app.modules.ledger.services import allocate_number

DRAFT = "DRAFT"
POSTED = "POSTED"
_MAX_ABS = Decimal(10) ** 14  # Numeric(20, 6)


def _v(code: str, message: str, field: str | None = None, status: int = 422):
    return BusinessRuleViolation(code, message, field, status_code=status)


def _raise(violations: list[BusinessRuleViolation]) -> None:
    if len(violations) == 1:
        raise violations[0]
    if violations:
        raise BusinessRuleViolations(violations)


# --- En-têtes --------------------------------------------------------------

def _entity(session: Session, code: str) -> LegalEntity:
    return foundation.read_legal_entity(session, code)


def _find_header(session: Session, entity: LegalEntity, number: str, lock: bool = False):
    stmt = select(JournalHeader).where(
        JournalHeader.legal_entity_id == entity.id,
        JournalHeader.journal_number == (number or "").strip().upper(),
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    header = session.scalar(stmt)
    if header is None:
        raise _v("REF-NOT-FOUND", f"Journal {number} introuvable pour l'entité {entity.code}.",
                 "journal_number", 404)
    return header


def read_journal(session: Session, entity_code: str, number: str) -> JournalHeader:
    return _find_header(session, _entity(session, entity_code), number)


def create_journal(
    session: Session, entity_code: str, journal_name: str, description: str | None = None
) -> JournalHeader:
    entity = _entity(session, entity_code)
    code = (journal_name or "").strip().upper()
    name = session.scalar(select(JournalName).where(
        JournalName.legal_entity_id == entity.id, JournalName.code == code))
    if name is None:
        raise _v("REF-UNKNOWN", f"Journal {code} inconnu pour l'entité {entity.code}.",
                 "journal_name")
    if not name.is_active:
        raise _v("REF-INVALID", f"Le journal {code} est inactif.", "journal_name")
    ledger = session.scalar(select(Ledger).where(Ledger.legal_entity_id == entity.id))
    if ledger is None or ledger.journal_sequence_id is None:
        raise _v("REF-INVALID",
                 f"L'entité {entity.code} n'a pas de séquence de numérotation des journaux "
                 "(ledger).", "journal_sequence")
    number = allocate_number(session, ledger.journal_sequence_id)
    header = JournalHeader(
        legal_entity_id=entity.id, journal_name_id=name.id, journal_number=number,
        description=(description or "").strip() or None, status=DRAFT)
    session.add(header)
    session.flush()
    return header


def list_journals(
    session: Session, entity_code: str, status: str | None = None,
    journal_name: str | None = None,
) -> list[JournalHeader]:
    entity = _entity(session, entity_code)
    stmt = select(JournalHeader).where(JournalHeader.legal_entity_id == entity.id)
    if status:
        status = status.strip().upper()
        if status not in (DRAFT, POSTED):
            raise _v("REF-INVALID", "Statut inconnu (DRAFT ou POSTED).", "status")
        stmt = stmt.where(JournalHeader.status == status)
    if journal_name:
        stmt = stmt.join(JournalName, JournalName.id == JournalHeader.journal_name_id).where(
            JournalName.code == journal_name.strip().upper())
    return list(session.scalars(stmt.order_by(JournalHeader.journal_number)))


def _require_draft(header: JournalHeader) -> None:
    if header.status != DRAFT:
        raise _v("REF-INVALID",
                 f"Le journal {header.journal_number} est validé : il n'est plus modifiable.",
                 "status")


def delete_journal(session: Session, entity_code: str, number: str) -> None:
    entity = _entity(session, entity_code)
    header = _find_header(session, entity, number, lock=True)
    _require_draft(header)
    session.execute(delete(JournalLine).where(JournalLine.header_id == header.id))
    session.delete(header)
    session.flush()


def count_lines(session: Session, header: JournalHeader) -> int:
    return session.scalar(
        select(func.count()).select_from(JournalLine).where(JournalLine.header_id == header.id)
    ) or 0


# --- Contrôles d'une ligne --------------------------------------------------

@dataclass
class _LineValues:
    accounting_date: date
    voucher_group: str | None
    account: str
    dimensions: dict[str, str | None]
    description: str | None
    currency: str
    debit: Decimal | None
    credit: Decimal | None
    reversal_date: date | None
    proj_id: str | None
    worker: str | None
    quantity: Decimal | None


def _text(value: str | None, max_len: int | None, field: str, errs: list) -> str | None:
    cleaned = (value or "").strip() or None
    if cleaned and max_len and len(cleaned) > max_len:
        errs.append(_v("REF-INVALID", f"{field} : {max_len} caractères au maximum.", field))
    return cleaned


def _check_decimal(value, field: str, decimals: int, errs: list) -> bool:
    """Valide la nature et la précision d'un montant ; renvoie True s'il est exploitable."""
    if isinstance(value, float) or not isinstance(value, Decimal | int):
        errs.append(_v("REF-INVALID", f"{field} : un montant doit être un Decimal.", field))
        return False
    value = Decimal(value)
    if not value.is_finite() or abs(value) >= _MAX_ABS:
        errs.append(_v("REF-INVALID", f"{field} : montant hors limites.", field))
        return False
    exponent = value.normalize().as_tuple().exponent
    if exponent < -decimals:
        errs.append(_v("REF-INVALID",
                       f"{field} : {decimals} décimale(s) au maximum pour cette devise "
                       "(aucun arrondi automatique).", field))
        return False
    return True


def collect_line_errors(
    session: Session, entity: LegalEntity, header: JournalHeader, v: _LineValues
) -> tuple[list[BusinessRuleViolation], MainAccount | None, Currency | None]:
    """Applique tous les contrôles de ligne sans rien écrire et renvoie les violations
    (RG-10). Réutilisé à la saisie (T-009) et à la validation du journal (T-010)."""
    errs: list[BusinessRuleViolation] = []

    ledger = session.scalar(select(Ledger).where(Ledger.legal_entity_id == entity.id))
    account = None
    if ledger is not None:
        account = session.scalar(select(MainAccount).where(
            MainAccount.chart_of_accounts_id == ledger.chart_of_accounts_id,
            MainAccount.account_number == (v.account or "").strip()))

    currency = session.scalar(select(Currency).where(
        Currency.code == (v.currency or "").strip().upper()))
    if currency is None:
        errs.append(_v("REF-UNKNOWN", f"Devise {v.currency} inconnue.", "currency"))

    # Combinaison de dimensions : collecte sans création, puis création si tout est valide.
    try:
        combos.resolve_combination(
            session, entity.code, v.account, v.dimensions, persist=False)
    except BusinessRuleViolation as exc:
        errs.append(exc)
    except BusinessRuleViolations as exc:
        errs.extend(exc.violations)

    # RG-04 : saisie manuelle.
    if account is not None and header.journal_name.journal_type == "GENERAL" \
            and not account.allow_manual_entry:
        errs.append(_v("RG-04",
                       f"Le compte {account.account_number} n'accepte pas la saisie manuelle : "
                       "il ne se mouvemente que par un module auxiliaire (clients, "
                       "fournisseurs, immobilisations, banque, missions…).", "account"))

    # RG-02.
    decimals = currency.decimals if currency is not None else 6
    if v.debit is not None and v.credit is not None:
        errs.append(_v("RG-02", "Une ligne porte un débit ou un crédit, jamais les deux.",
                       "debit"))
    elif v.debit is None and v.credit is None:
        errs.append(_v("RG-02", "Une ligne porte un débit ou un crédit.", "debit"))
    for field, value in (("debit", v.debit), ("credit", v.credit)):
        if value is None:
            continue
        if _check_decimal(value, field, decimals, errs) and Decimal(value) <= 0:
            errs.append(_v("RG-02", f"{field} : le montant doit être strictement positif.",
                           field))

    # RG-17.
    if account is not None:
        if account.requires_reversal_date:
            if v.reversal_date is None:
                errs.append(_v("RG-17",
                               f"Le compte {account.account_number} exige une date d'extourne.",
                               "reversal_date"))
            elif v.reversal_date <= v.accounting_date:
                errs.append(_v("RG-17", "La date d'extourne doit être postérieure à la date "
                               "comptable.", "reversal_date"))
        elif v.reversal_date is not None:
            errs.append(_v("REF-INVALID",
                           f"Le compte {account.account_number} n'admet pas de date d'extourne.",
                           "reversal_date"))

    if v.quantity is not None:
        if _check_decimal(v.quantity, "quantity", 6, errs) and Decimal(v.quantity) < 0:
            errs.append(_v("REF-INVALID", "quantity : la quantité doit être positive ou nulle.",
                           "quantity"))

    return errs, account, currency


def _check_line(
    session: Session, entity: LegalEntity, header: JournalHeader, v: _LineValues
) -> tuple[MainAccount | None, Currency | None, object | None]:
    """Contrôles de `collect_line_errors`, puis création de la combinaison si tout est valide ;
    lève toutes les violations ensemble (RG-10)."""
    errs, account, currency = collect_line_errors(session, entity, header, v)
    combination = None
    if not errs:
        combination = combos.resolve_combination(
            session, entity.code, v.account, v.dimensions, persist=True).combination
    _raise(errs)
    return account, currency, combination


def raise_violations(violations: list[BusinessRuleViolation]) -> None:
    _raise(violations)


def _clean_values(raw: dict, errs: list[BusinessRuleViolation]) -> _LineValues:
    return _LineValues(
        accounting_date=raw["accounting_date"],
        voucher_group=_text(raw.get("voucher_group"), 20, "voucher_group", errs),
        account=raw["account"],
        dimensions=raw.get("dimensions") or {},
        description=(raw.get("description") or "").strip() or None,
        currency=raw["currency"],
        debit=raw.get("debit"), credit=raw.get("credit"),
        reversal_date=raw.get("reversal_date"),
        proj_id=_text(raw.get("proj_id"), 20, "proj_id", errs),
        worker=_text(raw.get("worker"), 20, "worker", errs),
        quantity=raw.get("quantity"),
    )


def _check_and_clean(session, entity, header, raw: dict):
    """Fusionne les erreurs de format (longueurs) et celles de `_check_line`."""
    errs: list[BusinessRuleViolation] = []
    values = _clean_values(raw, errs)
    checked = None
    try:
        checked = _check_line(session, entity, header, values)
    except BusinessRuleViolation as exc:
        errs.append(exc)
    except BusinessRuleViolations as exc:
        errs.extend(exc.violations)
    _raise(errs)
    return values, checked


def _stored_dimensions(session: Session, combination_id) -> dict[str, str | None]:
    rows = session.execute(
        select(FinancialDimension.code, DimensionValue.value)
        .join(DimensionCombinationValue,
              DimensionCombinationValue.dimension_id == FinancialDimension.id)
        .join(DimensionValue, DimensionValue.id == DimensionCombinationValue.dimension_value_id)
        .where(DimensionCombinationValue.combination_id == combination_id))
    return {code: value for code, value in rows}


# --- Lignes -----------------------------------------------------------------

_AUTO_GROUP = re.compile(r"^P(\d+)$")


def default_voucher_group(
    session: Session, header: JournalHeader, accounting_date: date
) -> str:
    """Groupe de pièce d'une ligne ajoutée sans `voucher_group`.

    Règle (inspirée de l'option D365 « nouveau numéro de pièce : en équilibre ») :
    - la ligne reprend le groupe de la dernière ligne du journal (plus grand `line_number`) si
      ce groupe est renseigné, si la date comptable est celle de cette ligne et si la pièce de
      ce groupe n'est pas encore équilibrée ;
    - sinon (journal vide, groupe vide, date différente, pièce équilibrée) : nouveau groupe
      `P<n>`, n = plus grand numéro `P<n>` existant dans le journal + 1 (1 si aucun).

    « Équilibrée » : en devise de transaction, par devise, sur les lignes de ce groupe ; les
    lignes statistiques s'équilibrent entre elles (RG-18), comme au contrôle de validation.
    Le groupe est ouvert dès qu'un solde (devise, financier/statistique) est non nul.
    L'appelant tient le verrou du journal."""
    lines = list(session.scalars(
        select(JournalLine).where(JournalLine.header_id == header.id)
        .order_by(JournalLine.line_number)))
    last = lines[-1] if lines else None
    if last is not None and (last.voucher_group or "").strip() \
            and last.accounting_date == accounting_date:
        group = last.voucher_group
        balances: dict[tuple[bool, str], Decimal] = {}
        for ln in lines:
            if ln.voucher_group != group:
                continue
            key = (ln.main_account.is_statistical, ln.transaction_currency.code)
            balances[key] = balances.get(key, Decimal(0)) \
                + (ln.debit or Decimal(0)) - (ln.credit or Decimal(0))
        if any(total != 0 for total in balances.values()):
            return group
    numbers = [int(m.group(1)) for ln in lines
               if (m := _AUTO_GROUP.match(ln.voucher_group or ""))]
    return f"P{max(numbers, default=0) + 1}"


def add_line(session: Session, entity_code: str, number: str, **raw) -> JournalLine:
    entity = _entity(session, entity_code)
    header = _find_header(session, entity, number, lock=True)  # verrou : line_number séquentiel
    _require_draft(header)
    if not (raw.get("voucher_group") or "").strip() and raw.get("accounting_date") is not None:
        raw["voucher_group"] = default_voucher_group(session, header, raw["accounting_date"])
    values, (account, currency, combination) = _check_and_clean(session, entity, header, raw)
    last = session.scalar(
        select(func.max(JournalLine.line_number)).where(JournalLine.header_id == header.id))
    line = JournalLine(
        header_id=header.id, line_number=(last or 0) + 1,
        accounting_date=values.accounting_date, voucher_group=values.voucher_group,
        main_account_id=account.id, dimension_combination_id=combination.id,
        description=values.description, transaction_currency_id=currency.id,
        debit=values.debit, credit=values.credit, reversal_date=values.reversal_date,
        proj_id=values.proj_id, worker=values.worker, quantity=values.quantity)
    session.add(line)
    session.flush()
    return line


def _find_line(session: Session, header: JournalHeader, line_number: int) -> JournalLine:
    line = session.scalar(select(JournalLine).where(
        JournalLine.header_id == header.id, JournalLine.line_number == line_number))
    if line is None:
        raise _v("REF-NOT-FOUND",
                 f"Ligne {line_number} introuvable dans le journal {header.journal_number}.",
                 "line", 404)
    return line


def update_line(
    session: Session, entity_code: str, number: str, line_number: int, changes: dict
) -> JournalLine:
    """`changes` ne contient que les champs envoyés. Les contrôles portent sur la ligne
    résultante. Sans `dimensions` : conservées si le compte est inchangé, vidées sinon."""
    entity = _entity(session, entity_code)
    header = _find_header(session, entity, number, lock=True)
    _require_draft(header)
    line = _find_line(session, header, line_number)

    current_account = line.main_account.account_number
    raw = {
        "accounting_date": line.accounting_date, "voucher_group": line.voucher_group,
        "account": current_account, "description": line.description,
        "currency": line.transaction_currency.code, "debit": line.debit, "credit": line.credit,
        "reversal_date": line.reversal_date, "proj_id": line.proj_id, "worker": line.worker,
        "quantity": line.quantity,
    }
    # Les montants stockés (Numeric 20,6) sont comparés à la précision de la devise
    # d'origine ; une valeur inchangée est donc normalisée.
    for key in ("debit", "credit", "quantity"):
        if raw[key] is not None:
            raw[key] = raw[key].normalize()
    for key, value in changes.items():
        if key == "dimensions":
            continue
        if value is None and key in ("accounting_date", "account", "currency"):
            raise _v("REF-INVALID", f"{key} : valeur obligatoire.", key)
        raw[key] = value
    if changes.get("dimensions") is not None:
        raw["dimensions"] = changes["dimensions"]
    elif "account" not in changes or (changes["account"] or "").strip() == current_account:
        raw["dimensions"] = _stored_dimensions(session, line.dimension_combination_id)
    else:
        raw["dimensions"] = {}

    try:
        values, (account, currency, combination) = _check_and_clean(
            session, entity, header, raw)
    except (BusinessRuleViolation, BusinessRuleViolations) as exc:
        flat = exc.violations if isinstance(exc, BusinessRuleViolations) else [exc]
        for v in flat:
            v.line_number = line_number
        raise
    line.accounting_date = values.accounting_date
    line.voucher_group = values.voucher_group
    line.main_account_id = account.id
    line.dimension_combination_id = combination.id
    line.description = values.description
    line.transaction_currency_id = currency.id
    line.debit, line.credit = values.debit, values.credit
    line.reversal_date = values.reversal_date
    line.proj_id, line.worker, line.quantity = values.proj_id, values.worker, values.quantity
    session.flush()
    session.refresh(line)
    return line


def delete_line(session: Session, entity_code: str, number: str, line_number: int) -> None:
    entity = _entity(session, entity_code)
    header = _find_header(session, entity, number, lock=True)
    _require_draft(header)
    session.delete(_find_line(session, header, line_number))
    session.flush()


# --- Lecture ----------------------------------------------------------------

def read_dimensions_by_combination(
    session: Session, combination_ids: set[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[str, str | None, str | None]]]:
    """Dimensions (ordre de la structure) de chaque combinaison, provenance recalculée
    (voir `dimensions.read_stored_combinations`)."""
    return combos.read_stored_combinations(session, combination_ids)


def fmt(value: Decimal | None, decimals: int) -> str | None:
    return None if value is None else str(round_amount(value, decimals))


def summarize(lines: list[JournalLine]) -> list[dict]:
    """Totaux par regroupement de pièce et par devise (informatif ; équilibre en T-010)."""
    groups: dict[tuple[str, str], list] = {}
    for ln in lines:
        key = (ln.voucher_group or "", ln.transaction_currency.code)
        entry = groups.setdefault(
            key, [ln.voucher_group, ln.transaction_currency.decimals, Decimal(0), Decimal(0)])
        entry[2] += ln.debit or Decimal(0)
        entry[3] += ln.credit or Decimal(0)
    out = []
    for (_, currency), (group, decimals, debit, credit) in sorted(groups.items()):
        out.append({
            "voucher_group": group, "currency": currency,
            "total_debit": fmt(debit, decimals), "total_credit": fmt(credit, decimals),
            "difference": fmt(debit - credit, decimals)})
    return out
