import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.errors import BusinessRuleViolation
from app.modules.ledger.models import DimensionValueLegalEntity
from app.modules.ledger.services import (
    is_value_allowed_for_entity,
    load_financial_dimensions,
)
from tests.ledger.conftest import assert_error
from tests.ledger.csv_helpers import REF

BASE = "/financial-dimensions"
ENTITIES = ["BE01", "CH01", "FR01", "FR02", "LU01"]


def _values(client, dim, entity):
    r = client.get(f"{BASE}/{dim}/values", params={"legal_entity": entity})
    assert r.status_code == 200, r.text
    return [v["value"] for v in r.json()]


def test_c04_agencies_of_be01(client, loaded_dimensions):
    assert _values(client, "Agence", "BE01") == ["BRU", "LIE"]


def test_c04_agencies_of_fr01(client, loaded_dimensions):
    assert _values(client, "Agence", "FR01") == sorted(
        ["PAR", "LYO", "BOR", "LIL", "NAN", "MAR", "SIEGE"])


@pytest.mark.parametrize("entity,expected", [
    ("LU01", ["LUX"]), ("CH01", ["GEN", "LAU"]), ("FR02", ["TLS"])])
def test_c04_agencies_other_entities(client, loaded_dimensions, entity, expected):
    assert _values(client, "Agence", entity) == expected


def test_c04_interco_fr01_allowed_in_be01_not_in_fr01(client, db_session, loaded_dimensions):
    assert "FR01" in _values(client, "Interco", "BE01")
    assert "FR01" not in _values(client, "Interco", "FR01")
    assert is_value_allowed_for_entity(db_session, "Interco", "FR01", "BE01") is True
    assert is_value_allowed_for_entity(db_session, "Interco", "FR01", "FR01") is False


@pytest.mark.parametrize("entity", ENTITIES)
def test_c04_interco_999_everywhere_and_never_self(client, db_session, loaded_dimensions, entity):
    vals = _values(client, "Interco", entity)
    assert "999" in vals
    assert entity not in vals
    assert set(vals) == {"999"} | (set(ENTITIES) - {entity})
    assert is_value_allowed_for_entity(db_session, "Interco", "999", entity) is True


def test_c04_put_five_entities_makes_fr01_usable_in_fr01(client, db_session, loaded_dimensions):
    r = client.put(f"{BASE}/Interco/values/FR01/legal-entities", json=ENTITIES)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["legal_entities"]) == ENTITIES
    assert "FR01" in _values(client, "Interco", "FR01")
    assert is_value_allowed_for_entity(db_session, "Interco", "FR01", "FR01") is True


def test_c04_put_wrapped_form_accepted(client, loaded_dimensions):
    r = client.put(f"{BASE}/Interco/values/FR01/legal-entities",
                   json={"legal_entities": ["FR01", "BE01"]})
    assert r.status_code == 200
    assert sorted(r.json()["legal_entities"]) == ["BE01", "FR01"]


def test_c04_put_replaces_not_appends(client, loaded_dimensions):
    client.put(f"{BASE}/Agence/values/PAR/legal-entities", json=["BE01"])
    assert client.get(f"{BASE}/Agence/values/PAR").json()["legal_entities"] == ["BE01"]


def test_c04_put_empty_means_everywhere(client, db_session, loaded_dimensions):
    r = client.put(f"{BASE}/Interco/values/FR01/legal-entities", json=[])
    assert r.status_code == 200 and r.json()["legal_entities"] == []
    for ent in ENTITIES:
        assert "FR01" in _values(client, "Interco", ent)
    assert is_value_allowed_for_entity(db_session, "Interco", "FR01", "FR01") is True


def test_c04_put_unknown_entity_ref_unknown_nothing_changed(client, loaded_dimensions):
    r = client.put(f"{BASE}/Agence/values/PAR/legal-entities", json=["FR01", "XX99"])
    assert_error(r, 422, "REF-UNKNOWN", "legal_entities")
    assert client.get(f"{BASE}/Agence/values/PAR").json()["legal_entities"] == ["FR01"]


def test_c04_put_duplicated_entity_codes_tolerated_or_rejected_cleanly(client, loaded_dimensions):
    r = client.put(f"{BASE}/Agence/values/PAR/legal-entities", json=["FR01", "FR01"])
    assert r.status_code in (200, 422), r.text
    if r.status_code == 200:
        assert r.json()["legal_entities"] == ["FR01"]


def test_c04_value_without_restriction_usable_everywhere(client, db_session, loaded_dimensions):
    for ent in ENTITIES:
        assert is_value_allowed_for_entity(db_session, "NatureFlux", "ENC_CLI", ent) is True
        assert "ENC_CLI" in _values(client, "NatureFlux", ent)
        assert is_value_allowed_for_entity(db_session, "NatureReporting", "CA01", ent) is True


def test_c09_agency_par_not_allowed_in_be01(db_session, loaded_dimensions):
    assert is_value_allowed_for_entity(db_session, "Agence", "PAR", "BE01") is False
    assert is_value_allowed_for_entity(db_session, "Agence", "PAR", "FR01") is True
    assert is_value_allowed_for_entity(db_session, "Agence", "BRU", "BE01") is True


def test_c09_is_allowed_unknowns(db_session, loaded_dimensions):
    for args in (("Zzz", "PAR", "FR01"), ("Agence", "NOPE", "FR01"), ("Agence", "PAR", "XX99")):
        with pytest.raises(BusinessRuleViolation) as e:
            is_value_allowed_for_entity(db_session, *args)
        assert e.value.code == "REF-UNKNOWN"


def test_c05_reload_after_put_keeps_authorizations_and_reports_divergence(
    client, db_session, loaded_dimensions
):
    client.put(f"{BASE}/Interco/values/FR01/legal-entities", json=ENTITIES)
    s = load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert "Interco/FR01" in s["entity_authorization_divergences"]
    assert s["entity_authorization_divergences"] == ["Interco/FR01"]
    assert sorted(client.get(f"{BASE}/Interco/values/FR01").json()["legal_entities"]) == ENTITIES
    assert "FR01" in _values(client, "Interco", "FR01")
    assert s["entity_authorizations"]["created"] == 0


def test_c05_reload_after_put_empty_keeps_empty_and_reports_divergence(
    client, db_session, loaded_dimensions
):
    client.put(f"{BASE}/Interco/values/FR01/legal-entities", json=[])
    s = load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert "Interco/FR01" in s["entity_authorization_divergences"]
    assert client.get(f"{BASE}/Interco/values/FR01").json()["legal_entities"] == []
    n = db_session.scalar(select(func.count()).select_from(DimensionValueLegalEntity))
    assert n == 33 - 4


def test_c05_reload_after_restricting_agency_reports_it(client, db_session, loaded_dimensions):
    client.put(f"{BASE}/Agence/values/PAR/legal-entities", json=["FR01", "BE01"])
    s = load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert "Agence/PAR" in s["entity_authorization_divergences"]
    assert sorted(client.get(f"{BASE}/Agence/values/PAR").json()["legal_entities"]) == [
        "BE01", "FR01"]


def test_unique_authorization_pair(db_session, loaded_dimensions):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "insert into dimension_value_legal_entity (id, dimension_value_id,"
                " legal_entity_id, created_at, updated_at)"
                " select gen_random_uuid(), dimension_value_id, legal_entity_id, now(), now()"
                " from dimension_value_legal_entity limit 1"))
