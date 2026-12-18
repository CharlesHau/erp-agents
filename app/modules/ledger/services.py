import csv
import re
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.foundation import services as foundation
from app.modules.foundation.models import FiscalCalendar
from app.modules.ledger.models import ChartOfAccounts, Ledger, MainAccount, ReportingNature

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
) -> dict[str, dict[str, int]]:
    """Charge natures et comptes depuis les CSV du référentiel, de façon idempotente.

    Les comptes passent par les mêmes contrôles que l'API. Toute erreur interrompt le
    chargement entier (savepoint annulé). Le plan `coa_code` est créé s'il n'existe pas.
    """
    referentiel_dir = Path(referentiel_dir)
    natures_rows = _read_csv(referentiel_dir / "dim_nature_reporting.csv")
    accounts_rows = _read_csv(referentiel_dir / "main_accounts.csv")
    coa_code = _normalize_chart_code(coa_code)
    if not coa_name or not coa_name.strip():
        raise _invalid("Le libellé est obligatoire.", "name")

    nat_sum, acc_sum = _Counter(), _Counter()
    manual_divergences: list[str] = []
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
        session.flush()
    return {
        "reporting_natures": dict(nat_sum),
        "main_accounts": dict(acc_sum),
        # Comptes dont la saisie manuelle paramétrée diffère du référentiel (conservée).
        "manual_entry_divergences": sorted(manual_divergences),
    }
