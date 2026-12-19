import csv
import re
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.foundation import services as foundation
from app.modules.foundation.models import FiscalCalendar, LegalEntity
from app.modules.ledger.models import (
    AccountDimensionRule,
    ChartOfAccounts,
    DimensionValue,
    DimensionValueLegalEntity,
    FinancialDimension,
    GeneralJournalAccountEntry,
    JournalName,
    Ledger,
    MainAccount,
    NumberSequence,
    ReportingNature,
)

ACCOUNT_TYPES = (
    "ASSET",
    "LIABILITY",
    "ASSET_LIABILITY",
    "EQUITY",
    "EXPENSE",
    "REVENUE",
    "STATISTICAL",
)
_NATURE_REQUIRED = ("EXPENSE", "REVENUE")
_NATURE_FORBIDDEN = ("ASSET", "LIABILITY", "ASSET_LIABILITY", "EQUITY")
_NUMBER_RE = re.compile(r"[0-9]{6}")
_NATURE_CODE_RE = re.compile(r"[A-Z0-9]{1,4}")
_BOOL_FIELDS = (
    "allow_manual_entry",
    "is_control_account",
    "is_bank",
    "is_fixed_asset",
    "requires_reversal_date",
    "must_be_zero_at_closing",
)


def _invalid(message: str, field: str | None = None) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-INVALID", message, field, status_code=422)


def _duplicate(message: str) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-DUPLICATE", message, status_code=409)


def _unknown(message: str, field: str) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-UNKNOWN", message, field, status_code=422)


def _not_found(message: str, field: str) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-NOT-FOUND", message, field, status_code=404)


def _raise(violations: list[BusinessRuleViolation]) -> None:
    """RG-10: report every violation at once."""
    if len(violations) == 1:
        raise violations[0]
    if violations:
        raise BusinessRuleViolations(violations)


# --- Charts of accounts ---------------------------------------------------

def _normalize_chart_code(code: str) -> str:
    value = (code or "").strip().upper()
    if not value or len(value) > 20:
        raise _invalid("Le code du plan de comptes doit comporter 1 à 20 caractères.", "code")
    return value


def _find_chart(session: Session, code: str) -> ChartOfAccounts | None:
    return session.scalar(select(ChartOfAccounts).where(ChartOfAccounts.code == code))


def create_chart_of_accounts(session: Session, code: str, name: str) -> ChartOfAccounts:
    code = _normalize_chart_code(code)
    if not name or not name.strip():
        raise _invalid("Le libellé est obligatoire.", "name")
    dup_msg = f"Le plan de comptes {code} existe déjà."
    if _find_chart(session, code):
        raise _duplicate(dup_msg)
    chart = ChartOfAccounts(code=code, name=name.strip())
    try:
        with session.begin_nested():
            session.add(chart)
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    return chart


def list_charts_of_accounts(session: Session) -> list[ChartOfAccounts]:
    return list(session.scalars(select(ChartOfAccounts).order_by(ChartOfAccounts.code)))


def read_chart_of_accounts(session: Session, code: str) -> ChartOfAccounts:
    chart = _find_chart(session, (code or "").strip().upper())
    if chart is None:
        raise _not_found(f"Plan de comptes {code} introuvable.", "chart_of_accounts")
    return chart


def count_accounts(session: Session, chart: ChartOfAccounts) -> int:
    return session.scalar(
        select(func.count())
        .select_from(MainAccount)
        .where(MainAccount.chart_of_accounts_id == chart.id)
    )


# --- Reporting natures ----------------------------------------------------

def _find_nature(session: Session, code: str) -> ReportingNature | None:
    return session.scalar(select(ReportingNature).where(ReportingNature.code == code))


def list_reporting_natures(session: Session) -> list[ReportingNature]:
    """Top-level natures (headers, and details without header), children loaded."""
    return list(
        session.scalars(
            select(ReportingNature)
            .where(ReportingNature.parent_id.is_(None))
            .order_by(ReportingNature.code)
        )
    )


def read_reporting_nature(session: Session, code: str) -> ReportingNature:
    nature = _find_nature(session, (code or "").strip().upper())
    if nature is None:
        raise _not_found(f"Nature de reporting {code} introuvable.", "code")
    return nature


def list_nature_accounts(
    session: Session, nature: ReportingNature, chart_code: str
) -> list[MainAccount]:
    chart = read_chart_of_accounts(session, chart_code)
    return list(
        session.scalars(
            select(MainAccount)
            .where(
                MainAccount.chart_of_accounts_id == chart.id,
                MainAccount.reporting_nature_id == nature.id,
            )
            .order_by(MainAccount.account_number)
        )
    )


# --- Main accounts --------------------------------------------------------

def check_main_account(
    *,
    account_number: str,
    name: str | None,
    account_type: str,
    nature: ReportingNature | None,
    is_control_account: bool,
    party_group_code: str | None,
    label: str = "",
    nature_unresolved: bool = False,
) -> list[BusinessRuleViolation]:
    """Contrôles d'un compte principal, communs à l'API et au chargement du référentiel.

    `nature` est la nature déjà résolue (None si absente) ; si un code a été fourni mais est
    inconnu (violation REF-UNKNOWN déjà relevée par l'appelant), `nature_unresolved` évite
    d'ajouter une violation de présence redondante. Renvoie toutes les violations, sans s'arrêter à la première.
    """
    out: list[BusinessRuleViolation] = []

    def bad(message: str, field: str) -> None:
        out.append(_invalid(f"{label}{message}", field))

    number_ok = bool(_NUMBER_RE.fullmatch(account_number or ""))
    if not number_ok:
        bad("Le numéro de compte doit comporter exactement 6 chiffres.", "account_number")
    if not name or not name.strip():
        bad("Le libellé est obligatoire.", "name")
    type_ok = account_type in ACCOUNT_TYPES
    if not type_ok:
        bad(f"Type de compte inconnu : {account_type!r}.", "account_type")
    if number_ok and type_ok:
        if account_number[0] == "8" and account_type != "STATISTICAL":
            bad("Un compte de classe 8 doit être de type STATISTICAL.", "account_type")
        elif account_number[0] != "8" and account_type == "STATISTICAL":
            bad("Un compte STATISTICAL doit être de classe 8.", "account_type")
    if type_ok and not nature_unresolved:
        if account_type in _NATURE_REQUIRED and nature is None:
            bad(f"La nature de reporting est obligatoire pour un compte {account_type}.",
                "reporting_nature")
        if account_type in _NATURE_FORBIDDEN and nature is not None:
            bad(f"Un compte {account_type} ne porte pas de nature de reporting.",
                "reporting_nature")
    if nature is not None:
        if nature.is_header:
            bad(f"La nature {nature.code} est un en-tête : choisir une nature de détail.",
                "reporting_nature")
        elif type_ok and account_type == "STATISTICAL" and (
            not nature.excluded_from_financial_statements
        ):
            bad(f"Un compte STATISTICAL ne peut porter qu'une nature exclue des états "
                f"financiers (CTL-10) : {nature.code} ne l'est pas.", "reporting_nature")
        elif type_ok and account_type != "STATISTICAL" and (
            nature.excluded_from_financial_statements
        ):
            bad(f"La nature {nature.code} est réservée aux comptes STATISTICAL (CTL-10).",
                "reporting_nature")
    if party_group_code is not None and not is_control_account:
        bad("Un groupe de tiers n'est permis que sur un compte collectif.", "party_group_code")
    return out


def _find_account(session: Session, chart: ChartOfAccounts, number: str) -> MainAccount | None:
    return session.scalar(
        select(MainAccount).where(
            MainAccount.chart_of_accounts_id == chart.id,
            MainAccount.account_number == (number or "").strip(),
        )
    )


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def create_main_account(
    session: Session,
    chart_code: str,
    account_number: str,
    name: str,
    account_type: str,
    origin: str | None = None,
    reporting_nature: str | None = None,
    allow_manual_entry: bool = True,
    is_control_account: bool = False,
    party_group_code: str | None = None,
    is_bank: bool = False,
    is_fixed_asset: bool = False,
    requires_reversal_date: bool = False,
    must_be_zero_at_closing: bool = False,
    posting_event: str | None = None,
    is_active: bool = True,
    account_class: str | None = None,
    is_statistical: bool | None = None,
) -> MainAccount:
    chart = read_chart_of_accounts(session, chart_code)
    violations: list[BusinessRuleViolation] = []
    if account_class is not None:
        violations.append(
            _invalid("La classe est calculée depuis le numéro de compte : non modifiable.",
                     "account_class")
        )
    if is_statistical is not None:
        violations.append(
            _invalid("L'indicateur statistique est calculé depuis le type : non modifiable.",
                     "is_statistical")
        )
    account_number = (account_number or "").strip()
    account_type = (account_type or "").strip().upper()
    name = (name or "").strip()
    nature_code = _clean(reporting_nature)
    nature = None
    if nature_code is not None:
        nature_code = nature_code.upper()
        nature = _find_nature(session, nature_code)
        if nature is None:
            violations.append(
                _unknown(f"Nature de reporting {nature_code} inconnue.", "reporting_nature")
            )
    party_group_code = _clean(party_group_code)
    if party_group_code is not None and len(party_group_code) > 20:
        violations.append(_invalid("Le groupe de tiers est limité à 20 caractères.",
                                   "party_group_code"))
    posting_event = _clean(posting_event)
    if posting_event is not None and len(posting_event) > 10:
        violations.append(_invalid("L'événement de comptabilisation est limité à 10 caractères.",
                                   "posting_event"))
    violations += check_main_account(
        account_number=account_number,
        name=name,
        account_type=account_type,
        nature=nature,
        is_control_account=is_control_account,
        party_group_code=party_group_code,
        nature_unresolved=nature_code is not None and nature is None,
    )
    _raise(violations)

    dup_msg = f"Le compte {account_number} existe déjà dans le plan {chart.code}."
    if _find_account(session, chart, account_number):
        raise _duplicate(dup_msg)
    account = MainAccount(
        chart_of_accounts_id=chart.id,
        account_number=account_number,
        account_class=account_number[0],
        name=name,
        account_type=account_type,
        origin=_clean(origin),
        reporting_nature_id=nature.id if nature else None,
        allow_manual_entry=allow_manual_entry,
        is_control_account=is_control_account,
        party_group_code=party_group_code,
        is_bank=is_bank,
        is_fixed_asset=is_fixed_asset,
        requires_reversal_date=requires_reversal_date,
        must_be_zero_at_closing=must_be_zero_at_closing,
        is_statistical=account_type == "STATISTICAL",
        posting_event=posting_event,
        is_active=is_active,
    )
    try:
        with session.begin_nested():
            session.add(account)
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    account.chart_of_accounts, account.reporting_nature = chart, nature
    return account


def list_main_accounts(
    session: Session,
    chart_code: str,
    account_class: str | None = None,
    account_type: str | None = None,
    reporting_nature: str | None = None,
    is_active: bool | None = None,
) -> list[MainAccount]:
    chart = read_chart_of_accounts(session, chart_code)
    stmt = select(MainAccount).where(MainAccount.chart_of_accounts_id == chart.id)
    if account_class is not None:
        stmt = stmt.where(MainAccount.account_class == account_class.strip())
    if account_type is not None:
        value = account_type.strip().upper()
        if value not in ACCOUNT_TYPES:
            raise _invalid(f"Type de compte inconnu : {account_type!r}.", "account_type")
        stmt = stmt.where(MainAccount.account_type == value)
    if reporting_nature is not None:
        code = reporting_nature.strip().upper()
        nature = _find_nature(session, code)
        if nature is None:
            raise _unknown(f"Nature de reporting {code} inconnue.", "reporting_nature")
        stmt = stmt.where(MainAccount.reporting_nature_id == nature.id)
    if is_active is not None:
        stmt = stmt.where(MainAccount.is_active == is_active)
    return list(session.scalars(stmt.order_by(MainAccount.account_number)))


def read_main_account(session: Session, chart_code: str, number: str) -> MainAccount:
    chart = read_chart_of_accounts(session, chart_code)
    account = _find_account(session, chart, number)
    if account is None:
        raise _not_found(
            f"Compte {number} introuvable dans le plan {chart.code}.", "account_number"
        )
    return account


def update_main_account(
    session: Session,
    chart_code: str,
    number: str,
    name: str | None = None,
    is_active: bool | None = None,
    allow_manual_entry: bool | None = None,
    other_fields: Iterable[str] = (),
) -> MainAccount:
    """Only name, is_active and allow_manual_entry (account set-up, CTL-07) may change;
    the rest goes through the spec 01 and a reload. Everything is validated before
    anything is modified."""
    account = read_main_account(session, chart_code, number)
    violations = [
        _invalid(f"Le champ {f} n'est pas modifiable.", f) for f in sorted(set(other_fields))
    ]
    new_name = None
    if name is not None:
        new_name = name.strip()
        if not new_name:
            violations.append(_invalid("Le libellé est obligatoire.", "name"))
    _raise(violations)
    if new_name is not None:
        account.name = new_name
    if is_active is not None:
        account.is_active = is_active
    if allow_manual_entry is not None:
        account.allow_manual_entry = allow_manual_entry
    session.flush()
    return account


# --- Ledger (ADR-003) -----------------------------------------------------

def read_ledger(session: Session, entity_code: str) -> Ledger:
    entity = foundation.read_legal_entity(session, entity_code)
    ledger = session.scalar(select(Ledger).where(Ledger.legal_entity_id == entity.id))
    if ledger is None:
        raise _not_found(f"L'entité {entity.code} n'a pas de ledger.", "code")
    return ledger


def create_ledger(
    session: Session, entity_code: str, chart_code: str, calendar_code: str
) -> tuple[Ledger, bool]:
    """Crée le ledger de l'entité ; renvoie (ledger, créé). Idempotent à valeurs identiques,
    immuable sinon (REF-INVALID). La création insère les lignes de statut ON_HOLD de toutes
    les périodes du calendrier, dans la même transaction."""
    entity = foundation.read_legal_entity(session, entity_code)
    chart_code = (chart_code or "").strip().upper()
    calendar_code = (calendar_code or "").strip().upper()
    chart = _find_chart(session, chart_code)
    calendar = session.scalar(select(FiscalCalendar).where(FiscalCalendar.code == calendar_code))
    violations = []
    if chart is None:
        violations.append(_unknown(f"Plan de comptes {chart_code} inconnu.", "chart_of_accounts"))
    if calendar is None:
        violations.append(_unknown(f"Calendrier {calendar_code} inconnu.", "fiscal_calendar"))
    _raise(violations)
    if count_accounts(session, chart) == 0:
        raise _invalid(
            f"Le plan de comptes {chart.code} ne contient aucun compte : le charger avant de "
            "créer un ledger.", "chart_of_accounts")

    def _existing() -> Ledger | None:
        return session.scalar(select(Ledger).where(Ledger.legal_entity_id == entity.id))

    def _same_or_refuse(ledger: Ledger) -> tuple[Ledger, bool]:
        if (ledger.chart_of_accounts_id, ledger.fiscal_calendar_id) == (chart.id, calendar.id):
            return ledger, False
        raise _invalid(
            f"Le ledger de {entity.code} existe déjà avec d'autres valeurs : "
            "plan de comptes et calendrier sont immuables.",
            "chart_of_accounts",
        )

    existing = _existing()
    if existing is not None:
        return _same_or_refuse(existing)
    ledger = Ledger(
        legal_entity_id=entity.id, chart_of_accounts_id=chart.id, fiscal_calendar_id=calendar.id
    )
    try:
        with session.begin_nested():
            session.add(ledger)
            session.flush()
            foundation.create_period_statuses(session, entity.id, calendar.id, "ON_HOLD")
    except IntegrityError:
        # Création concurrente : le ledger de l'autre transaction fait foi.
        concurrent = _existing()
        if concurrent is None:
            raise
        return _same_or_refuse(concurrent)
    ledger.legal_entity, ledger.chart_of_accounts, ledger.fiscal_calendar = (
        entity, chart, calendar,
    )
    return ledger, True


# --- Séquences de numérotation et noms de journaux (T-008, RG-08, RG-09) --

_PREFIX_RE = re.compile(r"[A-Z0-9_-]{0,10}")
JOURNAL_TYPES = ("GENERAL",)
_UNSET = object()


def _code(value: str | None, max_len: int, label: str, field: str = "code") -> str:
    code = (value or "").strip().upper()
    if not code:
        raise _invalid(f"Le code {label} est obligatoire.", field)
    if len(code) > max_len:
        raise _invalid(f"Le code {label} dépasse {max_len} caractères.", field)
    return code


def _check_prefix_padding(prefix: str, padding: int) -> list[BusinessRuleViolation]:
    violations = []
    if not _PREFIX_RE.fullmatch(prefix):
        violations.append(_invalid("Le préfixe doit respecter [A-Z0-9_-]{0,10}.", "prefix"))
    if isinstance(padding, bool) or not isinstance(padding, int) or not 1 <= padding <= 12:
        violations.append(_invalid("Le nombre de chiffres doit être compris entre 1 et 12.", "padding"))
    return violations


def _find_sequence(session: Session, entity: LegalEntity, code: str) -> NumberSequence | None:
    return session.scalar(
        select(NumberSequence).where(
            NumberSequence.legal_entity_id == entity.id, NumberSequence.code == code
        )
    )


def read_number_sequence(
    session: Session, entity_code: str, code: str, lock: bool = False
) -> NumberSequence:
    entity = foundation.read_legal_entity(session, entity_code)
    stmt = select(NumberSequence).where(
        NumberSequence.legal_entity_id == entity.id,
        NumberSequence.code == (code or "").strip().upper(),
    )
    if lock:
        stmt = stmt.with_for_update()
    seq = session.scalar(stmt)
    if seq is None:
        raise _not_found(f"Séquence {code} inconnue pour l'entité {entity.code}.", "seq")
    return seq


def list_number_sequences(session: Session, entity_code: str) -> list[NumberSequence]:
    entity = foundation.read_legal_entity(session, entity_code)
    return list(
        session.scalars(
            select(NumberSequence)
            .where(NumberSequence.legal_entity_id == entity.id)
            .order_by(NumberSequence.code)
        )
    )


def create_number_sequence(
    session: Session,
    entity_code: str,
    code: str,
    name: str,
    prefix: str = "",
    padding: int = 6,
    next_number: int = 1,
    is_active: bool = True,
    is_continuous: bool = True,
) -> NumberSequence:
    entity = foundation.read_legal_entity(session, entity_code)
    violations = []
    try:
        code = _code(code, 20, "de séquence")
    except BusinessRuleViolation as exc:
        violations.append(exc)
    name = (name or "").strip()
    if not name:
        violations.append(_invalid("Le libellé est obligatoire.", "name"))
    prefix = (prefix or "").strip().upper()
    violations += _check_prefix_padding(prefix, padding)
    if isinstance(next_number, bool) or not isinstance(next_number, int) or next_number < 1:
        violations.append(_invalid("Le prochain numéro doit être supérieur ou égal à 1.", "next_number"))
    if not isinstance(is_continuous, bool):
        violations.append(_invalid("is_continuous doit être un booléen.", "is_continuous"))
    _raise(violations)
    if _find_sequence(session, entity, code) is not None:
        raise _duplicate(f"La séquence {code} existe déjà pour l'entité {entity.code}.")
    seq = NumberSequence(
        legal_entity_id=entity.id, code=code, name=name, prefix=prefix, padding=padding,
        next_number=next_number, is_active=is_active, is_continuous=is_continuous,
    )
    try:
        with session.begin_nested():
            session.add(seq)
            session.flush()
    except IntegrityError:
        raise _duplicate(f"La séquence {code} existe déjà pour l'entité {entity.code}.")
    seq.legal_entity = entity
    return seq


def update_number_sequence(
    session: Session,
    entity_code: str,
    code: str,
    name: str | None = None,
    is_active: bool | None = None,
    next_number: int | None = None,
    prefix: str | None = None,
    padding: int | None = None,
    other_fields: Iterable[str] = (),
    is_continuous: bool | None = None,
) -> NumberSequence:
    seq = read_number_sequence(session, entity_code, code, lock=True)
    violations = [
        _invalid(f"Le champ {f} n'est pas modifiable.", f) for f in other_fields
    ]
    if name is not None:
        if not name.strip():
            violations.append(_invalid("Le libellé est obligatoire.", "name"))
        else:
            seq.name = name.strip()
    if next_number is not None:
        if isinstance(next_number, bool) or not isinstance(next_number, int) or next_number < 1:
            violations.append(
                _invalid("Le prochain numéro doit être supérieur ou égal à 1.", "next_number")
            )
        elif next_number < seq.next_number:
            violations.append(
                _invalid(
                    f"Le prochain numéro ne peut pas reculer ({seq.next_number} -> {next_number}).",
                    "next_number",
                )
            )
        else:
            seq.next_number = next_number
    if prefix is not None or padding is not None:
        new_prefix = seq.prefix if prefix is None else prefix.strip().upper()
        new_padding = seq.padding if padding is None else padding
        violations += _check_prefix_padding(new_prefix, new_padding)
        if (new_prefix, new_padding) != (seq.prefix, seq.padding):
            if seq.last_allocated is not None:
                violations.append(
                    _invalid(
                        "Le préfixe et le nombre de chiffres ne sont plus modifiables "
                        "après la première attribution.",
                        "prefix" if prefix is not None else "padding",
                    )
                )
            elif not any(v.field in ("prefix", "padding") for v in violations):
                seq.prefix, seq.padding = new_prefix, new_padding
    if is_continuous is not None:
        if not isinstance(is_continuous, bool):
            violations.append(_invalid("is_continuous doit être un booléen.", "is_continuous"))
        elif is_continuous != seq.is_continuous:
            if seq.last_allocated is not None:
                violations.append(_invalid(
                    "is_continuous n'est plus modifiable après la première attribution.",
                    "is_continuous"))
            else:
                seq.is_continuous = is_continuous
    if is_active is not None:
        seq.is_active = is_active
    _raise(violations)
    session.flush()
    return seq


def _format_number(seq: NumberSequence, number: int) -> str:
    digits = str(number)
    if len(digits) > seq.padding:
        raise _invalid(
            f"Séquence {seq.code} épuisée : le numéro {number} dépasse {seq.padding} chiffres.",
            "next_number",
        )
    return seq.prefix + digits.zfill(seq.padding)


def preview_next_number(session: Session, sequence_id) -> str:
    """Prochain numéro, sans le consommer ni verrouiller."""
    seq = session.get(NumberSequence, sequence_id)
    if seq is None:
        raise _unknown("Séquence inconnue.", "sequence")
    return _format_number(seq, seq.next_number)


def allocate_number(session: Session, sequence_id) -> str:
    """RG-08 : attribue le prochain numéro sous verrou de ligne. Le numéro n'est consommé
    que si la transaction de l'appelant est validée (aucun commit ici)."""
    seq = session.scalar(
        select(NumberSequence)
        .where(NumberSequence.id == sequence_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if seq is None:
        raise _unknown("Séquence inconnue.", "sequence")
    if not seq.is_active:
        raise _invalid(f"La séquence {seq.code} est inactive.", "sequence")
    number = seq.next_number
    result = _format_number(seq, number)
    seq.next_number = number + 1
    seq.last_allocated = number
    session.flush()
    return result


def allocate_number_detached(session: Session, sequence_id) -> str:
    """Séquence non continue (ADR-005) : attribue le numéro dans une session séparée, validée
    aussitôt. Le numéro reste consommé même si la transaction de l'appelant est annulée
    (trou admis). La session séparée est ouverte sur le même moteur que celle de l'appelant ;
    si celle-ci est liée à une connexion déjà en transaction (tests), un savepoint est utilisé."""
    with Session(bind=session.get_bind(), join_transaction_mode="create_savepoint") as own:
        number = allocate_number(own, sequence_id)
        own.commit()
    return number


def _sequence_for_entity(
    session: Session, entity: LegalEntity, code: str | None, field: str
) -> NumberSequence:
    code = (code or "").strip().upper()
    if not code:
        raise _invalid("La séquence est obligatoire.", field)
    seq = _find_sequence(session, entity, code)
    if seq is not None:
        return seq
    other = session.scalar(select(NumberSequence.id).where(NumberSequence.code == code).limit(1))
    if other is not None:
        raise _invalid(
            f"La séquence {code} n'appartient pas à l'entité {entity.code} (RG-09).", field
        )
    raise _unknown(f"Séquence {code} inconnue.", field)


def read_journal_name(session: Session, entity_code: str, code: str) -> JournalName:
    entity = foundation.read_legal_entity(session, entity_code)
    journal = session.scalar(
        select(JournalName).where(
            JournalName.legal_entity_id == entity.id,
            JournalName.code == (code or "").strip().upper(),
        )
    )
    if journal is None:
        raise _not_found(f"Journal {code} inconnu pour l'entité {entity.code}.", "journal")
    return journal


def list_journal_names(
    session: Session, entity_code: str, is_active: bool | None = None
) -> list[JournalName]:
    entity = foundation.read_legal_entity(session, entity_code)
    stmt = select(JournalName).where(JournalName.legal_entity_id == entity.id)
    if is_active is not None:
        stmt = stmt.where(JournalName.is_active == is_active)
    return list(session.scalars(stmt.order_by(JournalName.code)))


def create_journal_name(
    session: Session,
    entity_code: str,
    code: str,
    description: str,
    journal_type: str,
    voucher_sequence: str,
) -> JournalName:
    entity = foundation.read_legal_entity(session, entity_code)
    violations = []
    try:
        code = _code(code, 10, "de journal")
    except BusinessRuleViolation as exc:
        violations.append(exc)
    description = (description or "").strip()
    if not description:
        violations.append(_invalid("La description est obligatoire.", "description"))
    journal_type = (journal_type or "").strip().upper()
    if journal_type not in JOURNAL_TYPES:
        violations.append(_invalid(f"Type de journal {journal_type} inconnu.", "journal_type"))
    seq = None
    try:
        seq = _sequence_for_entity(session, entity, voucher_sequence, "voucher_sequence")
    except BusinessRuleViolation as exc:
        violations.append(exc)
    _raise(violations)
    existing = session.scalar(
        select(JournalName.id).where(
            JournalName.legal_entity_id == entity.id, JournalName.code == code
        )
    )
    if existing is not None:
        raise _duplicate(f"Le journal {code} existe déjà pour l'entité {entity.code}.")
    journal = JournalName(
        legal_entity_id=entity.id, code=code, description=description,
        journal_type=journal_type, voucher_sequence_id=seq.id,
    )
    try:
        with session.begin_nested():
            session.add(journal)
            session.flush()
    except IntegrityError:
        raise _duplicate(f"Le journal {code} existe déjà pour l'entité {entity.code}.")
    journal.legal_entity, journal.voucher_sequence = entity, seq
    return journal


def update_journal_name(
    session: Session,
    entity_code: str,
    code: str,
    description: str | None = None,
    is_active: bool | None = None,
    voucher_sequence: str | None = None,
    other_fields: Iterable[str] = (),
) -> JournalName:
    journal = read_journal_name(session, entity_code, code)
    violations = [_invalid(f"Le champ {f} n'est pas modifiable.", f) for f in other_fields]
    if description is not None:
        if not description.strip():
            violations.append(_invalid("La description est obligatoire.", "description"))
        else:
            journal.description = description.strip()
    seq = None
    if voucher_sequence is not None:
        try:
            seq = _sequence_for_entity(
                session, journal.legal_entity, voucher_sequence, "voucher_sequence"
            )
        except BusinessRuleViolation as exc:
            violations.append(exc)
    _raise(violations)
    if seq is not None:
        journal.voucher_sequence = seq
        journal.voucher_sequence_id = seq.id
    if is_active is not None:
        journal.is_active = is_active
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError:
        raise _invalid("La séquence doit appartenir à la même entité (RG-09).", "voucher_sequence")
    return journal


def set_ledger_journal_sequence(
    session: Session, entity_code: str, journal_sequence: str | None, other_fields: Iterable[str] = ()
) -> Ledger:
    """Seul champ modifiable du ledger : la séquence des numéros de journal (null = retirer)."""
    ledger = read_ledger(session, entity_code)
    violations = [
        _invalid(f"Le champ {f} du ledger est immuable.", f) for f in other_fields
    ]
    seq = None
    if journal_sequence is not None:
        try:
            seq = _sequence_for_entity(
                session, ledger.legal_entity, journal_sequence, "journal_sequence"
            )
        except BusinessRuleViolation as exc:
            violations.append(exc)
    _raise(violations)
    ledger.journal_sequence = seq
    ledger.journal_sequence_id = seq.id if seq is not None else None
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError:
        raise _invalid("La séquence doit appartenir à la même entité (RG-09).", "journal_sequence")
    return ledger


# --- Chargement du référentiel (spec 01) ----------------------------------

def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _cell(row: dict[str, str], key: str) -> str | None:
    value = (row.get(key) or "").strip()
    return value or None


def _csv_bool(row: dict[str, str], key: str, label: str, errors: list) -> bool:
    value = (row.get(key) or "").strip()
    if value == "True":
        return True
    if value in ("False", ""):
        return False
    errors.append(_invalid(f"{label}valeur booléenne invalide pour {key} : {value!r}.", key))
    return False


class _Counter(dict):
    def __init__(self):
        super().__init__(created=0, updated=0, unchanged=0)


def _apply(obj, values: dict, counter: _Counter) -> None:
    changed = {k: v for k, v in values.items() if getattr(obj, k) != v}
    if changed:
        for k, v in changed.items():
            setattr(obj, k, v)
        counter["updated"] += 1
    else:
        counter["unchanged"] += 1


def load_chart_of_accounts(
    session: Session,
    coa_code: str,
    coa_name: str,
    referentiel_dir: Path = Path("data/referentiel"),
    allow_mass_deactivation: bool = False,
) -> dict[str, dict[str, int]]:
    """Charge natures et comptes depuis les CSV du référentiel, de façon idempotente.

    Les comptes passent par les mêmes contrôles que l'API. Toute erreur interrompt le
    chargement entier (savepoint annulé). Le plan `coa_code` est créé s'il n'existe pas.
    Garde-fou : un chargement qui désactiverait plus de 10 % des comptes actifs du plan est
    refusé (REF-INVALID) sauf si `allow_mass_deactivation` est vrai.
    """
    referentiel_dir = Path(referentiel_dir)
    natures_rows = _read_csv(referentiel_dir / "dim_nature_reporting.csv")
    accounts_rows = _read_csv(referentiel_dir / "main_accounts.csv")
    coa_code = _normalize_chart_code(coa_code)
    if not coa_name or not coa_name.strip():
        raise _invalid("Le libellé est obligatoire.", "name")

    nat_sum, acc_sum = _Counter(), _Counter()
    manual_divergences: list[str] = []
    deactivated: list[str] = []
    reappeared_inactive: list[str] = []
    errors: list[BusinessRuleViolation] = []
    with session.begin_nested():
        chart = _find_chart(session, coa_code)
        if chart is None:
            chart = ChartOfAccounts(code=coa_code, name=coa_name.strip())
            session.add(chart)
            session.flush()
        else:
            chart.name = coa_name.strip()

        # Natures : en-têtes d'abord, puis détails.
        natures = {n.code: n for n in session.scalars(select(ReportingNature))}
        parsed = []
        for row in natures_rows:
            code = (row.get("value") or "").strip().upper()
            label = f"[nature {code}] "
            is_header = _csv_bool(row, "is_header", label, errors)
            excluded = _csv_bool(row, "excluded_from_financial_statements", label, errors)
            parent_code = (_cell(row, "parent") or "").upper() or None
            if not _NATURE_CODE_RE.fullmatch(code) or not _cell(row, "name"):
                errors.append(_invalid(f"{label}code ou libellé invalide.", "value"))
                continue
            if is_header and parent_code:
                errors.append(_invalid(f"{label}un en-tête n'a pas de parent.", "parent"))
                continue
            parsed.append((code, _cell(row, "name"), is_header, parent_code, excluded))
        for header_pass in (True, False):
            for code, name, is_header, parent_code, excluded in parsed:
                if is_header != header_pass:
                    continue
                parent = None
                if parent_code:
                    parent = natures.get(parent_code)
                    if parent is None:
                        errors.append(_unknown(
                            f"[nature {code}] parent {parent_code} inconnu.", "parent"))
                        continue
                    if not parent.is_header:
                        errors.append(_invalid(
                            f"[nature {code}] le parent {parent_code} n'est pas un en-tête.",
                            "parent"))
                        continue
                values = dict(
                    name=name,
                    is_header=is_header,
                    parent_id=parent.id if parent else None,
                    excluded_from_financial_statements=excluded,
                )
                obj = natures.get(code)
                if obj is None:
                    obj = ReportingNature(code=code, **values)
                    session.add(obj)
                    session.flush()
                    nat_sum["created"] += 1
                    natures[code] = obj
                else:
                    _apply(obj, values, nat_sum)
        session.flush()

        # Comptes.
        accounts = {
            a.account_number: a
            for a in session.scalars(
                select(MainAccount).where(MainAccount.chart_of_accounts_id == chart.id)
            )
        }
        seen: set[str] = set()
        for row in accounts_rows:
            number = (row.get("account_number") or "").strip()
            label = f"[compte {number}] "
            n_before = len(errors)
            flags = {k: _csv_bool(row, k, label, errors) for k in _BOOL_FIELDS}
            is_statistical = _csv_bool(row, "is_statistical", label, errors)
            account_type = (row.get("account_type") or "").strip()
            nature_code = (_cell(row, "reporting_nature") or "").upper() or None
            nature = None
            if nature_code:
                nature = natures.get(nature_code)
                if nature is None:
                    errors.append(_unknown(
                        f"{label}nature {nature_code} inconnue.", "reporting_nature"))
            party_group = _cell(row, "party_group")
            if number in seen:
                errors.append(_duplicate(f"{label}numéro en double dans le CSV."))
            seen.add(number)
            errors += check_main_account(
                account_number=number,
                name=_cell(row, "name"),
                account_type=account_type,
                nature=nature,
                is_control_account=flags["is_control_account"],
                party_group_code=party_group,
                label=label,
                nature_unresolved=nature_code is not None and nature is None,
            )
            if _NUMBER_RE.fullmatch(number):
                declared_class = (row.get("account_class") or "").strip()
                if declared_class and declared_class != number[0]:
                    errors.append(_invalid(
                        f"{label}classe {declared_class} incohérente avec le numéro.",
                        "account_class"))
                if account_type in ACCOUNT_TYPES and is_statistical != (
                    account_type == "STATISTICAL"
                ):
                    errors.append(_invalid(
                        f"{label}is_statistical incohérent avec le type.", "is_statistical"))
            if len(errors) > n_before or not _NUMBER_RE.fullmatch(number):
                continue
            values = dict(
                name=_cell(row, "name"),
                account_type=account_type,
                origin=_cell(row, "origin"),
                reporting_nature_id=nature.id if nature else None,
                party_group_code=party_group,
                is_statistical=account_type == "STATISTICAL",
                posting_event=_cell(row, "posting_event"),
                **flags,
            )
            obj = accounts.get(number)
            if obj is not None:
                changed = [
                    label_
                    for label_, new, old in (
                        ("type", values["account_type"], obj.account_type),
                        ("nature de reporting", values["reporting_nature_id"],
                         obj.reporting_nature_id),
                    )
                    if new != old
                ]
                if changed and session.scalar(
                    select(GeneralJournalAccountEntry.id)
                    .where(GeneralJournalAccountEntry.main_account_id == obj.id).limit(1)
                ) is not None:
                    errors.append(_invalid(
                        f"{label}changement de {' et de '.join(changed)} refusé : le compte a "
                        "des écritures validées (RG-07).",
                        "account_type" if "type" in changed else "reporting_nature"))
                    continue
            if obj is not None and not obj.is_active:
                # Compte désactivé qui réapparaît dans le CSV : reste inactif (voulu).
                reappeared_inactive.append(number)
            if obj is not None:
                # La saisie manuelle est un paramétrage de l'application (décision du
                # 18/12/2026) : le référentiel ne fournit que la valeur initiale. Un
                # rechargement ne l'écrase pas, il signale l'écart.
                csv_manual = values.pop("allow_manual_entry")
                if obj.allow_manual_entry != csv_manual:
                    manual_divergences.append(number)
            if obj is None:
                session.add(MainAccount(
                    chart_of_accounts_id=chart.id,
                    account_number=number,
                    account_class=number[0],
                    **values,
                ))
                acc_sum["created"] += 1
            else:
                _apply(obj, values, acc_sum)
        if errors:
            raise BusinessRuleViolations(errors)
        # Comptes du plan absents du CSV : désactivés, jamais supprimés (les écritures
        # validées restent lisibles). Seuls les comptes encore actifs sont signalés.
        to_deactivate = [n for n, o in accounts.items() if n not in seen and o.is_active]
        active_total = sum(1 for o in accounts.values() if o.is_active)
        if not allow_mass_deactivation and len(to_deactivate) * 10 > active_total:
            raise _invalid(
                f"Le chargement désactiverait {len(to_deactivate)} comptes sur {active_total} "
                "comptes actifs (plus de 10 %) : refusé. Vérifier le CSV, ou passer outre "
                "explicitement (allow_mass_deactivation).", "main_accounts")
        for number in to_deactivate:
            accounts[number].is_active = False
            deactivated.append(number)
        session.flush()
    return {
        "reporting_natures": dict(nat_sum),
        "main_accounts": dict(acc_sum),
        # Comptes présents en base mais absents du CSV, désactivés par ce chargement.
        "deactivated": sorted(deactivated),
        # Comptes inactifs réapparus dans le CSV : non réactivés.
        "reappeared_inactive": sorted(reappeared_inactive),
        # Comptes dont la saisie manuelle paramétrée diffère du référentiel (conservée).
        "manual_entry_divergences": sorted(manual_divergences),
    }


# --- Dimensions financières (T-006) ----------------------------------------

DIM_NATURE_REPORTING = "NatureReporting"
DIM_TYPE_MISSION = "TypeMission"
DIM_LIGNE_SERVICE = "LigneService"
DIM_INTERCO = "Interco"
DIM_AGENCE = "Agence"
INTERCO_OUTSIDE_GROUP = "999"
RULES = (
    "REQUIRED",
    "OPTIONAL",
    "FORBIDDEN",
    "FIXED",
    "REQUIRED_EXCLUDING",
    "DERIVED",
    "DERIVED_FROM_TYPE_MISSION",
)
_RULES_WITH_VALUE = ("FIXED", "REQUIRED_EXCLUDING", "DERIVED")
# ADR-004 : règles sans valeur par défaut, toujours imposées, modifiables à la création.
_RULES_WITHOUT_DEFAULT = ("FORBIDDEN", "FIXED", "DERIVED", "DERIVED_FROM_TYPE_MISSION")
_NEVER_EDITABLE = ("FIXED", "DERIVED_FROM_TYPE_MISSION")
_NEVER_EDITABLE_OR_RESET = ("FIXED", "DERIVED", "DERIVED_FROM_TYPE_MISSION")
_EDITABLE_AT_CREATION = ("REQUIRED", "OPTIONAL", "REQUIRED_EXCLUDING", "FORBIDDEN")
_VALUE_RE = re.compile(r"[A-Z0-9_]{1,20}")
# Fichier de valeurs -> dimension ; colonnes qui ne vont pas dans `attributes`.
_VALUE_FILES = (
    ("Agence", "dim_agence.csv"),
    (DIM_LIGNE_SERVICE, "dim_ligne_service.csv"),
    (DIM_TYPE_MISSION, "dim_type_mission.csv"),
    ("NatureFlux", "dim_nature_flux.csv"),
    (DIM_INTERCO, "dim_interco.csv"),
)
_NON_ATTRIBUTE_COLUMNS = {"value", "name", "is_default", "derived_service_line", "legal_entity"}


def _find_dimension(session: Session, code: str) -> FinancialDimension | None:
    wanted = (code or "").strip().lower()
    return session.scalar(
        select(FinancialDimension).where(func.lower(FinancialDimension.code) == wanted)
    )


def _read_dimension(session: Session, code: str) -> FinancialDimension:
    dim = _find_dimension(session, code)
    if dim is None:
        raise _not_found(f"Dimension {code} introuvable.", "dimension")
    return dim


def _unknown_dimension(session: Session, code: str, field: str = "dimension",
                       in_url: bool = False):
    dim = _find_dimension(session, code)
    if dim is None and in_url:
        raise _not_found(f"Dimension {code} introuvable.", field)
    if dim is None:
        raise _unknown(f"Dimension {code} inconnue.", field)
    return dim


def _find_value(session: Session, dim: FinancialDimension, value: str) -> DimensionValue | None:
    return session.scalar(
        select(DimensionValue).where(
            DimensionValue.dimension_id == dim.id,
            DimensionValue.value == (value or "").strip().upper(),
        )
    )


def check_type_mission_derivation(
    value: str, derived: DimensionValue | None, derived_dimension_code: str | None = None
) -> list[BusinessRuleViolation]:
    """Un type de mission a une ligne de service dérivée dont le code est le préfixe du sien."""
    out: list[BusinessRuleViolation] = []
    if derived is None:
        return [_invalid(f"[type de mission {value}] une ligne de service dérivée est obligatoire.",
                         "derived_value")]
    if derived_dimension_code is not None and derived_dimension_code != DIM_LIGNE_SERVICE:
        out.append(_invalid(
            f"[type de mission {value}] la valeur dérivée {derived.value} n'est pas une "
            "ligne de service.", "derived_value"))
    elif not value.startswith(derived.value):
        out.append(_invalid(
            f"[type de mission {value}] le code doit commencer par la ligne de service "
            f"dérivée {derived.value}.", "derived_value"))
    return out


def load_financial_dimensions(
    session: Session,
    coa_code: str,
    referentiel_dir: Path = Path("data/referentiel"),
) -> dict:
    """Charge dimensions, valeurs, entités autorisées et règles d'axes, de façon idempotente.

    Atomique (savepoint), contrôles accumulés. Le plan `coa_code` doit être chargé et toutes
    les entités citées doivent exister (REF-UNKNOWN). Les entités autorisées sont un
    paramétrage de l'application : une valeur déjà présente conserve les siennes, les écarts
    avec le CSV sont listés. Les règles d'axes sont réalignées sur le référentiel.
    """
    referentiel_dir = Path(referentiel_dir)
    dim_rows = _read_csv(referentiel_dir / "dimensions.csv")
    value_rows = {dim: _read_csv(referentiel_dir / f) for dim, f in _VALUE_FILES}
    entity_rows = _read_csv(referentiel_dir / "dimension_value_entities.csv")
    rule_rows = _read_csv(referentiel_dir / "account_dimension_rules.csv")
    coa_code = _normalize_chart_code(coa_code)

    dim_sum, val_sum, ent_sum, rule_sum = _Counter(), _Counter(), _Counter(), _Counter()
    divergences: list[str] = []
    errors: list[BusinessRuleViolation] = []
    with session.begin_nested():
        chart = _find_chart(session, coa_code)
        if chart is None:
            raise _unknown(f"Plan de comptes {coa_code} inconnu : le charger d'abord.",
                           "chart_of_accounts")
        accounts = {
            a.account_number: a
            for a in session.scalars(
                select(MainAccount).where(MainAccount.chart_of_accounts_id == chart.id)
            )
        }
        if not accounts:
            raise _unknown(f"Le plan {coa_code} ne contient aucun compte : le charger d'abord.",
                           "chart_of_accounts")
        entities = {e.code: e for e in session.scalars(select(LegalEntity))}

        # 1. Dimensions.
        dims = {d.code: d for d in session.scalars(select(FinancialDimension))}
        for row in dim_rows:
            code = (row.get("code") or "").strip()
            try:
                order = int((row.get("order") or "").strip())
            except ValueError:
                order = 0
            if not code or len(code) > 30 or not _cell(row, "name") or not 1 <= order <= 6:
                errors.append(_invalid(f"[dimension {code}] code, libellé ou ordre invalide.",
                                       "code"))
                continue
            values = dict(name=_cell(row, "name"), display_order=order)
            obj = dims.get(code)
            if obj is None:
                obj = FinancialDimension(code=code, **values)
                session.add(obj)
                dim_sum["created"] += 1
                dims[code] = obj
            else:
                _apply(obj, values, dim_sum)
        session.flush()
        for dim_code in [d for d, _ in _VALUE_FILES] + [DIM_NATURE_REPORTING]:
            if dim_code not in dims:
                errors.append(_unknown(f"Dimension {dim_code} absente de dimensions.csv.",
                                       "dimension"))
        if errors:
            raise BusinessRuleViolations(errors)

        # 2. Valeurs.
        existing = {
            (v.dimension_id, v.value): v for v in session.scalars(select(DimensionValue))
        }
        by_dim: dict[str, dict[str, DimensionValue]] = {c: {} for c in dims}
        for (dim_id, _), v in existing.items():
            code = next(c for c, d in dims.items() if d.id == dim_id)
            by_dim[code][v.value] = v
        created_values: set[tuple[str, str]] = set()
        csv_values: set[tuple[str, str]] = set()

        def upsert_value(dim_code: str, value: str, values: dict) -> DimensionValue:
            obj = by_dim[dim_code].get(value)
            if obj is None:
                obj = DimensionValue(dimension_id=dims[dim_code].id, value=value, **values)
                session.add(obj)
                val_sum["created"] += 1
                by_dim[dim_code][value] = obj
                created_values.add((dim_code, value))
            else:
                _apply(obj, values, val_sum)
            return obj

        for dim_code, _file in _VALUE_FILES:
            seen: set[str] = set()
            defaults = 0
            for row in value_rows[dim_code]:
                value = (row.get("value") or "").strip()
                label = f"[{dim_code} {value}] "
                n_before = len(errors)
                is_default = _csv_bool(row, "is_default", label, errors)
                defaults += is_default
                if not _VALUE_RE.fullmatch(value) or not _cell(row, "name"):
                    errors.append(_invalid(f"{label}code ou libellé invalide.", "value"))
                if value in seen:
                    errors.append(_duplicate(f"{label}valeur en double dans le CSV."))
                seen.add(value)
                csv_values.add((dim_code, value))
                if dim_code == DIM_INTERCO and value != INTERCO_OUTSIDE_GROUP and (
                    value not in entities
                ):
                    errors.append(_unknown(
                        f"{label}ne correspond à aucune entité juridique.", "value"))
                derived_code = _cell(row, "derived_service_line")
                if dim_code == DIM_TYPE_MISSION and derived_code is None:
                    errors.append(_invalid(
                        f"{label}ligne de service dérivée obligatoire.", "derived_value"))
                if len(errors) > n_before:
                    continue
                derived_id = None
                if derived_code:
                    derived = by_dim[DIM_LIGNE_SERVICE].get(derived_code)
                    if derived is None:
                        errors.append(_unknown(f"{label}ligne de service {derived_code} inconnue.",
                                               "derived_value"))
                        continue
                    n_derived = len(errors)
                    errors += check_type_mission_derivation(value, derived)
                    if len(errors) > n_derived:
                        continue
                    derived_id = derived.id
                attributes = {
                    k: v.strip() for k, v in row.items()
                    if k and k not in _NON_ATTRIBUTE_COLUMNS and v and v.strip()
                }
                obj = upsert_value(dim_code, value, dict(
                    name=_cell(row, "name"), is_default=is_default, attributes=attributes,
                    derived_value_id=derived_id,
                ))
            if defaults > 1:
                errors.append(_invalid(
                    f"La dimension {dim_code} a plusieurs valeurs par défaut.", "is_default"))
            session.flush()

        # Natures de reporting : synchronisées depuis reporting_nature.
        for nature in session.scalars(select(ReportingNature).order_by(ReportingNature.code)):
            upsert_value(DIM_NATURE_REPORTING, nature.code,
                         dict(name=nature.name, is_header=nature.is_header))
        session.flush()

        # 3. Entités autorisées.
        wanted: dict[tuple[str, str], set[str]] = {}
        for row in entity_rows:
            dim_code = (row.get("dimension") or "").strip()
            value = (row.get("value") or "").strip()
            entity_code = (row.get("legal_entity") or "").strip()
            label = f"[autorisation {dim_code}/{value}/{entity_code}] "
            if value not in by_dim.get(dim_code, {}):
                if (dim_code, value) not in csv_values:  # sinon déjà signalée plus haut
                    errors.append(_unknown(f"{label}valeur inconnue.", "value"))
                continue
            if entity_code not in entities:
                errors.append(_unknown(f"{label}entité {entity_code} inexistante.",
                                       "legal_entity"))
                continue
            wanted.setdefault((dim_code, value), set()).add(entity_code)
        for row in value_rows[DIM_AGENCE]:
            value = (row.get("value") or "").strip()
            home = (row.get("legal_entity") or "").strip()
            if value and home in entities and home not in wanted.get((DIM_AGENCE, value), set()):
                errors.append(_invalid(
                    f"[agence {value}] l'entité de rattachement {home or '(vide)'} de "
                    "dim_agence.csv ne figure pas dans ses autorisations de "
                    "dimension_value_entities.csv.", "legal_entity"))
        current: dict[object, set[str]] = {}
        for link in session.scalars(select(DimensionValueLegalEntity)):
            current.setdefault(link.dimension_value_id, set()).add(link.legal_entity_id)
        code_by_entity_id = {e.id: c for c, e in entities.items()}
        for dim_code, values in by_dim.items():
            for value, obj in values.items():
                csv_set = wanted.get((dim_code, value), set())
                if (dim_code, value) in created_values:
                    for entity_code in sorted(csv_set):
                        session.add(DimensionValueLegalEntity(
                            dimension_value_id=obj.id,
                            legal_entity_id=entities[entity_code].id))
                        ent_sum["created"] += 1
                    continue
                db_set = {code_by_entity_id[i] for i in current.get(obj.id, set())
                          if i in code_by_entity_id}
                ent_sum["unchanged"] += len(db_set)
                if db_set != csv_set:
                    divergences.append(f"{dim_code}/{value}")

        # 4. Règles d'axes.
        existing_rules = {
            (r.main_account_id, r.dimension_id): r
            for r in session.scalars(
                select(AccountDimensionRule).where(
                    AccountDimensionRule.main_account_id.in_([a.id for a in accounts.values()])
                )
            )
        }
        parsed: dict[tuple[str, str], tuple[str, DimensionValue | None]] = {}
        for row in rule_rows:
            number = (row.get("account_number") or "").strip()
            dim_code = (row.get("dimension") or "").strip()
            rule = (row.get("rule") or "").strip()
            value_code = _cell(row, "value")
            label = f"[règle {number}/{dim_code}] "
            account = accounts.get(number)
            if account is None:
                errors.append(_unknown(f"{label}compte absent du plan {coa_code}.",
                                       "account_number"))
                continue
            if dim_code not in dims:
                errors.append(_unknown(f"{label}dimension inconnue.", "dimension"))
                continue
            if rule not in RULES:
                errors.append(_invalid(f"{label}règle inconnue : {rule!r}.", "rule"))
                continue
            if (number, dim_code) in parsed:
                errors.append(_duplicate(f"{label}règle en double dans le CSV."))
                continue
            value_obj = None
            if rule in _RULES_WITH_VALUE:
                value_obj = by_dim[dim_code].get(value_code or "")
                if value_obj is None:
                    errors.append(_unknown(
                        f"{label}valeur {value_code!r} absente de la dimension {dim_code}.",
                        "value"))
                    continue
            elif value_code:
                errors.append(_invalid(f"{label}la règle {rule} n'admet pas de valeur.", "value"))
                continue
            parsed[(number, dim_code)] = (rule, value_obj)
        listed = {
            ((r.get("account_number") or "").strip(), (r.get("dimension") or "").strip())
            for r in rule_rows
        }  # lignes présentes (une ligne invalide est déjà signalée)
        for number, account in accounts.items():
            label_acc = f"[compte {number}] "
            rules_of = {d: parsed.get((number, d)) for d in dims}
            missing = [d for d, r in rules_of.items() if r is None and (number, d) not in listed]
            if missing:
                errors.append(_invalid(
                    f"{label_acc}règle manquante pour : {', '.join(missing)}.", "rule"))
            nature_code = account.reporting_nature.code if account.reporting_nature else None
            for dim_code, r in rules_of.items():
                if r is None:
                    continue
                rule, value_obj = r
                label = f"[règle {number}/{dim_code}] "
                if rule == "DERIVED":
                    if dim_code != DIM_NATURE_REPORTING:
                        errors.append(_invalid(
                            f"{label}DERIVED n'est permis que sur {DIM_NATURE_REPORTING}.",
                            "rule"))
                    elif value_obj.value != nature_code:
                        errors.append(_invalid(
                            f"{label}la valeur dérivée doit être la nature du compte "
                            f"({nature_code}), pas {value_obj.value}.", "value"))
                if dim_code == DIM_NATURE_REPORTING and nature_code is None and (
                    rule != "FORBIDDEN"
                ):
                    errors.append(_invalid(
                        f"{label}un compte sans nature de reporting doit être FORBIDDEN.",
                        "rule"))
                if dim_code == DIM_NATURE_REPORTING and nature_code is not None and not (
                    rule == "DERIVED" and value_obj is not None and value_obj.value == nature_code
                ):
                    errors.append(_invalid(
                        f"[compte {number}] la nature {nature_code} doit être dérivée du compte "
                        f"(règle DERIVED de valeur {nature_code}) : RG-14.", "rule"))
                if rule == "DERIVED_FROM_TYPE_MISSION":
                    tm = rules_of.get(DIM_TYPE_MISSION)
                    if dim_code != DIM_LIGNE_SERVICE:
                        errors.append(_invalid(
                            f"{label}DERIVED_FROM_TYPE_MISSION n'est permis que sur "
                            f"{DIM_LIGNE_SERVICE}.", "rule"))
                    elif tm is None or tm[0] != "REQUIRED":
                        errors.append(_invalid(
                            f"{label}exige la règle {DIM_TYPE_MISSION} REQUIRED sur le même "
                            "compte.", "rule"))
        # Paramétrage de l'application (ADR-004) : défaut et modifiabilité conservés au
        # rechargement ; on contrôle leur compatibilité avec la règle chargée.
        plan: list[tuple] = []
        for (number, dim_code), (rule, value_obj) in parsed.items():
            account, dim = accounts[number], dims[dim_code]
            obj = existing_rules.get((account.id, dim.id))
            default_id, editable = None, rule in _EDITABLE_AT_CREATION
            if obj is not None:
                default_id, editable = obj.default_value_id, obj.is_editable
                prefix = f"[compte {number} / {dim_code}] "
                if default_id is not None:
                    if rule in _RULES_WITHOUT_DEFAULT:
                        errors.append(_invalid(
                            f"{prefix}la règle {rule} n'admet pas de valeur par défaut "
                            f"({obj.default_value.value} est paramétrée).", "rule"))
                    elif rule == "REQUIRED_EXCLUDING" and default_id == value_obj.id:
                        errors.append(_invalid(
                            f"{prefix}la valeur par défaut {obj.default_value.value} est la "
                            "valeur exclue par la nouvelle règle.", "rule"))
                if obj.rule != rule and rule in _NEVER_EDITABLE_OR_RESET:
                    editable = False
                if rule in _NEVER_EDITABLE:
                    editable = False
            plan.append((account, dim, rule, value_obj, default_id, editable, obj))
        if errors:
            raise BusinessRuleViolations(errors)
        for account, dim, rule, value_obj, default_id, editable, obj in plan:
            values = dict(rule=rule, value_id=value_obj.id if value_obj else None,
                          default_value_id=default_id, is_editable=editable)
            if obj is None:
                session.add(AccountDimensionRule(
                    main_account_id=account.id, dimension_id=dim.id, **values))
                rule_sum["created"] += 1
            else:
                _apply(obj, values, rule_sum)
        session.flush()
    return {
        "financial_dimensions": dict(dim_sum),
        "dimension_values": dict(val_sum),
        "entity_authorizations": dict(ent_sum),
        "account_dimension_rules": dict(rule_sum),
        # Valeurs dont les entités autorisées (paramétrage conservé) diffèrent du référentiel.
        "entity_authorization_divergences": sorted(divergences),
    }


# --- Consultation et gestion des valeurs (T-006) ---------------------------

def list_dimensions(session: Session) -> list[tuple[FinancialDimension, int]]:
    """Les dimensions dans l'ordre de la structure, avec leur nombre de valeurs."""
    rows = session.execute(
        select(FinancialDimension, func.count(DimensionValue.id))
        .outerjoin(DimensionValue, DimensionValue.dimension_id == FinancialDimension.id)
        .group_by(FinancialDimension.id)
        .order_by(FinancialDimension.display_order)
    )
    return [(d, n) for d, n in rows]


def _legal_entity_codes(session: Session, value: DimensionValue) -> list[str]:
    return sorted(session.scalars(
        select(LegalEntity.code)
        .join(DimensionValueLegalEntity, DimensionValueLegalEntity.legal_entity_id == LegalEntity.id)
        .where(DimensionValueLegalEntity.dimension_value_id == value.id)
    ))


def list_dimension_values(
    session: Session,
    dimension_code: str,
    is_active: bool | None = None,
    legal_entity: str | None = None,
) -> list[DimensionValue]:
    dim = _read_dimension(session, dimension_code)
    stmt = select(DimensionValue).where(DimensionValue.dimension_id == dim.id)
    if is_active is not None:
        stmt = stmt.where(DimensionValue.is_active == is_active)
    if legal_entity is not None:
        entity = _entity_or_unknown(session, legal_entity)
        restricted = select(DimensionValueLegalEntity.dimension_value_id)
        allowed = select(DimensionValueLegalEntity.dimension_value_id).where(
            DimensionValueLegalEntity.legal_entity_id == entity.id
        )
        stmt = stmt.where(DimensionValue.id.not_in(restricted) | DimensionValue.id.in_(allowed))
    return list(session.scalars(stmt.order_by(DimensionValue.value)))


def read_dimension_value(session: Session, dimension_code: str, value: str) -> DimensionValue:
    dim = _read_dimension(session, dimension_code)
    obj = _find_value(session, dim, value)
    if obj is None:
        raise _not_found(f"Valeur {value} introuvable dans la dimension {dim.code}.", "value")
    return obj


def create_dimension_value(
    session: Session,
    dimension_code: str,
    value: str,
    name: str,
    attributes: dict | None = None,
    derived_value: str | None = None,
    legal_entities: Iterable[str] | None = None,
) -> DimensionValue:
    """Crée une valeur et ses entités autorisées dans la même transaction. Pour Agence et
    Interco, les entités sont obligatoires (RG-13 fail-closed) ; ailleurs, absentes = toutes."""
    dim = _read_dimension(session, dimension_code)
    value = (value or "").strip().upper()
    name = (name or "").strip()
    violations: list[BusinessRuleViolation] = []
    if dim.code == DIM_NATURE_REPORTING:
        violations.append(_invalid(
            "Les valeurs NatureReporting viennent de la table des natures de reporting : "
            "non créables ici.", "dimension"))
    if not _VALUE_RE.fullmatch(value):
        violations.append(_invalid(
            "Le code valeur doit comporter 1 à 20 caractères (A-Z, 0-9, _).", "value"))
    if dim.code == DIM_INTERCO and _VALUE_RE.fullmatch(value) and (
        value != INTERCO_OUTSIDE_GROUP
        and session.scalar(select(LegalEntity.id).where(LegalEntity.code == value)) is None
    ):
        violations.append(_unknown(
            f"Le code Interco {value} ne correspond à aucune entité juridique.", "value"))
    if not name:
        violations.append(_invalid("Le libellé est obligatoire.", "name"))
    codes = {(c or "").strip().upper() for c in (legal_entities or [])}
    entity_objs: dict[str, LegalEntity] = {}
    if legal_entities is None or not codes:
        if dim.code in (DIM_AGENCE, DIM_INTERCO):
            violations.append(_invalid(
                f"Une valeur {dim.code} doit être restreinte à au moins une entité "
                "juridique dès sa création.", "legal_entities"))
    if codes:
        entity_objs = {e.code: e for e in session.scalars(
            select(LegalEntity).where(LegalEntity.code.in_(codes)))}
        violations += [_unknown(f"Entité juridique {c} inconnue.", "legal_entities")
                       for c in sorted(codes - set(entity_objs))]
    derived = None
    derived_code = _clean(derived_value)
    if dim.code == DIM_TYPE_MISSION:
        if derived_code is None:
            violations.append(_invalid(
                "La ligne de service dérivée est obligatoire pour un type de mission.",
                "derived_value"))
        else:
            ls_dim = _find_dimension(session, DIM_LIGNE_SERVICE)
            derived = _find_value(session, ls_dim, derived_code) if ls_dim else None
            if derived is None:
                violations.append(_unknown(
                    f"Ligne de service {derived_code} inconnue.", "derived_value"))
            elif _VALUE_RE.fullmatch(value):
                violations += check_type_mission_derivation(value, derived)
    elif derived_code is not None:
        violations.append(_invalid(
            "La valeur dérivée n'est permise que pour un type de mission.", "derived_value"))
    _raise(violations)
    dup_msg = f"La valeur {value} existe déjà dans la dimension {dim.code}."
    if _find_value(session, dim, value):
        raise _duplicate(dup_msg)
    obj = DimensionValue(
        dimension_id=dim.id,
        value=value,
        name=name,
        derived_value_id=derived.id if derived else None,
        attributes=dict(attributes or {}),
    )
    try:
        with session.begin_nested():
            session.add(obj)
            session.flush()
            for code in sorted(codes):
                session.add(DimensionValueLegalEntity(
                    dimension_value_id=obj.id, legal_entity_id=entity_objs[code].id))
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    session.expire(obj, ["legal_entities"])
    obj.dimension, obj.derived_value = dim, derived
    return obj


def _deactivation_blockers(session: Session, obj: DimensionValue) -> list[BusinessRuleViolation]:
    """Raisons pour lesquelles la valeur est indispensable au paramétrage (R4)."""
    reasons: list[str] = []
    if obj.is_default:
        reasons.append("c'est la valeur par défaut de sa dimension")
    n_rules = session.scalar(
        select(func.count()).select_from(AccountDimensionRule)
        .join(MainAccount, MainAccount.id == AccountDimensionRule.main_account_id)
        .where(AccountDimensionRule.value_id == obj.id, MainAccount.is_active.is_(True),
               AccountDimensionRule.rule.in_(_RULES_WITH_VALUE))
    )
    if n_rules:
        reasons.append(f"elle est la cible d'une règle d'axe de {n_rules} compte(s) actif(s)")
    n_defaults = session.scalar(
        select(func.count()).select_from(AccountDimensionRule)
        .join(MainAccount, MainAccount.id == AccountDimensionRule.main_account_id)
        .where(AccountDimensionRule.default_value_id == obj.id,
               MainAccount.is_active.is_(True))
    )
    if n_defaults:
        reasons.append(
            f"elle est la valeur par défaut d'une règle d'axe de {n_defaults} compte(s) actif(s)")
    n_derived = session.scalar(
        select(func.count()).select_from(DimensionValue)
        .where(DimensionValue.derived_value_id == obj.id, DimensionValue.is_active.is_(True))
    )
    if n_derived:
        reasons.append(f"elle est la valeur dérivée de {n_derived} valeur(s) active(s)")
    if not reasons:
        return []
    return [_invalid(f"La valeur {obj.value} ne peut pas être désactivée : "
                     + " ; ".join(reasons) + ".", "is_active")]


def update_dimension_value(
    session: Session,
    dimension_code: str,
    value: str,
    name: str | None = None,
    is_active: bool | None = None,
    attributes: dict | None = None,
    other_fields: Iterable[str] = (),
) -> DimensionValue:
    obj = read_dimension_value(session, dimension_code, value)
    violations = [
        _invalid(f"Le champ {f} n'est pas modifiable.", f) for f in sorted(set(other_fields))
    ]
    new_name = None
    if name is not None:
        new_name = name.strip()
        if not new_name:
            violations.append(_invalid("Le libellé est obligatoire.", "name"))
    if obj.dimension.code == DIM_NATURE_REPORTING:
        violations.append(_invalid(
            "Les valeurs NatureReporting sont gérées par les natures de reporting : "
            "non modifiables ici.", "dimension"))
    if is_active is False and obj.is_active:
        violations += _deactivation_blockers(session, obj)
    _raise(violations)
    if new_name is not None:
        obj.name = new_name
    if is_active is not None:
        obj.is_active = is_active
    if attributes is not None:
        obj.attributes = dict(attributes)
    session.flush()
    return obj


def _entity_or_unknown(session: Session, code: str) -> LegalEntity:
    entity = session.scalar(
        select(LegalEntity).where(LegalEntity.code == (code or "").strip().upper())
    )
    if entity is None:
        raise _unknown(f"Entité juridique {code} inconnue.", "legal_entity")
    return entity


def set_value_legal_entities(
    session: Session, dimension_code: str, value: str, entity_codes: Iterable[str]
) -> DimensionValue:
    """Remplace l'ensemble des entités autorisées (liste vide = toutes). Rien n'est modifié
    si une entité est inconnue."""
    obj = read_dimension_value(session, dimension_code, value)
    codes = {(c or "").strip().upper() for c in entity_codes}
    found = {e.code: e for e in session.scalars(select(LegalEntity).where(LegalEntity.code.in_(codes)))}
    _raise([_unknown(f"Entité juridique {c} inconnue.", "legal_entities")
            for c in sorted(codes - set(found))])
    with session.begin_nested():
        session.execute(delete(DimensionValueLegalEntity).where(
            DimensionValueLegalEntity.dimension_value_id == obj.id))
        for code in sorted(codes):
            session.add(DimensionValueLegalEntity(
                dimension_value_id=obj.id, legal_entity_id=found[code].id))
    session.expire(obj, ["legal_entities"])
    return obj


def get_account_rules(
    session: Session, chart_code: str, account_number: str, in_url: bool = False
) -> dict[str, AccountDimensionRule]:
    """Les règles d'axes du compte, par code de dimension, dans l'ordre de la structure.
    `in_url` : plan et compte adressés par une URL -> REF-NOT-FOUND (404, ADR-001) ;
    sinon REF-UNKNOWN (422, appel interne)."""
    if in_url:
        account = read_main_account(session, chart_code, account_number)
        chart = account.chart_of_accounts
    else:
        chart = _find_chart(session, (chart_code or "").strip().upper())
        if chart is None:
            raise _unknown(f"Plan de comptes {chart_code} inconnu.", "chart_of_accounts")
        account = _find_account(session, chart, account_number)
    if account is None:
        raise _unknown(f"Compte {account_number} inconnu dans le plan {chart.code}.",
                       "account_number")
    rules = session.scalars(
        select(AccountDimensionRule)
        .join(FinancialDimension, FinancialDimension.id == AccountDimensionRule.dimension_id)
        .where(AccountDimensionRule.main_account_id == account.id)
        .order_by(FinancialDimension.display_order)
    )
    return {r.dimension.code: r for r in rules}


_UNSET = object()


def update_dimension_rule(
    session: Session,
    chart_code: str,
    account_number: str,
    dimension_code: str,
    default_value: object = _UNSET,
    is_editable: bool | None = None,
    other_fields: Iterable[str] = (),
    in_url: bool = False,
) -> AccountDimensionRule:
    """Paramètre la valeur par défaut et/ou le caractère modifiable d'une règle d'axe
    (ADR-004). `default_value` : code, ou None pour retirer ; `_UNSET` = inchangé. Toutes les
    violations sont renvoyées ensemble ; rien n'est modifié si l'une d'elles est levée."""
    rules = get_account_rules(session, chart_code, account_number, in_url=in_url)
    dim = _unknown_dimension(session, dimension_code, in_url=in_url)
    obj = rules.get(dim.code)
    if obj is None:
        raise (_not_found if in_url else _unknown)(
            f"Aucune règle pour le compte {account_number} / {dim.code}.", "dimension")
    violations = [
        _invalid(f"Le champ {f} n'est pas modifiable.", f) for f in sorted(set(other_fields))
    ]
    if default_value is _UNSET and is_editable is None and not violations:
        raise _invalid("Aucun champ à modifier (default_value ou is_editable attendu).")
    new_default = obj.default_value
    set_default = default_value is not _UNSET
    if set_default:
        if default_value is None:
            new_default = None
        else:
            code = str(default_value).strip().upper()
            new_default = _find_value(session, dim, code)
            if new_default is None:
                violations.append(_unknown(
                    f"Valeur {default_value} inconnue dans la dimension {dim.code}.",
                    "default_value"))
                new_default = obj.default_value
                set_default = False
            else:
                if obj.rule in _RULES_WITHOUT_DEFAULT:
                    violations.append(_invalid(
                        f"La règle {obj.rule} n'admet pas de valeur par défaut.",
                        "default_value"))
                if not new_default.is_active:
                    violations.append(_invalid(
                        f"La valeur {new_default.value} est inactive.", "default_value"))
                if new_default.is_header:
                    violations.append(_invalid(
                        f"La valeur {new_default.value} est une valeur d'en-tête.",
                        "default_value"))
                if obj.rule == "REQUIRED_EXCLUDING" and obj.value_id == new_default.id:
                    violations.append(_invalid(
                        f"La valeur {new_default.value} est la valeur exclue par la règle.",
                        "default_value"))
    if is_editable is not None and is_editable and obj.rule in _NEVER_EDITABLE:
        violations.append(_invalid(
            f"La règle {obj.rule} est toujours imposée : is_editable ne peut pas être vrai.",
            "is_editable"))
    if is_editable and obj.rule == "FORBIDDEN":
        violations.append(_invalid(
            "La règle FORBIDDEN n'a pas de saisie possible : is_editable est sans objet.",
            "is_editable"))
    _raise(violations)
    if set_default:
        obj.default_value = new_default
    if is_editable is not None:
        obj.is_editable = is_editable
    session.flush()
    return obj


def list_chart_rules(
    session: Session,
    chart_code: str,
    dimension: str | None = None,
    rule: str | None = None,
) -> list[AccountDimensionRule]:
    chart = read_chart_of_accounts(session, chart_code)
    stmt = (
        select(AccountDimensionRule)
        .join(MainAccount, MainAccount.id == AccountDimensionRule.main_account_id)
        .join(FinancialDimension, FinancialDimension.id == AccountDimensionRule.dimension_id)
        .where(MainAccount.chart_of_accounts_id == chart.id)
    )
    if dimension is not None:
        stmt = stmt.where(FinancialDimension.id == _unknown_dimension(session, dimension).id)
    if rule is not None:
        wanted = rule.strip().upper()
        if wanted not in RULES:
            raise _invalid(f"Règle inconnue : {rule!r}.", "rule")
        stmt = stmt.where(AccountDimensionRule.rule == wanted)
    return list(session.scalars(
        stmt.order_by(MainAccount.account_number, FinancialDimension.display_order)
    ))


def is_value_allowed_for_entity(
    session: Session, dimension_code: str, value: str, entity_code: str
) -> bool:
    """Vrai si la valeur est utilisable par l'entité (aucune autorisation = toutes)."""
    dim = _unknown_dimension(session, dimension_code)
    obj = _find_value(session, dim, value)
    if obj is None:
        raise _unknown(f"Valeur {value} inconnue dans la dimension {dim.code}.", "value")
    entity = _entity_or_unknown(session, entity_code)
    links = set(session.scalars(
        select(DimensionValueLegalEntity.legal_entity_id).where(
            DimensionValueLegalEntity.dimension_value_id == obj.id)
    ))
    return not links or entity.id in links
