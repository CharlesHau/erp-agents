"""T-007 : API des combinaisons de dimensions."""
import pytest

from tests.ledger.conftest import assert_error  # noqa: F401

BODY = {"account": "706100", "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"}}


def post(client, entity="FR01", body=BODY, **params):
    return client.post(f"/legal-entities/{entity}/dimension-combinations", json=body, params=params)


def test_c01_api_created_then_existing(client, ledgers_ready):
    r = post(client)
    assert r.status_code == 201, r.text
    j = r.json()
    assert set(j) == {"display_value", "account", "dimensions"}
    assert j["display_value"] == "706100-PAR-CA01-CO_TEN-CO--999"
    assert j["account"] == "706100"
    assert [d["dimension"] for d in j["dimensions"]] == [
        "Agence", "NatureReporting", "TypeMission", "LigneService", "NatureFlux", "Interco"]
    assert {d["dimension"]: (d["value"], d["source"]) for d in j["dimensions"]}["Interco"] == (
        "999", "DEFAULT")
    r2 = post(client)
    assert r2.status_code == 200 and r2.json() == j


def test_c11_normalisation_same_combination(client, ledgers_ready):
    a = post(client, body={"account": "706100", "dimensions": {"Agence": "par", "TypeMission": "co_ten"}})
    b = post(client, body={"account": "706100",
                           "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN", "Interco": "999"}})
    assert a.status_code == 201 and b.status_code == 200
    assert a.json()["display_value"] == b.json()["display_value"]


def test_c11_dry_run_then_get(client, ledgers_ready):
    r = post(client, dry_run="true")
    assert r.status_code == 200, r.text
    dv = r.json()["display_value"]
    assert client.get(f"/charts-of-accounts/PCG-CABINET/dimension-combinations/{dv}").status_code == 404
    assert post(client).status_code == 201
    g = client.get(f"/charts-of-accounts/PCG-CABINET/dimension-combinations/{dv}")
    assert g.status_code == 200
    body = g.json()
    assert body["display_value"] == dv and body["account"] == "706100"
    # provenance recalculée à la relecture (T-014)
    assert {d["dimension"]: d["source"] for d in body["dimensions"]} == {
        "Agence": "ENTERED", "NatureReporting": "DERIVED", "TypeMission": "ENTERED",
        "LigneService": "DERIVED", "NatureFlux": None, "Interco": "DEFAULT"}
    assert {d["dimension"]: d["value"] for d in body["dimensions"]} == {
        "Agence": "PAR", "NatureReporting": "CA01", "TypeMission": "CO_TEN",
        "LigneService": "CO", "NatureFlux": None, "Interco": "999"}


def test_c11_get_unknown_404(client, ledgers_ready):
    r = client.get("/charts-of-accounts/PCG-CABINET/dimension-combinations/706100-XXX------")
    assert_error(r, 404, "REF-NOT-FOUND")


def test_c02_api_bank_errors(client, ledgers_ready):
    r = post(client, body={"account": "512100", "dimensions": {"Agence": "PAR"}})
    assert_error(r, 422, "RG-11", "NatureFlux")
    r = post(client, body={"account": "512100", "dimensions": {
        "Agence": "PAR", "NatureFlux": "ENC_CLI", "Interco": "999"}})
    assert_error(r, 422, "RG-11", "Interco")
    r = post(client, body={"account": "512100", "dimensions": {"Agence": "PAR", "NatureFlux": "ENC_CLI"}})
    assert r.status_code == 201 and r.json()["display_value"] == "512100-PAR----ENC_CLI-"


def test_c09_api_four_violations(client, ledgers_ready):
    r = post(client, body={"account": "706100",
                           "dimensions": {"NatureFlux": "ENC_CLI", "NatureReporting": "CA23"}})
    assert r.status_code == 422
    errs = r.json()["errors"]
    assert len(errs) == 4
    assert all(set(e) == {"code", "message", "field"} for e in errs)
    assert sorted((e["code"], e["field"]) for e in errs) == sorted([
        ("RG-11", "Agence"), ("RG-11", "TypeMission"), ("RG-11", "NatureFlux"),
        ("RG-14", "NatureReporting")])


def test_c10_api_unknowns(client, ledgers_ready, make_entity):
    assert_error(post(client, body={"account": "706100", "dimensions": {**BODY["dimensions"], "Projet": "X"}}),
                 422, "REF-UNKNOWN", "Projet")
    assert_error(post(client, body={"account": "999999", "dimensions": {}}), 422, "REF-UNKNOWN", "account")
    assert_error(post(client, body={"account": "706100", "dimensions": {"Agence": "ZZZ", "TypeMission": "CO_TEN"}}),
                 422, "REF-UNKNOWN", "Agence")
    make_entity("NL01", "Sans ledger", "FR", "EUR")
    assert_error(post(client, entity="NL01"), 422, "RG-03")
    assert post(client, entity="XX99").status_code == 404


def test_c07_api_entity_authorization(client, ledgers_ready):
    r = post(client, entity="BE01")
    assert_error(r, 422, "RG-13", "Agence")
    assert len(r.json()["errors"]) == 1
    body = {"account": "706100", "dimensions": {**BODY["dimensions"], "Interco": "FR01"}}
    assert_error(post(client, body=body), 422, "RG-13", "Interco")
    put = client.put("/financial-dimensions/Interco/values/FR01/legal-entities",
                     json={"legal_entities": ["FR01", "BE01", "CH01", "FR02", "LU01"]})
    assert put.status_code == 200, put.text
    assert post(client, body=body).status_code == 201


def test_c12_api_revalidation_other_entity(client, ledgers_ready):
    assert post(client).status_code == 201
    assert_error(post(client, entity="BE01"), 422, "RG-13", "Agence")


def test_c08_api_inactive(client, ledgers_ready):
    client.patch("/financial-dimensions/NatureFlux/values/ENC_CLI", json={"is_active": False})
    assert_error(post(client, body={"account": "512100", "dimensions": {
        "Agence": "PAR", "NatureFlux": "ENC_CLI"}}), 422, "RG-16", "NatureFlux")
    client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/641100", json={"is_active": False})
    assert_error(post(client, body={"account": "641100", "dimensions": {"Agence": "PAR"}}),
                 422, "RG-04", "account")


def test_api_invalid_body(client, ledgers_ready):
    r = client.post("/legal-entities/FR01/dimension-combinations", json={"dimensions": {}})
    assert r.status_code == 422


def test_get_combination_scoped_by_chart(client, ledgers_ready):
    r = post(client)
    dv = r.json()["display_value"]
    assert client.post("/charts-of-accounts", json={"code": "PCG-B", "name": "B"}).status_code == 201
    assert_error(client.get(f"/charts-of-accounts/PCG-B/dimension-combinations/{dv}"),
                 404, "REF-NOT-FOUND")
    assert client.get(f"/charts-of-accounts/NOPE/dimension-combinations/{dv}").status_code == 404
    assert client.get(f"/dimension-combinations/{dv}").status_code == 404  # ancienne route supprimée


def test_api_duplicate_dimension_grouped(client, ledgers_ready):
    r = post(client, body={"account": "706100", "dimensions": {
        "Agence": "PAR", "agence": "LYO", "TypeMission": "CO_TEN", "NatureFlux": "ENC_CLI"}})
    assert r.status_code == 422
    assert sorted((e["code"], e["field"]) for e in r.json()["errors"]) == [
        ("REF-INVALID", "Agence"), ("RG-11", "NatureFlux")]
