"""Moteur de combinaisons de dimensions (T-007) : RG-11, RG-13 à RG-16, RG-04 (compte actif).

`resolve_combination` est le seul point d'entrée pour obtenir une combinaison validée.
Toutes les données nécessaires sont chargées en un nombre constant de requêtes (pas de
requête par dimension), car T-009 / T-010 appellent ce service pour chaque ligne.
"""

from dataclasses import dataclass

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.foundation import services as foundation
from app.modules.ledger.models import (
    AccountDimensionRule,
    ChartOfAccounts,
    DimensionCombination,
    DimensionCombinationValue,
    DimensionValue,
    DimensionValueLegalEntity,
    FinancialDimension,
    Ledger,
    MainAccount,
    ReportingNature,
)

ENTERED = "ENTERED"
DEFAULT = "DEFAULT"
FIXED = "FIXED"
DERIVED = "DERIVED"

# Codes structurels des deux axes liés par la dérivation RG-14.
TYPE_MISSION = "TypeMission"
SERVICE_LINE = "LigneService"


@dataclass
class ResolvedCombination:
    display_value: str
    account_number: str
    # (code de dimension, code de valeur ou None, provenance ou None), dans l'ordre de la structure
    values: list[tuple[str, str | None, str | None]]
    combination: DimensionCombination | None = None
    created: bool = False


def _violation(code: str, message: str, field: str) -> BusinessRuleViolation:
    return BusinessRuleViolation(code, message, field, status_code=422)


def _normalize(
    raw: dict[str, str | None] | None,
) -> tuple[dict[str, tuple[str, str | None]], list[BusinessRuleViolation], set[str]]:
    """Clé en majuscules -> (code tel que saisi, valeur en majuscules ou None).

    Une dimension saisie plusieurs fois avec des valeurs différentes produit une violation
    collectée (REF-INVALID) ; son axe est alors ignoré (clé renvoyée dans le 3e élément)."""
    out: dict[str, tuple[str, str | None]] = {}
    violations: list[BusinessRuleViolation] = []
    conflicts: set[str] = set()
    for key, value in (raw or {}).items():
        label = (key or "").strip()
        cleaned = (value or "").strip().upper() or None
        upper = label.upper()
        if upper in out and out[upper][1] != cleaned:
            if upper not in conflicts:
                conflicts.add(upper)
                violations.append(_violation(
                    "REF-INVALID",
                    f"Dimension {out[upper][0]} saisie plusieurs fois avec des valeurs "
                    "différentes.",
                    out[upper][0]))
            continue
        out[upper] = (label, cleaned)
    return out, violations, conflicts


def resolve_combination(
    session: Session,
    entity_code: str,
    account_number: str,
    dimensions: dict[str, str | None],
    *,
    persist: bool = True,
) -> ResolvedCombination:
    entity = foundation.get_legal_entity(session, entity_code)
    ledger = session.scalar(select(Ledger).where(Ledger.legal_entity_id == entity.id))
    if ledger is None:
        raise _violation(
            "RG-03",
            f"L'entité {entity.code} n'a aucun paramétrage comptable (ledger) : "
            "comptabilisation impossible.",
            "legal_entity",
        )
    number = (account_number or "").strip()
    account = session.scalar(
        select(MainAccount).where(
            MainAccount.chart_of_accounts_id == ledger.chart_of_accounts_id,
            MainAccount.account_number == number,
        )
    )
    if account is None:
        raise BusinessRuleViolation(
            "REF-UNKNOWN", f"Compte {number} inconnu dans le plan de comptes de {entity.code}.",
            "account", status_code=422,
        )

    violations: list[BusinessRuleViolation] = []
    acc = account.account_number
    if not account.is_active:
        violations.append(_violation(
            "RG-04", f"Le compte {acc} est inactif : il ne peut pas être utilisé.", "account"))

    # --- Chargement groupé -------------------------------------------------
    dims = list(session.scalars(select(FinancialDimension).order_by(FinancialDimension.display_order)))
    by_upper = {d.code.upper(): d for d in dims}
    by_id = {d.id: d for d in dims}
    rules = {r.dimension_id: r for r in session.scalars(
        select(AccountDimensionRule).where(AccountDimensionRule.main_account_id == account.id))}
    defaults = {v.dimension_id: v for v in session.scalars(
        select(DimensionValue).where(DimensionValue.is_default.is_(True)))}

    entered_raw, dup_violations, conflicts = _normalize(dimensions)
    violations.extend(dup_violations)
    entered: dict[str, str] = {}  # code canonique -> valeur normalisée
    skipped_dims: set[str] = set()  # axes ignorés : doublon contradictoire ou valeur inconnue
    for upper, (label, value) in entered_raw.items():
        dim = by_upper.get(upper)
        if dim is not None and upper in conflicts:
            skipped_dims.add(dim.code)
        elif dim is None:
            violations.append(_violation(
                "REF-UNKNOWN", f"Dimension {label} inconnue (compte {acc}).", label))
        elif value is not None:
            entered[dim.code] = value

    wanted: list = [and_(DimensionValue.dimension_id == by_upper[c.upper()].id,
                         DimensionValue.value == v) for c, v in entered.items()]
    target_ids = {r.value_id for r in rules.values() if r.value_id is not None}
    default_ids = {r.default_value_id for r in rules.values() if r.default_value_id is not None}
    target_ids |= default_ids
    if target_ids:
        wanted.append(DimensionValue.id.in_(target_ids))
    loaded = list(session.scalars(select(DimensionValue).where(or_(*wanted)))) if wanted else []
    by_value = {(v.dimension_id, v.value): v for v in loaded}
    by_vid = {v.id: v for v in loaded}

    # Valeurs saisies connues ; une valeur inconnue neutralise les contrôles de son axe seulement.
    known: dict[str, DimensionValue] = {}
    unknown_dims = skipped_dims
    for code, value in entered.items():
        obj = by_value.get((by_upper[code.upper()].id, value))
        if obj is None:
            unknown_dims.add(code)
            violations.append(_violation(
                "REF-UNKNOWN",
                f"Valeur {value} inconnue dans la dimension {code} (compte {acc}).", code))
        else:
            known[code] = obj

    # Entités autorisées des valeurs par défaut des comptes (une requête, ADR-004 décision 3).
    default_links: dict = {}
    if default_ids:
        for vid, eid in session.execute(
            select(DimensionValueLegalEntity.dimension_value_id,
                   DimensionValueLegalEntity.legal_entity_id).where(
                DimensionValueLegalEntity.dimension_value_id.in_(default_ids))):
            default_links.setdefault(vid, set()).add(eid)

    retained: dict[str, tuple[DimensionValue, str]] = {}

    def _account_default(rule: AccountDimensionRule | None) -> DimensionValue | None:
        """Valeur par défaut du compte, ou None si absente, inactive ou non autorisée pour
        l'entité (elle est alors ignorée, sans erreur)."""
        if rule is None or rule.default_value_id is None:
            return None
        dv = by_vid.get(rule.default_value_id)
        if dv is None or not dv.is_active or dv.is_header:
            return None
        allowed = default_links.get(dv.id)
        if allowed and entity.id not in allowed:
            return None
        return dv

    def _name(v: DimensionValue) -> str:
        return v.value

    def _nature_allowed(value: DimensionValue) -> bool:
        """Nature saisie sur un compte à nature modifiable (ADR-004 décision 4). Ajoute la
        violation RG-14 et renvoie False si refusée. Les en-têtes sont laissés à RG-16."""
        if value.is_header:
            return True
        own = account.reporting_nature
        entered_nat = session.scalar(
            select(ReportingNature).where(ReportingNature.code == value.value))
        if own is None or entered_nat is None:
            # Prudence (contre-revue T-013, réserve 2) : sans nature de référence, aucune
            # autre nature ne peut être vérifiée, donc aucune n'est acceptée.
            violations.append(_violation(
                "RG-14",
                f"Compte {acc} : la nature {value.value} ne peut pas être contrôlée "
                "(nature du compte ou nature saisie introuvable dans les natures de reporting).",
                "NatureReporting"))
            return False
        group = own.parent.code if own.parent is not None else own.code
        scope = (f"regroupement {own.parent.code}" if own.parent is not None
                 else f"nature {own.code} uniquement")
        head = f"Compte {acc} : la nature {value.value} saisie "
        tail = f"(nature du compte {own.code}, {scope})."
        if account.is_statistical != entered_nat.excluded_from_financial_statements:
            why = ("n'est pas une nature exclue des états financiers, exigée sur un compte "
                   "statistique" if account.is_statistical else
                   "est exclue des états financiers, interdite sur un compte non statistique")
            violations.append(_violation("RG-14", f"{head}{why} {tail}", "NatureReporting"))
            return False
        entered_group = entered_nat.parent.code if entered_nat.parent is not None \
            else entered_nat.code
        if entered_group != group:
            violations.append(_violation(
                "RG-14", f"{head}n'appartient pas au regroupement attendu {tail}",
                "NatureReporting"))
            return False
        return True

    def process(dim: FinancialDimension, expected_ls: DimensionValue | None = None,
                skip_missing: bool = False) -> None:
        """Applique la règle d'axe de `dim`. `expected_ls` : ligne de service imposée par le
        type de mission retenu (dérivation étendue)."""
        code = dim.code
        if code in unknown_dims:
            return
        rule = rules.get(dim.id)
        kind = rule.rule if rule else "FORBIDDEN"
        target = by_vid.get(rule.value_id) if rule and rule.value_id else None
        value = known.get(code)

        def add(code_rg: str, msg: str) -> None:
            violations.append(_violation(code_rg, msg, code))

        # Dérivation étendue : la valeur attendue vient du type de mission.
        if expected_ls is not None:
            if kind == "FORBIDDEN":
                add("RG-11", f"Compte {acc} : la dimension {code} est interdite alors que le "
                    f"type de mission impose la valeur {_name(expected_ls)}.")
                return
            if value is not None and value.id != expected_ls.id:
                add("RG-14", f"Compte {acc} : la valeur {_name(value)} de la dimension {code} "
                    f"contredit celle du type de mission ({_name(expected_ls)}).")
                return
            if kind == "FIXED" and target is not None and target.id != expected_ls.id:
                add("RG-11", f"Compte {acc} : la dimension {code} est fixée à {_name(target)}, "
                    f"incompatible avec la valeur {_name(expected_ls)} du type de mission.")
                return
            if kind == "REQUIRED_EXCLUDING" and target is not None and target.id == expected_ls.id:
                add("RG-11", f"Compte {acc} : la valeur {_name(expected_ls)} de la dimension "
                    f"{code} est exclue.")
                return
            retained[code] = (expected_ls, ENTERED if value is not None else DERIVED)
            return

        auto = _account_default(rule)
        imposed = auto is not None and not rule.is_editable

        def check_imposed() -> bool:
            """Valeur saisie différente d'un défaut imposé : RG-11."""
            if imposed and value is not None and value.id != auto.id:
                add("RG-11", f"Compte {acc} : la dimension {code} est imposée à {_name(auto)}, "
                    f"la valeur {_name(value)} est refusée.")
                return False
            return True

        if kind == "FORBIDDEN":
            if value is not None:
                add("RG-11", f"Compte {acc} : la dimension {code} est interdite "
                    f"(valeur {_name(value)} saisie).")
        elif kind == "OPTIONAL":
            if value is not None:
                if check_imposed():
                    retained[code] = (value, ENTERED)
            elif auto is not None:
                retained[code] = (auto, DEFAULT)
        elif kind == "REQUIRED" or kind == "DERIVED_FROM_TYPE_MISSION":
            if value is not None:
                if check_imposed():
                    retained[code] = (value, ENTERED)
            elif auto is not None:
                retained[code] = (auto, DEFAULT)
            elif skip_missing:
                return
            elif kind == "REQUIRED" and dim.id in defaults:
                retained[code] = (defaults[dim.id], DEFAULT)
            else:
                add("RG-11", f"Compte {acc} : la dimension {code} est obligatoire.")
        elif kind == "FIXED":
            if value is None:
                retained[code] = (target, FIXED)
            elif value.id == target.id:
                retained[code] = (value, ENTERED)
            else:
                add("RG-11", f"Compte {acc} : la dimension {code} est fixée à {_name(target)}, "
                    f"la valeur {_name(value)} est refusée.")
        elif kind == "REQUIRED_EXCLUDING":
            if value is None:
                if auto is not None:
                    retained[code] = (auto, DEFAULT)
                else:
                    add("RG-11", f"Compte {acc} : la dimension {code} est obligatoire "
                        f"(valeur {_name(target)} exclue).")
            elif value.id == target.id:
                add("RG-11", f"Compte {acc} : la valeur {_name(value)} de la dimension {code} "
                    "est exclue.")
            elif check_imposed():
                retained[code] = (value, ENTERED)
        elif kind == "DERIVED":
            if value is None:
                retained[code] = (target, DERIVED)
            elif value.id == target.id:
                retained[code] = (value, ENTERED)
            elif rule.is_editable:
                # Nature modifiable : même regroupement que la nature du compte (RG-14).
                if _nature_allowed(value):
                    retained[code] = (value, ENTERED)
            else:
                add("RG-14", f"Compte {acc} : la dimension {code} est dérivée du compte "
                    f"({_name(target)}) ; la valeur {_name(value)} saisie la contredit.")

    # Passe 1 : tous les axes sauf la ligne de service. Passe 2 : ligne de service, une fois
    # le type de mission connu.
    ls_dim = by_upper.get(SERVICE_LINE.upper())
    for dim in dims:
        if dim is not ls_dim:
            process(dim)
    if ls_dim is not None:
        tm_dim = by_upper.get(TYPE_MISSION.upper())
        tm = retained.get(tm_dim.code) if tm_dim is not None else None
        expected = tm[0].derived_value if tm is not None else None
        # Type de mission en erreur (inconnu, ou obligatoire et absent) : une ligne de service
        # absente n'ajoute pas de violation si elle aurait été dérivée du type de mission,
        # c'est-à-dire si la règle LS est DERIVED_FROM_TYPE_MISSION ou si le type de mission
        # est autorisé sur le compte. Type de mission FORBIDDEN : l'erreur LS ressort.
        tm_failed = tm_dim is not None and any(v.field == tm_dim.code for v in violations)
        ls_rule = rules.get(ls_dim.id)
        tm_rule = rules.get(tm_dim.id) if tm_dim is not None else None
        would_derive = (ls_rule is not None and ls_rule.rule == "DERIVED_FROM_TYPE_MISSION") or (
            tm_rule is not None and tm_rule.rule != "FORBIDDEN")
        process(ls_dim, expected_ls=expected, skip_missing=tm_failed and would_derive)

    # --- Contrôles finaux sur toutes les valeurs retenues ------------------
    links: dict = {}
    if retained:
        for vid, eid in session.execute(
            select(DimensionValueLegalEntity.dimension_value_id,
                   DimensionValueLegalEntity.legal_entity_id).where(
                DimensionValueLegalEntity.dimension_value_id.in_(
                    {v.id for v, _ in retained.values()}))):
            links.setdefault(vid, set()).add(eid)
    for dim in dims:
        item = retained.get(dim.code)
        if item is None:
            continue
        obj = item[0]
        if not obj.is_active or obj.is_header:
            why = "inactive" if not obj.is_active else "une valeur d'en-tête"
            violations.append(_violation(
                "RG-16", f"Compte {acc} : la valeur {obj.value} de la dimension {dim.code} "
                f"n'est pas imputable ({why}).", dim.code))
        allowed = links.get(obj.id)
        if allowed and entity.id not in allowed:
            violations.append(_violation(
                "RG-13", f"Compte {acc} : la valeur {obj.value} de la dimension {dim.code} "
                f"n'est pas autorisée pour l'entité {entity.code}.", dim.code))

    if violations:
        if len(violations) == 1:
            raise violations[0]
        raise BusinessRuleViolations(violations)

    values = [
        (d.code,
         retained[d.code][0].value if d.code in retained else None,
         retained[d.code][1] if d.code in retained else None)
        for d in dims
    ]
    display = "-".join([acc] + [v or "" for _, v, _ in values])
    result = ResolvedCombination(display, acc, values)
    if not persist:
        return result

    def _existing() -> DimensionCombination | None:
        return session.scalar(
            select(DimensionCombination).where(
                DimensionCombination.main_account_id == account.id,
                DimensionCombination.display_value == display))

    existing = _existing()
    if existing is not None:
        result.combination = existing
        return result
    combo = DimensionCombination(main_account_id=account.id, display_value=display)
    try:
        with session.begin_nested():
            session.add(combo)
            session.flush()
            for d in dims:
                if d.code in retained:
                    session.add(DimensionCombinationValue(
                        combination_id=combo.id, dimension_id=d.id,
                        dimension_value_id=retained[d.code][0].id))
            session.flush()
    except IntegrityError:
        # Création concurrente : la combinaison de l'autre transaction fait foi.
        concurrent = _existing()
        if concurrent is None:
            raise
        result.combination = concurrent
        return result
    result.combination = combo
    result.created = True
    return result


def read_stored_combinations(
    session: Session, combination_ids: set
) -> dict:
    """Dimensions de combinaisons enregistrées : {id: [(dimension, valeur, provenance)]}.

    La provenance n'est pas conservée en base (pas de colonne, modèle inchangé) : elle est
    recalculée à partir des règles d'axes du compte et des valeurs stockées, en un nombre
    constant de requêtes. Règles de recalcul, par dimension portant une valeur :
    - règle FIXED : FIXED ;
    - règle DERIVED : DERIVED si la valeur est celle du compte, sinon ENTERED (nature modifiable) ;
    - LigneService égale à la ligne de service du type de mission présent : DERIVED ;
    - valeur égale à la valeur par défaut du compte (ou, pour une règle REQUIRED sans défaut de
      compte, à la valeur par défaut de la dimension, ex. Interco 999) : DEFAULT ;
    - sinon ENTERED.
    Une valeur saisie identique à la valeur par défaut est indiscernable de celle-ci : elle est
    restituée DEFAULT. Dimension sans valeur : provenance None."""
    if not combination_ids:
        return {}
    dims = list(session.scalars(select(FinancialDimension).order_by(FinancialDimension.display_order)))
    combos = {c.id: c.main_account_id for c in session.scalars(
        select(DimensionCombination).where(DimensionCombination.id.in_(combination_ids)))}
    found: dict = {cid: {} for cid in combination_ids}
    for cid, did, dv in session.execute(
        select(DimensionCombinationValue.combination_id, DimensionCombinationValue.dimension_id,
               DimensionValue)
        .join(DimensionValue, DimensionValue.id == DimensionCombinationValue.dimension_value_id)
        .where(DimensionCombinationValue.combination_id.in_(combination_ids))
    ):
        found[cid][did] = dv
    rules: dict = {}
    for r in session.scalars(select(AccountDimensionRule).where(
            AccountDimensionRule.main_account_id.in_(set(combos.values())))):
        rules[(r.main_account_id, r.dimension_id)] = r
    dim_defaults = {v.dimension_id: v.id for v in session.scalars(
        select(DimensionValue).where(DimensionValue.is_default.is_(True)))}
    by_upper = {d.code.upper(): d for d in dims}
    tm_dim, ls_dim = by_upper.get(TYPE_MISSION.upper()), by_upper.get(SERVICE_LINE.upper())

    out: dict = {}
    for cid, vals in found.items():
        account_id = combos.get(cid)
        rows = []
        tm = vals.get(tm_dim.id) if tm_dim is not None else None
        for d in dims:
            v = vals.get(d.id)
            if v is None:
                rows.append((d.code, None, None))
                continue
            rule = rules.get((account_id, d.id))
            kind = rule.rule if rule else None
            if kind == "FIXED":
                src = FIXED
            elif kind == "DERIVED":
                src = DERIVED if rule.value_id == v.id else ENTERED
            elif d is ls_dim and tm is not None and tm.derived_value_id == v.id:
                src = DERIVED
            elif rule is not None and rule.default_value_id == v.id:
                src = DEFAULT
            elif (kind == "REQUIRED" and (rule.default_value_id is None)
                  and dim_defaults.get(d.id) == v.id):
                src = DEFAULT
            else:
                src = ENTERED
            rows.append((d.code, v.value, src))
        out[cid] = rows
    return out


def read_combination(session: Session, chart_code: str, display_value: str) -> ResolvedCombination:
    """Relit une combinaison enregistrée (provenance recalculée) du plan `chart_code`.
    Absente -> REF-NOT-FOUND (404)."""
    key = (display_value or "").strip().upper()
    chart = (chart_code or "").strip().upper()
    combo = session.scalar(
        select(DimensionCombination)
        .join(MainAccount, MainAccount.id == DimensionCombination.main_account_id)
        .join(ChartOfAccounts, ChartOfAccounts.id == MainAccount.chart_of_accounts_id)
        .where(ChartOfAccounts.code == chart, DimensionCombination.display_value == key))
    if combo is None:
        raise BusinessRuleViolation(
            "REF-NOT-FOUND", f"Combinaison {display_value} introuvable.", "display_value",
            status_code=404,
        )
    values = read_stored_combinations(session, {combo.id})[combo.id]
    return ResolvedCombination(
        combo.display_value, combo.main_account.account_number, values, combo)
