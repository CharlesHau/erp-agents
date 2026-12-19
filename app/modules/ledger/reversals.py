"""Contre-passation et extourne à date (T-011) : RG-07, RG-17, RG-22 (contrôlée à la validation).

Une pièce validée n'est jamais modifiée : la contre-passation crée un journal miroir (lignes
inversées, brouillon puis POSTED) et une pièce `REVERSAL` liée à l'origine par `reversed_entry_id`.
Les montants comptables sont l'exact opposé de l'origine (même taux, pas de reconversion).
Choix : les dimensions et la saisie manuelle ne sont pas recontrôlées (la pièce reproduit à
l'identique une écriture déjà validée, même si le paramétrage a changé depuis).
Les lignes miroirs ne portent pas de date d'extourne : une contre-passation n'est jamais extournée.
Aucun commit ici : la transaction est celle de l'appelant.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.core.money import round_amount
from app.modules.foundation import services as foundation
from app.modules.foundation.models import LegalEntity
from app.modules.ledger import journals
from app.modules.ledger.models import (
    GeneralJournalAccountEntry,
    GeneralJournalEntry,
    JournalLine,
)
from app.modules.ledger.posting import (
    POSTED,
    PostedEntry,
    PostedLine,
    _check_sequence,
    _flatten,
    _insert_entry,
    _v,
    allocate_voucher_number,
)
from app.modules.ledger.services import _format_number, read_journal_name

REVERSAL = "REVERSAL"
MIRROR_GROUP = "REVERSAL"


@dataclass
class ScheduledReversal:
    voucher: str
    accounting_date: date
    reversal_date: date
    journal_name: str


@dataclass
class ReversalRefusal:
    voucher: str
    reversal_date: date
    violations: list[BusinessRuleViolation]


@dataclass
class ScheduledRunResult:
    up_to: date
    dry_run: bool
    created: list[PostedEntry] = field(default_factory=list)  # provisoires si dry_run
    pending: list[ScheduledReversal] = field(default_factory=list)  # extournes futures (> up_to)
    refused: list[ReversalRefusal] = field(default_factory=list)


# --- Contre-passation -------------------------------------------------------

def _find_entry(session: Session, entity: LegalEntity, voucher: str) -> GeneralJournalEntry:
    entry = session.scalar(select(GeneralJournalEntry).where(
        GeneralJournalEntry.legal_entity_id == entity.id,
        GeneralJournalEntry.voucher == (voucher or "").strip().upper()))
    if entry is None:
        raise BusinessRuleViolation(
            "REF-NOT-FOUND", f"Pièce {voucher} introuvable pour l'entité {entity.code}.",
            "voucher", status_code=404)
    return entry


def reverse_entry(
    session: Session, entity_code: str, voucher: str, *, accounting_date: date | None = None,
    journal_name: str | None = None, text: str | None = None, dry_run: bool = False,
    _planned_offsets: dict | None = None,
) -> PostedEntry:
    """Contre-passe la pièce `voucher`. Toutes les violations sont groupées (RG-10)."""
    entity = foundation.read_legal_entity(session, entity_code)
    origin = _find_entry(session, entity, voucher)
    name = (read_journal_name(session, entity_code, journal_name) if journal_name
            else origin.journal_name)
    seq = name.voucher_sequence
    date_ = accounting_date or origin.accounting_date

    violations: list[BusinessRuleViolation] = []
    if not entity.is_active:  # RG-20
        violations.append(_v("RG-20", f"L'entité {entity.code} est désactivée : "
                             "comptabilisation impossible.", "legal_entity"))
    if not name.is_active:
        violations.append(_v("REF-INVALID", f"Le journal {name.code} est inactif.",
                             "journal_name"))
    if origin.reversed_entry_id is not None or origin.transaction_type == REVERSAL:
        violations.append(_v(
            "RG-07", f"La pièce {origin.voucher} est déjà une contre-passation : elle ne peut "
            "pas être contre-passée (ressaisir la pièce pour revenir à l'état initial).",
            "voucher"))
    else:
        done = session.scalar(select(GeneralJournalEntry.voucher).where(
            GeneralJournalEntry.reversed_entry_id == origin.id))
        if done is not None:
            violations.append(_v(
                "RG-07", f"La pièce {origin.voucher} est déjà contre-passée par {done}.",
                "voucher"))
    if date_ < origin.accounting_date:
        violations.append(_v(
            "REF-INVALID", f"La date de contre-passation ({date_.isoformat()}) ne peut pas être "
            f"antérieure à celle de la pièce ({origin.accounting_date.isoformat()}).",
            "accounting_date"))
    period = None
    try:  # RG-03 / RG-12
        period = foundation.get_open_period(session, entity.code, date_)
    except BusinessRuleViolation as exc:
        violations.append(exc)
    _check_sequence(session, entity, seq, 1, violations)
    journals.raise_violations(violations)

    mirror = _mirror_entry(origin, name, date_, period, text)
    if dry_run:
        offset = 0
        if _planned_offsets is not None:
            offset = _planned_offsets.get(seq.id, 0)
            _planned_offsets[seq.id] = offset + 1
        mirror.voucher = _format_number(seq, seq.next_number + offset)
        mirror.provisional = True
        mirror.reverses = origin.voucher
        return mirror
    return _write(session, entity, origin, name, seq, mirror, date_, text)


def _mirror_entry(origin, name, date_, period, text) -> PostedEntry:
    """Pièce prévue : lignes opposées de l'origine (montants comptables exactement inversés)."""
    acc_decimals = origin.legal_entity.accounting_currency.decimals
    lines = [
        PostedLine(
            line_number=ln.line_number, account=ln.main_account.account_number,
            display_value=ln.combination.display_value, currency=ln.transaction_currency.code,
            transaction_amount=round_amount(-ln.transaction_amount,
                                            ln.transaction_currency.decimals),
            exchange_rate=ln.exchange_rate,
            accounting_amount=round_amount(-ln.accounting_amount, acc_decimals), text=text or ln.text,
            main_account=ln.main_account, currency_obj=ln.transaction_currency)
        for ln in origin.lines]
    return PostedEntry(
        voucher="", provisional=False, voucher_group=MIRROR_GROUP, accounting_date=date_,
        fiscal_year=period.year.name, period_number=period.number, journal_name=name.code,
        journal_number="", transaction_type=REVERSAL, posted_at=None, lines=lines, period=period)


def _write(session, entity, origin, name, seq, mirror: PostedEntry, date_, text) -> PostedEntry:
    now = datetime.now(UTC)
    current = ""
    try:
        with session.begin_nested():
            header = journals.create_journal(
                session, entity.code, name.code, f"Contre-passation de {origin.voucher}")
            for n, (src, ln) in enumerate(zip(origin.lines, mirror.lines), start=1):
                tx = ln.transaction_amount
                jl = JournalLine(
                    header_id=header.id, line_number=n, accounting_date=date_,
                    voucher_group=MIRROR_GROUP, main_account_id=src.main_account_id,
                    dimension_combination_id=src.dimension_combination_id,
                    description=ln.text, transaction_currency_id=src.transaction_currency_id,
                    debit=tx if tx > 0 else None, credit=-tx if tx < 0 else None,
                    proj_id=src.proj_id, worker=src.worker, quantity=src.quantity)
                session.add(jl)
                session.flush()
                ln.journal_line = jl
            current = mirror.voucher = allocate_voucher_number(session, seq)
            mirror.posted_at = now
            mirror.journal_number = header.journal_number
            _insert_entry(session, entity, header, mirror, now, reversed_entry_id=origin.id)
            header.status = POSTED
            header.posted_at = now
            session.flush()
    except IntegrityError as exc:
        detail = str(exc.orig)
        if "reversed_entry" in detail:
            raise BusinessRuleViolation(
                "RG-07", f"La pièce {origin.voucher} est déjà contre-passée.", "voucher") from exc
        if "voucher" in detail:
            raise BusinessRuleViolation(
                "RG-08", f"Le numéro de document {current} existe déjà pour l'entité "
                f"{entity.code} (séquence {seq.code}) : contre-passation annulée.",
                "sequence") from exc
        raise
    mirror.reverses = origin.voucher
    return mirror


# --- Extourne à date --------------------------------------------------------

def _due_rows(session: Session, entity: LegalEntity, up_to: date | None):
    """(pièce, date d'extourne) des pièces non contre-passées ayant une date d'extourne
    (<= up_to si fourni). La date d'extourne est unique par pièce (RG-22)."""
    reversal = func.min(GeneralJournalAccountEntry.reversal_date).label("due_date")
    stmt = (
        select(GeneralJournalEntry, reversal)
        .join(GeneralJournalAccountEntry,
              GeneralJournalAccountEntry.entry_id == GeneralJournalEntry.id)
        .where(
            GeneralJournalEntry.legal_entity_id == entity.id,
            GeneralJournalEntry.reversed_entry_id.is_(None),
            GeneralJournalEntry.transaction_type != REVERSAL,
            GeneralJournalAccountEntry.reversal_date.is_not(None),
            ~GeneralJournalEntry.id.in_(
                select(GeneralJournalEntry.reversed_entry_id).where(
                    GeneralJournalEntry.reversed_entry_id.is_not(None))))
        .group_by(GeneralJournalEntry.id)
        .order_by(reversal, GeneralJournalEntry.voucher))
    if up_to is not None:
        stmt = stmt.having(reversal <= up_to)
    return session.execute(stmt).all()


def _scheduled(entry: GeneralJournalEntry, reversal_date: date) -> ScheduledReversal:
    return ScheduledReversal(entry.voucher, entry.accounting_date, reversal_date,
                             entry.journal_name.code)


def list_scheduled_reversals(
    session: Session, entity_code: str, up_to: date
) -> list[ScheduledReversal]:
    entity = foundation.read_legal_entity(session, entity_code)
    return [_scheduled(e, d) for e, d in _due_rows(session, entity, up_to)]


def run_scheduled_reversals(
    session: Session, entity_code: str, up_to_date: date, *, dry_run: bool = False
) -> ScheduledRunResult:
    """Extourne les pièces dues à `up_to_date`, chacune à sa date d'extourne et de façon
    indépendante (savepoint) : un refus est signalé sans bloquer les autres. Idempotent."""
    entity = foundation.read_legal_entity(session, entity_code)
    result = ScheduledRunResult(up_to=up_to_date, dry_run=dry_run)
    rows = _due_rows(session, entity, None)
    offsets: dict = {}
    for entry, rdate in rows:
        if rdate > up_to_date:
            result.pending.append(_scheduled(entry, rdate))
            continue
        try:
            if dry_run:
                created = reverse_entry(
                    session, entity_code, entry.voucher, accounting_date=rdate, dry_run=True,
                    _planned_offsets=offsets)
            else:
                with session.begin_nested():
                    created = reverse_entry(
                        session, entity_code, entry.voucher, accounting_date=rdate)
            result.created.append(created)
        except (BusinessRuleViolation, BusinessRuleViolations) as exc:
            result.refused.append(ReversalRefusal(entry.voucher, rdate, _flatten(exc)))
    return result

