import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.ledger.conftest import assert_error

BASE = "/financial-dimensions"


def _post(client, dim, **body):
    return client.post(f"{BASE}/{dim}/values", json=body)


def test_c06_co_ten_derived_co(client, loaded_dimensions):
    assert client.get(f"{BASE}/TypeMission/values/CO_TEN").json()["derived_value"] == "CO"


def test_c06_prefix_mismatch_ref_invalid(client, loaded_dimensions):
    r = _post(client, "TypeMission", value="SO_XXX", name="x", derived_value="CO")
    assert_error(r, 422, "REF-INVALID", "derived_value")
    assert client.get(f"{BASE}/TypeMission/values/SO_XXX").status_code == 404


def test_c06_unknown_line_ref_unknown(client, loaded_dimensions):
    r = _post(client, "TypeMission", value="ZZ_XXX", name="x", derived_value="ZZ")
    assert_error(r, 422, "REF-UNKNOWN", "derived_value")


def test_c06_missing_derived_ref_invalid(client, loaded_dimensions):
    assert_error(_post(client, "TypeMission", value="CO_NEW", name="x"),
                 422, "REF-INVALID", "derived_value")


def test_c06_derived_value_on_other_dimension_ref_invalid(client, loaded_dimensions):
    assert_error(_post(client, "Agence", value="TOU", name="x", derived_value="CO", legal_entities=["FR01"]),
                 422, "REF-INVALID", "derived_value")


def test_c06_valid_type_mission_created(client, loaded_dimensions):
    r = _post(client, "TypeMission", value="CO_XXX", name="Nouveau", derived_value="CO")
    assert r.status_code == 201, r.text
    assert r.json()["derived_value"] == "CO"
    assert r.json()["legal_entities"] == []


def test_c06_derived_value_must_be_a_service_line_not_a_type_mission(client, loaded_dimensions):
    r = _post(client, "TypeMission", value="CO_YYY", name="x", derived_value="CO_TEN")
    assert r.status_code in (422,) and r.json()["errors"][0]["code"] in (
        "REF-UNKNOWN", "REF-INVALID")


def test_c08_create_agency_then_restrict(client, loaded_dimensions):
    r = _post(client, "Agence", value="TOU", name="Toulouse bis", attributes={"k": "v"},
              legal_entities=["FR01"])
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["value"], body["is_active"], body["legal_entities"]) == ("TOU", True, ["FR01"])
    assert body["is_header"] is False and body["is_default"] is False
    assert body["attributes"] == {"k": "v"}
    r = client.put(f"{BASE}/Agence/values/TOU/legal-entities", json=["FR01"])
    assert r.status_code == 200 and r.json()["legal_entities"] == ["FR01"]
    be = [v["value"] for v in client.get(f"{BASE}/Agence/values",
                                         params={"legal_entity": "BE01"}).json()]
    fr = [v["value"] for v in client.get(f"{BASE}/Agence/values",
                                         params={"legal_entity": "FR01"}).json()]
    assert "TOU" not in be and "TOU" in fr


def test_c08_value_is_normalised_to_upper_case(client, loaded_dimensions):
    r = _post(client, "Agence", value="tou", name="x", legal_entities=["FR01"])
    assert r.status_code == 201 and r.json()["value"] == "TOU"


def test_c08_duplicate_409(client, loaded_dimensions):
    r = _post(client, "Agence", value="PAR", name="Doublon", legal_entities=["FR01"])
    assert r.status_code == 409 and r.json()["errors"][0]["code"] == "REF-DUPLICATE"
    assert _post(client, "Agence", value="TOU", name="a", legal_entities=["FR01"]).status_code == 201
    assert _post(client, "Agence", value="TOU", name="b", legal_entities=["FR01"]).status_code == 409


def test_c08_same_code_allowed_in_other_dimension(client, loaded_dimensions):
    assert _post(client, "NatureFlux", value="PAR", name="Flux PAR").status_code == 201


def test_c08_nature_reporting_creation_refused(client, loaded_dimensions):
    r = _post(client, "NatureReporting", value="ZZ99", name="x")
    assert_error(r, 422, "REF-INVALID", "dimension")
    assert client.get(f"{BASE}/NatureReporting/values/ZZ99").status_code == 404


@pytest.mark.parametrize("value", ["", "A B", "É", "X" * 21])
def test_c08_invalid_code_ref_invalid(client, loaded_dimensions, value):
    assert_error(_post(client, "Agence", value=value, name="x", legal_entities=["FR01"]), 422, "REF-INVALID", "value")


def test_c08_empty_name_ref_invalid(client, loaded_dimensions):
    assert_error(_post(client, "Agence", value="TOU", name="  ", legal_entities=["FR01"]), 422, "REF-INVALID", "name")


def test_c08_unknown_dimension_404(client, loaded_dimensions):
    assert_error(_post(client, "Zzz", value="A", name="x"), 404, "REF-NOT-FOUND", "dimension")
    assert_error(client.get(f"{BASE}/Zzz/values"), 404, "REF-NOT-FOUND", "dimension")


def test_c08_unknown_value_404(client, loaded_dimensions):
    assert_error(client.get(f"{BASE}/Agence/values/NOPE"), 404, "REF-NOT-FOUND", "value")
    assert_error(client.patch(f"{BASE}/Agence/values/NOPE", json={"name": "x"}),
                 404, "REF-NOT-FOUND", "value")
    assert_error(client.put(f"{BASE}/Agence/values/NOPE/legal-entities", json=[]),
                 404, "REF-NOT-FOUND", "value")


def test_c08_patch_value_field_refused(client, loaded_dimensions):
    r = client.patch(f"{BASE}/Agence/values/PAR", json={"value": "XXX"})
    assert_error(r, 422, "REF-INVALID", "value")
    assert client.get(f"{BASE}/Agence/values/PAR").status_code == 200


@pytest.mark.parametrize("field", ["is_header", "is_default", "derived_value", "dimension"])
def test_c08_patch_other_forbidden_fields_refused(client, loaded_dimensions, field):
    r = client.patch(f"{BASE}/Interco/values/FR01", json={field: True})
    assert_error(r, 422, "REF-INVALID", field)


def test_c08_patch_name_attributes_empty_name(client, loaded_dimensions):
    r = client.patch(f"{BASE}/Agence/values/PAR", json={"name": "Paris 2", "attributes": {"a": 1}})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["attributes"]) == ("Paris 2", {"a": 1})
    assert_error(client.patch(f"{BASE}/Agence/values/PAR", json={"name": " "}),
                 422, "REF-INVALID", "name")


def test_r4_nature_reporting_patch_refused(client, loaded_dimensions):
    r = client.patch(f"{BASE}/NatureReporting/values/CA01", json={"name": "Autre"})
    assert_error(r, 422, "REF-INVALID", "dimension")
    r = client.patch(f"{BASE}/NatureReporting/values/CA01", json={"is_active": False})
    assert_error(r, 422, "REF-INVALID")
    assert client.get(f"{BASE}/NatureReporting/values/CA01").json()["is_active"] is True


def test_c08_deactivate_and_filter(client, loaded_dimensions):
    r = client.patch(f"{BASE}/Agence/values/PAR", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    off = client.get(f"{BASE}/Agence/values", params={"is_active": "false"}).json()
    assert [v["value"] for v in off] == ["PAR"]
    on = [v["value"] for v in client.get(f"{BASE}/Agence/values",
                                         params={"is_active": "true"}).json()]
    assert "PAR" not in on and len(on) == 12
    assert len(client.get(f"{BASE}/Agence/values").json()) == 13


def test_c08_values_sorted(client, loaded_dimensions):
    vals = [v["value"] for v in client.get(f"{BASE}/Agence/values").json()]
    assert vals == sorted(vals)


def test_c08_filter_unknown_entity(client, loaded_dimensions):
    r = client.get(f"{BASE}/Agence/values", params={"legal_entity": "XX99"})
    assert_error(r, 422, "REF-UNKNOWN", "legal_entity")


# --- SQL brut : index unique partiel, unicité ---------------------------------------------

def test_one_default_value_per_dimension_partial_index(db_session, loaded_dimensions):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "update dimension_value set is_default = true where value = 'FR01' and"
                " dimension_id = (select id from financial_dimension where code = 'Interco')"))


def test_default_allowed_in_another_dimension(db_session, loaded_dimensions):
    with db_session.begin_nested():
        db_session.execute(text(
            "update dimension_value set is_default = true where value = 'PAR' and"
            " dimension_id = (select id from financial_dimension where code = 'Agence')"))


def test_unique_value_per_dimension(db_session, loaded_dimensions):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "insert into dimension_value (id, dimension_id, value, name, is_active, is_header,"
                " is_default, attributes, created_at, updated_at)"
                " select gen_random_uuid(), dimension_id, value, 'dup', true, false, false,"
                " '{}'::jsonb, now(), now() from dimension_value where value='PAR'"))


def test_unique_dimension_order_and_code(db_session, loaded_dimensions):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "update financial_dimension set display_order = 1 where code = 'Interco'"))


# --- Suites de revue : R1, R4, R5 ----------------------------------------------------------

@pytest.mark.parametrize("body", [{}, {"legal_entities": []}, {"legal_entities": None}])
def test_r1_agency_requires_legal_entities(client, loaded_dimensions, body):
    r = _post(client, "Agence", value="TOU", name="Toulouse", **body)
    assert_error(r, 422, "REF-INVALID", "legal_entities")
    assert client.get(f"{BASE}/Agence/values/TOU").status_code == 404


def test_r1_agency_restricted_at_creation(client, db_session, loaded_dimensions):
    from app.modules.ledger.services import is_value_allowed_for_entity

    r = _post(client, "Agence", value="TOU", name="Toulouse", legal_entities=["FR01"])
    assert r.status_code == 201, r.text
    assert r.json()["legal_entities"] == ["FR01"]
    assert is_value_allowed_for_entity(db_session, "Agence", "TOU", "FR01")
    assert not is_value_allowed_for_entity(db_session, "Agence", "TOU", "BE01")


def test_r1_unknown_entity_creates_nothing(client, loaded_dimensions):
    r = _post(client, "Agence", value="TOU", name="Toulouse", legal_entities=["FR01", "XX99"])
    assert_error(r, 422, "REF-UNKNOWN", "legal_entities")
    assert client.get(f"{BASE}/Agence/values/TOU").status_code == 404


def test_r1_interco_requires_legal_entities(client, loaded_dimensions):
    r = client.post("/legal-entities", json={
        "code": "ZZ01", "name": "Nouvelle", "country_code": "FR", "accounting_currency": "EUR"})
    assert r.status_code == 201, r.text
    for body in ({}, {"legal_entities": []}):
        assert_error(_post(client, "Interco", value="ZZ01", name="Interco ZZ01", **body),
                     422, "REF-INVALID", "legal_entities")
    assert client.get(f"{BASE}/Interco/values/ZZ01").status_code == 404
    r = _post(client, "Interco", value="ZZ01", name="Interco ZZ01", legal_entities=["FR01"])
    assert r.status_code == 201 and r.json()["legal_entities"] == ["FR01"]


def test_r5_interco_value_must_be_an_entity(client, loaded_dimensions):
    r = _post(client, "Interco", value="XYZ", name="x", legal_entities=["FR01"])
    assert_error(r, 422, "REF-UNKNOWN", "value")
    assert client.get(f"{BASE}/Interco/values/XYZ").status_code == 404


def test_r1_other_dimension_without_entities_open_everywhere(client, db_session, loaded_dimensions):
    from app.modules.ledger.services import is_value_allowed_for_entity

    r = _post(client, "NatureFlux", value="NEWF", name="Nouveau flux")
    assert r.status_code == 201, r.text
    assert r.json()["legal_entities"] == []
    assert all(is_value_allowed_for_entity(db_session, "NatureFlux", "NEWF", e)
               for e in ("FR01", "FR02", "BE01", "LU01", "CH01"))


@pytest.mark.parametrize("dim,value", [
    ("LigneService", "AT"),    # cible d'une règle FIXED (708800)
    ("Interco", "999"),        # valeur par défaut
    ("LigneService", "CO"),    # cible de dérivation de CO_TEN
])
def test_r4_essential_value_cannot_be_deactivated(client, loaded_dimensions, dim, value):
    r = client.patch(f"{BASE}/{dim}/values/{value}", json={"is_active": False})
    assert_error(r, 422, "REF-INVALID", "is_active")
    assert client.get(f"{BASE}/{dim}/values/{value}").json()["is_active"] is True


def test_r4_free_value_can_be_deactivated(client, loaded_dimensions):
    r = client.patch(f"{BASE}/Agence/values/BRU", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    r = client.patch(f"{BASE}/Agence/values/BRU", json={"is_active": True})
    assert r.status_code == 200 and r.json()["is_active"] is True


def test_r4_rule_target_of_inactive_account_only_can_be_deactivated(
    client, db_session, loaded_dimensions
):
    from sqlalchemy import text

    # CA01 etc. sont NatureReporting (refus global) ; on vérifie ici la règle FIXED sur AT :
    # avec le(s) compte(s) cible désactivés, la désactivation de AT passe.
    db_session.execute(text(
        "update main_account set is_active = false where id in (select r.main_account_id"
        " from account_dimension_rule r join dimension_value v on v.id = r.value_id"
        " where v.value = 'AT' and r.rule = 'FIXED')"))
    db_session.flush()
    r = client.patch(f"{BASE}/LigneService/values/AT", json={"is_active": False})
    assert r.status_code == 200, r.text
