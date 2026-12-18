"""Extrait le référentiel comptable de la spec markdown vers des CSV.

Source unique de vérité : docs/specs/01-plan-de-comptes-et-dimensions.md
Sortie : data/referentiel/*.csv (régénérés à chaque exécution, ne pas éditer à la main)

Usage : python scripts/extract_referentiel.py
Le script s'arrête en erreur si un contrôle de cohérence échoue.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs" / "specs" / "01-plan-de-comptes-et-dimensions.md"
OUT = ROOT / "data" / "referentiel"

EXPECTED_ACCOUNTS = 168

ACCOUNT_TYPES = {
    "Actif": "ASSET",
    "Passif": "LIABILITY",
    "Actif/Passif": "ASSET_LIABILITY",
    "Capitaux propres": "EQUITY",
    "Charge": "EXPENSE",
    "Produit": "REVENUE",
    "Statistique": "STATISTICAL",
}

# Codes des règles d'axes (spec 6.1) -> règle applicative
RULES = {
    "O": ("REQUIRED", ""),
    "F": ("OPTIONAL", ""),
    "–": ("FORBIDDEN", ""),
    "AT": ("FIXED", "AT"),
    "O≠AT": ("REQUIRED_EXCLUDING", "AT"),
}

# Colonne de la table 6.x -> code technique de dimension (spec 4)
RULE_COLUMNS = {
    "Agence": "Agence",
    "LS": "LigneService",
    "TM": "TypeMission",
    "Flux": "NatureFlux",
    "Interco": "Interco",
}

DIMENSIONS = [
    (1, "Agence", "Agence"),
    (2, "NatureReporting", "Nature de reporting"),
    (3, "TypeMission", "Type de mission"),
    (4, "LigneService", "Ligne de service"),
    (5, "NatureFlux", "Nature de flux"),
    (6, "Interco", "Interco"),
]

# CTL-05 : écritures d'encours avec date d'extourne obligatoire
REVERSAL_DATE_ACCOUNTS = {"418200", "487000", "706300", "706400"}
# CTL-06 : comptes à solder à la clôture
ZERO_AT_CLOSING_ACCOUNTS = {"471000", "580000"}

# Paramétrage initial des restrictions par entité (cadrage RG-13, décision D-07).
# Ce n'est pas un contenu de la spec 01 mais un choix de paramétrage par défaut,
# modifiable ensuite dans l'application :
#  - Agence : autorisée uniquement dans son entité de rattachement (spec 01 §3.2) ;
#  - Interco : une entité partenaire est autorisée dans toutes les entités SAUF elle-même ;
#    999 est autorisé partout.
INTERCO_ALLOW_SELF_BY_DEFAULT = False

errors: list[str] = []


def clean(cell: str) -> str:
    return cell.replace("**", "").strip()


def parse_sections(text: str) -> dict[str, list[dict[str, str]]]:
    """Retourne {titre de section: lignes du premier tableau de la section}."""
    sections: dict[str, list[dict[str, str]]] = {}
    current = None
    header: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("#"):
            current = line.lstrip("#").strip()
            header = None
            continue
        if not line.startswith("|") or current is None:
            if header is not None and current in sections:
                header = None  # fin du premier tableau de la section
                current = None
            continue
        cells = [clean(c) for c in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
            sections[current] = []
        elif set("".join(cells)) <= set("-: "):
            continue
        else:
            sections[current].append(dict(zip(header, cells)))
    return sections


def section(sections: dict, prefix: str) -> list[dict[str, str]]:
    for title, rows in sections.items():
        if title.startswith(prefix):
            return rows
    errors.append(f"Section introuvable : {prefix}")
    return []


def write_csv(name: str, rows: list[dict], fields: list[str]) -> None:
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    sections = parse_sections(SPEC.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)

    # --- Entités juridiques (3.1)
    entities = [
        {
            "code": r["Code"],
            "country": r["Pays"],
            "accounting_currency": r["Devise comptable"],
            "role": r["Rôle"],
            "simulated": r["Simulée"].startswith("Oui"),
        }
        for r in section(sections, "3.1")
    ]
    entity_codes = {e["code"] for e in entities}
    write_csv("legal_entities.csv", entities, list(entities[0]))

    # --- Dimensions (4)
    write_csv(
        "dimensions.csv",
        [{"order": o, "code": c, "name": n} for o, c, n in DIMENSIONS],
        ["order", "code", "name"],
    )

    # --- Agence (3.2)
    agences = [
        {"value": r["Code"], "name": r["Ville"], "legal_entity": r["Entité"],
         "role": r["Rôle"], "revenue_share_pct": r["Part du CA de l'entité"].replace(" %", "")}
        for r in section(sections, "3.2")
    ]
    for a in agences:
        if a["legal_entity"] not in entity_codes:
            errors.append(f"Agence {a['value']} : entité inconnue {a['legal_entity']}")
    write_csv("dim_agence.csv", agences, list(agences[0]))

    # --- Ligne de service (4.2)
    ls = [{"value": r["Code"], "name": r["Libellé"], "usage": r["Usage"]}
          for r in section(sections, "4.2")]
    ls_codes = {r["value"] for r in ls}
    write_csv("dim_ligne_service.csv", ls, list(ls[0]))

    # --- Type de mission (4.3) — la ligne « — / AT » signifie « pas de type de mission »
    tm = []
    for r in section(sections, "4.3"):
        if r["Code"] in ("—", "-", ""):
            continue
        row = {
            "value": r["Code"],
            "name": r["Libellé"],
            "derived_service_line": r["Ligne de service"],
            "revenue_account": r["Compte de produit"],
            "billing": r["Facturation"],
            "wip_method": "" if r["Méthode d'encours (IFRS 15)"] in ("—", "-") else r["Méthode d'encours (IFRS 15)"],
        }
        if row["derived_service_line"] not in ls_codes:
            errors.append(f"Type de mission {row['value']} : ligne de service inconnue")
        if not row["value"].startswith(row["derived_service_line"] + "_"):
            errors.append(f"Type de mission {row['value']} : préfixe ≠ ligne de service {row['derived_service_line']}")
        tm.append(row)
    tm_codes = {r["value"] for r in tm}
    write_csv("dim_type_mission.csv", tm, list(tm[0]))

    # --- Nature de flux (4.4), Interco (4.5)
    flux = [{"value": r["Code"], "name": r["Libellé"]} for r in section(sections, "4.4")]
    write_csv("dim_nature_flux.csv", flux, ["value", "name"])
    interco = [{"value": r["Code"], "name": r["Signification"]} for r in section(sections, "4.5")]
    # « FR01, FR02, … » : une ligne par entité partenaire
    expanded = []
    for r in interco:
        if "," in r["value"]:
            for code in [c.strip() for c in r["value"].split(",")]:
                expanded.append({"value": code, "name": f"Entité partenaire {code}", "is_default": False})
        else:
            expanded.append({"value": r["value"], "name": r["name"], "is_default": r["value"] == "999"})
    for r in expanded:
        if r["value"] != "999" and r["value"] not in entity_codes:
            errors.append(f"Interco {r['value']} : entité inconnue")
    write_csv("dim_interco.csv", expanded, ["value", "name", "is_default"])

    # --- Restrictions des valeurs par entité juridique (RG-13).
    # Une valeur sans aucune ligne ici est autorisée dans toutes les entités.
    restrictions = [
        {"dimension": "Agence", "value": a["value"], "legal_entity": a["legal_entity"]}
        for a in agences
    ]
    for r in expanded:
        if r["value"] == "999":
            continue
        for e in sorted(entity_codes):
            if e != r["value"] or INTERCO_ALLOW_SELF_BY_DEFAULT:
                restrictions.append({"dimension": "Interco", "value": r["value"], "legal_entity": e})
    write_csv("dimension_value_entities.csv", restrictions, ["dimension", "value", "legal_entity"])

    # --- Nature de reporting (4.6)
    natures, nature_accounts = [], {}
    for r in section(sections, "4.6"):
        is_header = r["Regroupement"] == "en-tête"
        parent = "" if is_header or r["Regroupement"].startswith("?") else r["Regroupement"]
        natures.append({
            "value": r["Code"], "name": r["Libellé"], "is_header": is_header, "parent": parent,
            "excluded_from_financial_statements": r["Code"].startswith("HE"),  # CTL-10
        })
        nature_accounts[r["Code"]] = {a.strip() for a in r["Comptes rattachés"].split(",") if a.strip()}
    header_codes = {n["value"] for n in natures if n["is_header"]}
    detail_codes = {n["value"] for n in natures if not n["is_header"]}
    for n in natures:
        if n["parent"] and n["parent"] not in header_codes:
            errors.append(f"Nature {n['value']} : regroupement {n['parent']} n'est pas un en-tête")
    write_csv("dim_nature_reporting.csv", natures, list(natures[0]))

    # --- Groupes de tiers (5)
    groups = [
        {"party_type": "CUSTOMER" if r["Type"] == "Client" else "VENDOR", "code": r["Groupe"],
         "name": r["Libellé"], "control_account": r["Compte collectif"],
         "payment_terms": r["Conditions de paiement"], "vat_treatment": r["Traitement TVA"]}
        for r in section(sections, "5.")
    ]
    write_csv("party_groups.csv", groups, list(groups[0]))

    # --- Plan de comptes (6.2 à 6.8) + règles d'axes
    accounts, rules = [], []
    for prefix in ("6.2", "6.3", "6.4", "6.5", "6.6", "6.7", "6.8"):
        for r in section(sections, prefix):
            num, control, remark = r["Compte"], r["Contrôle"], r["Événement / remarque"]
            if r["Type"] not in ACCOUNT_TYPES:
                errors.append(f"{num} : type inconnu « {r['Type']} »")
                continue
            nature = r["Nature"]
            m = re.search(r"\b(CLI|FRS)-[A-Z]+\b", control)
            event = re.match(r"^([A-Z]\d{2})\b", remark)
            accounts.append({
                "account_number": num,
                "name": r["Libellé"],
                "account_class": num[0],
                "account_type": ACCOUNT_TYPES[r["Type"]],
                "origin": r["Origine"],
                "reporting_nature": nature,
                "allow_manual_entry": "saisie manuelle bloquée" not in control,
                "is_control_account": control.startswith("Collectif"),
                "party_group": m.group(0) if m else "",
                "is_bank": control.startswith("Banque"),
                "is_fixed_asset": control.startswith("Immobilisation"),
                "requires_reversal_date": num in REVERSAL_DATE_ACCOUNTS,
                "must_be_zero_at_closing": num in ZERO_AT_CLOSING_ACCOUNTS,
                "is_statistical": r["Type"] == "Statistique",
                "posting_event": event.group(1) if event else "",
                "control_note": control,
                "remark": remark,
            })
            # NatureReporting : dérivée du compte, jamais saisie
            rules.append({"account_number": num, "dimension": "NatureReporting",
                          "rule": "DERIVED" if nature else "FORBIDDEN", "value": nature})
            if nature:
                if nature not in detail_codes:
                    errors.append(f"{num} : nature {nature} inconnue ou en-tête")
                elif num not in nature_accounts.get(nature, set()):
                    errors.append(f"{num} : absent de la liste des comptes de {nature} (4.6)")
            for col, dim in RULE_COLUMNS.items():
                code = r[col]
                if code not in RULES:
                    errors.append(f"{num} / {col} : règle inconnue « {code} »")
                    continue
                rule, value = RULES[code]
                if dim == "LigneService" and r["TM"] == "O" and rule in ("REQUIRED", "REQUIRED_EXCLUDING"):
                    # spec 4.3 : LS dérivée du type de mission. Aucun type de mission ne
                    # dérive vers AT, donc l'exclusion « O≠AT » est garantie par construction.
                    rule, value = "DERIVED_FROM_TYPE_MISSION", ""
                rules.append({"account_number": num, "dimension": dim, "rule": rule, "value": value})

    numbers = [a["account_number"] for a in accounts]
    if len(numbers) != EXPECTED_ACCOUNTS:
        errors.append(f"{len(numbers)} comptes extraits, {EXPECTED_ACCOUNTS} attendus")
    if len(set(numbers)) != len(numbers):
        errors.append("Numéros de compte en double")
    for nat, accs in nature_accounts.items():
        for a in accs - set(numbers):
            errors.append(f"Nature {nat} : compte {a} absent du plan")
    for g in groups:
        if g["control_account"] not in numbers:
            errors.append(f"Groupe {g['code']} : compte collectif {g['control_account']} absent du plan")
    for t in tm:
        if t["revenue_account"] and t["revenue_account"] not in numbers:
            errors.append(f"Type de mission {t['value']} : compte {t['revenue_account']} absent du plan")

    write_csv("main_accounts.csv", accounts, list(accounts[0]))
    write_csv("account_dimension_rules.csv", rules, ["account_number", "dimension", "rule", "value"])

    # --- Codes de temps internes (7)
    times = [{"code": r["Code"], "name": r["Libellé"], "account": r["Compte"],
              "type_mission": "" if r["Type de mission"] in ("—", "-") else r["Type de mission"]}
             for r in section(sections, "7.")]
    write_csv("internal_time_codes.csv", times, ["code", "name", "account", "type_mission"])

    print(f"{len(accounts)} comptes, {len(rules)} règles d'axes, {len(natures)} natures, "
          f"{len(agences)} agences, {len(tm)} types de mission, {len(groups)} groupes de tiers")
    if errors:
        print("\nCONTRÔLES EN ÉCHEC :")
        for e in errors:
            print(" -", e)
        return 1
    print("Tous les contrôles de cohérence sont OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
