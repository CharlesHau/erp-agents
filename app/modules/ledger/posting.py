"""Validation des journaux (T-010, ADR-005) : brouillon -> pièces comptables définitives.

Phase 1 : tous les contrôles, sans aucune écriture ; toutes les violations sont collectées
(RG-10). Phase 2 (aucune violation, pas de `dry_run`) : numéros de document, pièces, lignes,
passage du journal à POSTED. Aucun commit ici : la transaction est celle de l'appelant ; seule
l'attribution d'un numéro d'une séquence non continue est validée à part.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.core.money import round_amount
from app.modules.foundation import services as foundation
from app.modules.foundation.models import Currency, FiscalPeriod, LegalEntity
from app.modules.ledger import journals
from app.modules.ledger.models import (
    GeneralJournalAccountEntry,
    GeneralJournalEntry,
    JournalHeader,
    JournalLine,
    JournalName,
    MainAccount,
)
from app.modules.ledger.services import (
    _format_number,
    allocate_number,
    allocate_number_detached,
)

DRAFT = journals.DRAFT
POSTED = journals.POSTED


@dataclass
class PostedLine:
    line_number: int
    account: str
    display_value: str
    currency: str
    transaction_amount: Decimal  # signé : débit +, crédit -
    exchange_rate: Decimal
    accounting_amount: Decimal
    text: str | None
    reversal_date: date | None = None
    # Données d'écriture (non exposées).
    journal_line: JournalLine | None = field(default=None, repr=False)
    main_account: MainAccount | None = field(default=None, repr=False)
    currency_obj: Currency | None = field(default=None, repr=False)


@dataclass
class PostedEntry:
    voucher: str
    provisional: bool
    voucher_group: str | None
    accounting_date: date
    fiscal_year: str
    period_number: int
    journal_name: str
    journal_number: str
    transaction_type: str
    posted_at: datetime | None
    lines: list[PostedLine]
    period: FiscalPeriod | None = field(default=None, repr=False)
    reversed_by: str | None = None  # numéro de la contre-passation de cette pièce (T-011)
    reverses: str | None = None  # numéro de la pièce d'origine, si c'est une contre-passation
    reversal_date: date | None = None  # date d'extourne de la pièce (commune à ses lignes)


@dataclass
class PostingResult:
    journal_number: str
    status: str
    dry_run: bool
    entries: list[PostedEntry]


def _v(
    code: str, message: str, field_: str | None = None, *, line_number: int | None = None,
    voucher_group: str | None = None,
) -> BusinessRuleViolation:
    return BusinessRuleViolation(
        code, message, field_, line_number=line_number, voucher_group=voucher_group)


def _prefixed(
    exc: BusinessRuleViolation, prefix: str, *, line_number: int | None = None,
    voucher_group: str | None = None,
) -> BusinessRuleViolation:
    return BusinessRuleViolation(
        exc.code, f"{prefix}{exc.message}", exc.field, status_code=exc.status_code,
        line_number=line_number if line_number is not None else exc.line_number,
        voucher_group=voucher_group if voucher_group is not None else exc.voucher_group)


def _flatten(exc: Exception) -> list[BusinessRuleViolation]:
    if isinstance(exc, BusinessRuleViolations):
        return list(exc.violations)
    return [exc]  # type: ignore[list-item]


def _line_values(ln: JournalLine) -> journals._LineValues:
    return journals._LineValues(
        accounting_date=ln.accounting_date,
        voucher_group=(ln.voucher_group or "").strip() or None,
        account=ln.main_account.account_number,
        dimensions={},  # rempli par l'appelant
        description=ln.description,
        currency=ln.transaction_currency.code,
        # Les montants stockés (Numeric 20,6) sont normalisés avant le contrôle de précision.
        debit=None if ln.debit is None else ln.debit.normalize(),
        credit=None if ln.credit is None else ln.credit.normalize(),
        reversal_date=ln.reversal_date, proj_id=ln.proj_id, worker=ln.worker,
        quantity=None if ln.quantity is None else ln.quantity.normalize(),
    )


def _fmt_amount(value: Decimal, decimals: int) -> str:
    return str(round_amount(value, decimals))


def post_journal(
    session: Session, entity_code: str, journal_number: str, *, dry_run: bool = False
) -> PostingResult:
    entity = foundation.read_legal_entity(session, entity_code)
    header = journals._find_header(session, entity, journal_number, lock=not dry_run)

    violations: list[BusinessRuleViolation] = []
    # RG-20 : entité active.
    if not entity.is_active:
        violations.append(_v("RG-20", f"L'entité {entity.code} est désactivée : "
                             "comptabilisation impossible.", "legal_entity"))
    if header.status != DRAFT:
        violations.append(_v("REF-INVALID",
                             f"Le journal {header.journal_number} est déjà validé.", "status"))
        journals.raise_violations(violations)
    lines = list(header.lines)
    if not lines:
        violations.append(_v("REF-INVALID",
                             f"Le journal {header.journal_number} ne contient aucune ligne.",
                             "lines"))
        journals.raise_violations(violations)

    prepared = _prepare(session, entity, header, lines, violations)
    seq = header.journal_name.voucher_sequence
    if prepared:
        _check_sequence(session, entity, seq, len(prepared), violations)
    journals.raise_violations(violations)

    # Numéros prévisionnels (également utilisés comme contrôle de format).
    if dry_run:
        for i, entry in enumerate(prepared):
            entry.voucher = _format_number(seq, seq.next_number + i)
            entry.provisional = True
        return PostingResult(header.journal_number, header.status, True, prepared)

    return _write(session, entity, header, seq, prepared)


# --- Phase 1 ----------------------------------------------------------------

def _prepare(
    session: Session, entity: LegalEntity, header: JournalHeader,
    lines: list[JournalLine], violations: list[BusinessRuleViolation],
) -> list[PostedEntry]:
    """Contrôle toutes les lignes et pièces ; renvoie les pièces prévues, triées par
    (date, voucher_group). `violations` reçoit toutes les violations."""
    accounting_currency = entity.accounting_currency
    acc_decimals = accounting_currency.decimals
    transaction_type = header.journal_name.journal_type

    groups: dict[str, list[JournalLine]] = {}
    for ln in lines:
        group = (ln.voucher_group or "").strip()
        if not group:
            violations.append(_v(
                "REF-INVALID",
                f"[ligne {ln.line_number}] voucher_group obligatoire à la validation.",
                "voucher_group", line_number=ln.line_number))
            continue
        groups.setdefault(group, []).append(ln)

    # Recontrôle de chaque ligne comme à la saisie (le paramétrage a pu changer).
    for group, glines in groups.items():
        for ln in glines:
            values = _line_values(ln)
            values.dimensions = journals._stored_dimensions(session, ln.dimension_combination_id)
            errs, _account, _currency = journals.collect_line_errors(
                session, entity, header, values)
            violations.extend(
                _prefixed(e, f"[pièce {group}, ligne {ln.line_number}] ",
                          line_number=ln.line_number, voucher_group=group) for e in errs)

    period_cache: dict[date, FiscalPeriod | None] = {}
    rate_cache: dict[tuple[str, date], Decimal | None] = {}
    entries: list[PostedEntry] = []
    for group, glines in sorted(groups.items(),
                                key=lambda kv: (min(x.accounting_date for x in kv[1]), kv[0])):
        label = f"[pièce {group}] "
        dates = sorted({ln.accounting_date for ln in glines})
        # RG-21.
        if len(dates) > 1:
            violations.append(_v(
                "RG-21", f"{label}une pièce porte une seule date comptable "
                f"(dates trouvées : {', '.join(d.isoformat() for d in dates)}).",
                "accounting_date", voucher_group=group))
        # RG-22 : aucune date d'extourne, ou la même sur toutes les lignes de la pièce.
        reversal_dates = {ln.reversal_date for ln in glines}
        if len(reversal_dates) > 1:
            shown = sorted(d.isoformat() if d else "(vide)" for d in reversal_dates)
            violations.append(_v(
                "RG-22", f"{label}les lignes d'une pièce portent toutes la même date d'extourne "
                f"ou aucune (valeurs trouvées : {', '.join(shown)}).", "reversal_date",
                voucher_group=group))
        # RG-03 / RG-12.
        period = None
        for d in dates:
            if d not in period_cache:
                try:
                    period_cache[d] = foundation.get_open_period(session, entity.code, d)
                except BusinessRuleViolation as exc:
                    period_cache[d] = None
                    violations.append(_prefixed(exc, label, voucher_group=group))
                    continue
            if period is None:
                period = period_cache[d]
        piece_ok = True
        out_lines: list[PostedLine] = []
        for n, ln in enumerate(glines, start=1):
            cur = ln.transaction_currency
            if ln.debit is None and ln.credit is None:
                violations.append(_v(
                    "RG-02", f"{label}ligne {ln.line_number} : ni débit ni crédit.", "debit",
                    line_number=ln.line_number, voucher_group=group))
                piece_ok = False
                continue
            tx = ln.debit if ln.debit is not None else -ln.credit
            tx = tx.normalize()
            key = (cur.code, ln.accounting_date)
            if key not in rate_cache:
                try:
                    rate_cache[key] = foundation.get_rate(
                        session, cur.code, accounting_currency.code, ln.accounting_date)
                except BusinessRuleViolation as exc:
                    rate_cache[key] = None
                    violations.append(_prefixed(exc, label, voucher_group=group))
            rate = rate_cache[key]
            if rate is None:
                piece_ok = False
                continue
            acc_amount = round_amount(tx * rate, acc_decimals)
            if acc_amount == 0:
                violations.append(_v(
                    "RG-05", f"{label}ligne {ln.line_number} : le montant converti est nul "
                    f"après arrondi à {acc_decimals} décimale(s).", "debit",
                    line_number=ln.line_number, voucher_group=group))
                piece_ok = False
                continue
            out_lines.append(PostedLine(
                line_number=n, account=ln.main_account.account_number,
                display_value=ln.combination.display_value, currency=cur.code,
                transaction_amount=round_amount(tx, cur.decimals), exchange_rate=rate,
                accounting_amount=acc_amount, text=ln.description,
                journal_line=ln, main_account=ln.main_account, currency_obj=cur))
        if not piece_ok:
            continue
        _check_balance(label, group, out_lines, acc_decimals, accounting_currency.code, violations)
        if period is not None and len(dates) == 1:
            entries.append(PostedEntry(
                voucher="", provisional=False, voucher_group=group, accounting_date=dates[0],
                fiscal_year=period.year.name, period_number=period.number,
                journal_name=header.journal_name.code, journal_number=header.journal_number,
                transaction_type=transaction_type, posted_at=None, lines=out_lines,
                period=period, reversal_date=next(iter(reversal_dates), None)
                if len(reversal_dates) == 1 else None))
    return entries if not violations else []


def _check_balance(
    label: str, group: str, lines: list[PostedLine], decimals: int, acc_code: str,
    violations: list[BusinessRuleViolation],
) -> None:
    fin = [ln for ln in lines if not ln.main_account.is_statistical]
    stat = [ln for ln in lines if ln.main_account.is_statistical]
    # RG-01 / RG-06 : lignes financières.
    acc_diff = sum((ln.accounting_amount for ln in fin), Decimal(0))
    if acc_diff != 0:
        per_currency: dict[str, Decimal] = {}
        for ln in fin:
            per_currency[ln.currency] = per_currency.get(ln.currency, Decimal(0)) \
                + ln.transaction_amount
        if all(total == 0 for total in per_currency.values()):
            violations.append(_v(
                "RG-06", f"{label}équilibrée en devise de transaction mais déséquilibrée de "
                f"{_fmt_amount(acc_diff, decimals)} {acc_code} après conversion et arrondi.",
                "accounting_amount", voucher_group=group))
        else:
            violations.append(_v(
                "RG-01", f"{label}pièce déséquilibrée : débit - crédit = "
                f"{_fmt_amount(acc_diff, decimals)} {acc_code}.", "accounting_amount", voucher_group=group))
    # RG-18 : lignes statistiques, équilibrées entre elles.
    stat_diff = sum((ln.accounting_amount for ln in stat), Decimal(0))
    if stat_diff != 0:
        violations.append(_v(
            "RG-18", f"{label}les lignes statistiques ne s'équilibrent pas entre elles "
            f"(écart {_fmt_amount(stat_diff, decimals)}).", "accounting_amount",
            voucher_group=group))


def _check_sequence(
    session: Session, entity: LegalEntity, seq, count: int,
    violations: list[BusinessRuleViolation],
) -> None:
    if not seq.is_active:
        violations.append(_v("REF-INVALID", f"La séquence {seq.code} est inactive.", "sequence"))
        return
    try:
        planned = [_format_number(seq, seq.next_number + i) for i in range(count)]
    except BusinessRuleViolation as exc:
        violations.append(exc)
        return
    taken = set(session.scalars(select(GeneralJournalEntry.voucher).where(
        GeneralJournalEntry.legal_entity_id == entity.id,
        GeneralJournalEntry.voucher.in_(planned))))
    for number in sorted(taken):
        violations.append(_v(
            "RG-08", f"Le numéro de document {number} existe déjà pour l'entité {entity.code} "
            f"(séquence {seq.code}).", "sequence"))


# --- Phase 2 ----------------------------------------------------------------

def _write(
    session: Session, entity: LegalEntity, header: JournalHeader, seq,
    prepared: list[PostedEntry],
) -> PostingResult:
    now = datetime.now(UTC)
    current = ""
    try:
        # Savepoint : en cas de collision de numéro, toute l'écriture de phase 2 est annulée.
        with session.begin_nested():
            for entry in prepared:
                current = entry.voucher = allocate_voucher_number(session, seq)
                entry.posted_at = now
                _insert_entry(session, entity, header, entry, now)
            header.status = POSTED
            header.posted_at = now
            session.flush()
    except IntegrityError as exc:
        if "voucher" not in str(exc.orig):
            raise
        raise BusinessRuleViolation(
            "RG-08", f"Le numéro de document {current} existe déjà pour l'entité "
            f"{entity.code} (séquence {seq.code}) : validation annulée, journal inchangé.",
            "sequence") from exc
    return PostingResult(header.journal_number, header.status, False, prepared)


def allocate_voucher_number(session: Session, seq) -> str:
    """Numéro de document : séquence continue (dans la transaction) ou non (session séparée)."""
    return (allocate_number(session, seq.id) if seq.is_continuous
            else allocate_number_detached(session, seq.id))


def _insert_entry(
    session: Session, entity: LegalEntity, header: JournalHeader, entry: PostedEntry,
    now: datetime, reversed_entry_id=None,
) -> GeneralJournalEntry:
    row = GeneralJournalEntry(
        legal_entity_id=entity.id, voucher=entry.voucher,
        accounting_date=entry.accounting_date, fiscal_period_id=entry.period.id,
        journal_header_id=header.id, journal_name_id=header.journal_name_id,
        transaction_type=entry.transaction_type, posted_at=now,
        reversed_entry_id=reversed_entry_id)
    session.add(row)
    session.flush()
    for ln in entry.lines:
        src = ln.journal_line
        session.add(GeneralJournalAccountEntry(
            entry_id=row.id, line_number=ln.line_number, journal_line_id=src.id,
            main_account_id=src.main_account_id,
            dimension_combination_id=src.dimension_combination_id,
            text=ln.text, transaction_currency_id=src.transaction_currency_id,
            transaction_amount=ln.transaction_amount, accounting_amount=ln.accounting_amount,
            exchange_rate=ln.exchange_rate, is_statistical=ln.main_account.is_statistical,
            proj_id=src.proj_id, worker=src.worker, quantity=src.quantity,
            reversal_date=src.reversal_date))
    session.flush()
    return row


# --- Lecture ----------------------------------------------------------------

def _reversed_by_map(session: Session, entries: list[GeneralJournalEntry]) -> dict:
    ids = [e.id for e in entries]
    if not ids:
        return {}
    rows = session.execute(
        select(GeneralJournalEntry.reversed_entry_id, GeneralJournalEntry.voucher)
        .where(GeneralJournalEntry.reversed_entry_id.in_(ids)))
    return {rid: voucher for rid, voucher in rows}


def _entry_view(entry: GeneralJournalEntry, reversed_by: str | None = None) -> PostedEntry:
    acc_decimals = entry.legal_entity.accounting_currency.decimals
    return PostedEntry(
        voucher=entry.voucher, provisional=False, voucher_group=None,
        accounting_date=entry.accounting_date, fiscal_year=entry.fiscal_period.year.name,
        period_number=entry.fiscal_period.number, journal_name=entry.journal_name.code,
        journal_number=entry.journal_header.journal_number,
        transaction_type=entry.transaction_type, posted_at=entry.posted_at,
        reversed_by=reversed_by,
        reverses=None if entry.reversed_entry is None else entry.reversed_entry.voucher,
        lines=[
            PostedLine(
                line_number=ln.line_number, account=ln.main_account.account_number,
                display_value=ln.combination.display_value,
                currency=ln.transaction_currency.code,
                transaction_amount=round_amount(
                    ln.transaction_amount, ln.transaction_currency.decimals),
                exchange_rate=ln.exchange_rate,
                accounting_amount=round_amount(ln.accounting_amount, acc_decimals), text=ln.text,
                reversal_date=ln.reversal_date)
            for ln in entry.lines],
        reversal_date=entry.reversal_date or next(
            (ln.reversal_date for ln in entry.lines if ln.reversal_date), None))


def read_voucher(session: Session, entity_code: str, voucher: str) -> PostedEntry:
    entity = foundation.read_legal_entity(session, entity_code)
    entry = session.scalar(select(GeneralJournalEntry).where(
        GeneralJournalEntry.legal_entity_id == entity.id,
        GeneralJournalEntry.voucher == (voucher or "").strip().upper()))
    if entry is None:
        raise BusinessRuleViolation(
            "REF-NOT-FOUND", f"Pièce {voucher} introuvable pour l'entité {entity.code}.",
            "voucher", status_code=404)
    return _entry_view(entry, _reversed_by_map(session, [entry]).get(entry.id))


def list_entries(
    session: Session, entity_code: str, from_date: date | None = None,
    to_date: date | None = None, journal_name: str | None = None,
    transaction_type: str | None = None, account: str | None = None,
) -> list[PostedEntry]:
    entity = foundation.read_legal_entity(session, entity_code)
    stmt = select(GeneralJournalEntry).where(GeneralJournalEntry.legal_entity_id == entity.id)
    if from_date is not None:
        stmt = stmt.where(GeneralJournalEntry.accounting_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(GeneralJournalEntry.accounting_date <= to_date)
    if journal_name:
        stmt = stmt.join(
            JournalName, JournalName.id == GeneralJournalEntry.journal_name_id
        ).where(JournalName.code == journal_name.strip().upper())
    if transaction_type:
        stmt = stmt.where(
            GeneralJournalEntry.transaction_type == transaction_type.strip().upper())
    if account:
        stmt = stmt.where(GeneralJournalEntry.id.in_(
            select(GeneralJournalAccountEntry.entry_id)
            .join(MainAccount, MainAccount.id == GeneralJournalAccountEntry.main_account_id)
            .where(MainAccount.account_number == account.strip())))
    stmt = stmt.order_by(GeneralJournalEntry.accounting_date, GeneralJournalEntry.voucher)
    found = list(session.scalars(stmt))
    rev = _reversed_by_map(session, found)
    return [_entry_view(e, rev.get(e.id)) for e in found]


def count_entries(session: Session, entity_code: str) -> int:
    entity = foundation.read_legal_entity(session, entity_code)
    return session.scalar(select(func.count()).select_from(GeneralJournalEntry).where(
        GeneralJournalEntry.legal_entity_id == entity.id)) or 0
