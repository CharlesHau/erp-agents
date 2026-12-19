"""T-014 : provenance des dimensions (critères 2 et 3) et groupe de pièce par défaut (4 à 6)."""
import pytest

from tests.ledger.posting_helpers import cash, post, rev
from tests.ledger.test_rule_defaults import patch

BASE = "/legal-entities/FR01/journals"
D1, D2 = "2026-07-15", "2026-07-16"


@pytest.fixture
def jr(client, fr01_gen_journal):
    r = client.post(BASE, json={"journal_name": "GEN"})
    assert r.status_code == 201, r.text
    return f"{BASE}/{r.json()['journal_number']}"


def add(client, jr, body, date=D1, **over):
    r = client.post(f"{jr}/lines", json={"accounting_date": date, "currency": "EUR",
                                         **body, **over})
    assert r.status_code == 201, r.text
    return r.json()


def sources(line):
    return {d["dimension"]: d["source"] for d in line["dimensions"]}


def groups(client, jr):
    return [ln["voucher_group"] for ln in client.get(jr).json()["lines"]]


# --- Critère 2 -----------------------------------------------------------------------------

EXPECTED_706100 = {"Agence": "ENTERED", "NatureReporting": "DERIVED", "TypeMission": "ENTERED",
                   "LigneService": "DERIVED", "NatureFlux": None, "Interco": "DEFAULT"}


def test_c02_source_ligne_706100(client, jr):
    line = add(client, jr, rev(voucher_group="P1"))
    assert sources(line) == EXPECTED_706100
    relue = client.get(jr).json()["lines"][0]  # relecture du journal
    assert sources(relue) == EXPECTED_706100
    assert all(d["value"] is None for d in relue["dimensions"] if d["source"] is None)


def test_c02_source_combinaison_relue(client, fr01_gen_journal):
    line = client.post("/legal-entities/FR01/dimension-combinations",
                       json={"account": "706100",
                             "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"}})
    assert {d["dimension"]: d["source"] for d in line.json()["dimensions"]} == EXPECTED_706100
    dv = line.json()["display_value"]
    r = client.get(f"/charts-of-accounts/PCG-CABINET/dimension-combinations/{dv}")
    assert {d["dimension"]: d["source"] for d in r.json()["dimensions"]} == EXPECTED_706100


# --- Critère 3 -----------------------------------------------------------------------------

def test_c03_valeur_imposee_fixed(client, jr):
    line = add(client, jr, {"account": "708800", "credit": "10.00",
                            "dimensions": {"Agence": "SIEGE"}}, voucher_group="P1")
    assert sources(line)["LigneService"] == "FIXED"
    assert sources(client.get(jr).json()["lines"][0])["LigneService"] == "FIXED"


def test_c03_nature_saisie_modifiable_entered(client, jr):
    r = patch(client, "706100", "NatureReporting", is_editable=True)
    assert r.status_code == 200, r.text
    body = rev(voucher_group="P1")
    body["dimensions"] = {**body["dimensions"], "NatureReporting": "CA23"}
    line = add(client, jr, body)
    assert sources(line)["NatureReporting"] == "ENTERED"
    assert sources(client.get(jr).json()["lines"][0])["NatureReporting"] == "ENTERED"


# --- Critères 4 à 6 ------------------------------------------------------------------------

def test_c04_groupes_par_defaut(client, jr):
    add(client, jr, cash("100.00"))
    add(client, jr, rev("100.00"))
    add(client, jr, cash("50.00"))
    assert groups(client, jr) == ["P1", "P1", "P2"]


def test_c04_groupe_explicite_prioritaire(client, jr):
    add(client, jr, cash("100.00"))
    add(client, jr, rev("100.00"), voucher_group="Z9")
    add(client, jr, rev("100.00"))  # dernière ligne : Z9 ouvert (crédit seul) -> Z9
    assert groups(client, jr) == ["P1", "Z9", "Z9"]


def test_c04_numerotation_apres_groupe_explicite(client, jr):
    add(client, jr, cash("10.00"), voucher_group="P5")
    add(client, jr, rev("10.00"), voucher_group="P5")
    add(client, jr, cash("10.00"))
    assert groups(client, jr) == ["P5", "P5", "P6"]


def test_c04_multi_devises_equilibre_par_devise(client, jr):
    add(client, jr, cash("100.00"))
    add(client, jr, rev("100.00"), currency="CHF")  # chaque devise est déséquilibrée
    add(client, jr, rev("100.00"))                  # EUR s'équilibre, CHF reste ouvert
    add(client, jr, cash("100.00"), currency="CHF")
    add(client, jr, cash("1.00"))
    assert groups(client, jr) == ["P1", "P1", "P1", "P1", "P2"]


def test_c05_date_differente_nouveau_groupe(client, jr):
    add(client, jr, cash("100.00"))
    add(client, jr, rev("40.00"), date=D2)  # pièce P1 ouverte, mais autre date
    assert groups(client, jr) == ["P1", "P2"]


def test_c06_validation_sans_aucun_groupe(client, jr):
    r = client.post("/fiscal-calendars/JUL-JUN/years", json={"start_date": "2026-07-01"})
    assert r.status_code == 201, r.text
    r = client.patch(f"/legal-entities/FR01/period-statuses/JUL-JUN/{r.json()['name']}/1",
                     json={"status": "OPEN"})
    assert r.status_code == 200, r.text
    for b in (cash("100.00"), rev("100.00"), cash("50.00"), rev("50.00")):
        add(client, jr, b)
    assert groups(client, jr) == ["P1", "P1", "P2", "P2"]
    r = post(client, jr.rsplit("/", 1)[1])
    assert r.status_code == 200, r.text


def test_racine_redirige_vers_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs"
