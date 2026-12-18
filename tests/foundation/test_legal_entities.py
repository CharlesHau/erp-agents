import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.errors import BusinessRuleViolation
from app.modules.foundation import services
from tests.foundation.conftest import assert_error

FR01 = {
    "code": "fr01",
    "name": "Cabinet France",
    "country_code": "fr",
    "accounting_currency": "eur",
}


def _valid(**over):
    return {**FR01, **over}


# --- Critère 1 : création ---------------------------------------------------

def test_c01_create_entity_normalizes_and_defaults(client, eur_chf):
    # Étant donné EUR / Quand on crée fr01 / Alors 201, valeurs normalisées, is_active true
    r = client.post("/legal-entities", json=FR01)
    assert r.status_code == 201, r.text
    assert r.json() == {
        "code": "FR01",
        "name": "Cabinet France",
        "country_code": "FR",
        "accounting_currency": "EUR",
        "is_active": True,
    }


def test_c01_single_char_code_accepted(client, eur_chf):
    r = client.post("/legal-entities", json=_valid(code="a"))
    assert r.status_code == 201
    assert r.json()["code"] == "A"


def test_c01_alphanumeric_4_char_code_accepted(client, eur_chf):
    r = client.post("/legal-entities", json=_valid(code="LU01"))
    assert r.status_code == 201
    assert r.json()["code"] == "LU01"


def test_c01_create_inactive_explicit(client, eur_chf):
    r = client.post("/legal-entities", json=_valid(is_active=False))
    assert r.status_code == 201
    assert r.json()["is_active"] is False


def test_c01_response_does_not_expose_uuid(client, eur_chf):
    r = client.post("/legal-entities", json=FR01)
    assert "id" not in r.json() and "accounting_currency_id" not in r.json()


# --- Critère 2 : doublon ----------------------------------------------------

def test_c02_duplicate_code_conflict(client, eur_chf, make_entity):
    make_entity("FR01")
    r = client.post("/legal-entities", json=_valid(name="Autre"))
    assert_error(r, 409, "REF-DUPLICATE")


def test_c02_duplicate_is_case_insensitive_and_leaves_original(client, eur_chf, make_entity):
    make_entity("FR01", name="Original")
    r = client.post("/legal-entities", json=_valid(code="Fr01", name="Autre"))
    assert_error(r, 409, "REF-DUPLICATE")
    assert client.get("/legal-entities/FR01").json()["name"] == "Original"
    assert len(client.get("/legal-entities").json()) == 1


# --- Critère 3 : formats invalides -----------------------------------------

@pytest.mark.parametrize("code", ["FR-1", "FR001", "", "  ", "É1"])
def test_c03_invalid_code(client, eur_chf, code):
    r = client.post("/legal-entities", json=_valid(code=code))
    assert_error(r, 422, "REF-INVALID", "code")


@pytest.mark.parametrize("country", ["FRA", "F1", "", "1F", "F"])
def test_c03_invalid_country(client, eur_chf, country):
    r = client.post("/legal-entities", json=_valid(country_code=country))
    assert_error(r, 422, "REF-INVALID", "country_code")


@pytest.mark.parametrize("name", ["", "   "])
def test_c03_empty_name(client, eur_chf, name):
    r = client.post("/legal-entities", json=_valid(name=name))
    assert_error(r, 422, "REF-INVALID", "name")


def test_c03_invalid_entity_not_persisted(client, eur_chf):
    client.post("/legal-entities", json=_valid(country_code="FRA"))
    assert client.get("/legal-entities").json() == []


# --- Critère 4 : devise inconnue -------------------------------------------

def test_c04_unknown_currency(client, eur_chf):
    r = client.post("/legal-entities", json=_valid(accounting_currency="XXX"))
    assert_error(r, 422, "REF-UNKNOWN", "accounting_currency")
    assert client.get("/legal-entities").json() == []


# --- Critère 5 : liste et filtre -------------------------------------------

def test_c05_list_sorted_by_code(client, eur_chf, make_entity):
    # Créées dans le désordre
    make_entity("LU01", accounting_currency="EUR", country_code="LU")
    make_entity("CH01", accounting_currency="CHF", country_code="CH")
    make_entity("FR01")
    r = client.get("/legal-entities")
    assert r.status_code == 200
    assert [e["code"] for e in r.json()] == ["CH01", "FR01", "LU01"]
    by_code = {e["code"]: e for e in r.json()}
    assert by_code["CH01"]["accounting_currency"] == "CHF"
    assert by_code["FR01"]["accounting_currency"] == "EUR"


def test_c05_filter_is_active(client, eur_chf, make_entity):
    make_entity("FR01")
    make_entity("CH01", accounting_currency="CHF", country_code="CH")
    assert client.patch("/legal-entities/CH01", json={"is_active": False}).status_code == 200
    off = client.get("/legal-entities", params={"is_active": "false"})
    assert [e["code"] for e in off.json()] == ["CH01"]
    on = client.get("/legal-entities", params={"is_active": "true"})
    assert [e["code"] for e in on.json()] == ["FR01"]
    assert [e["code"] for e in client.get("/legal-entities").json()] == ["CH01", "FR01"]


def test_c05_list_empty(client):
    r = client.get("/legal-entities")
    assert r.status_code == 200 and r.json() == []


# --- Critère 6 : modification ----------------------------------------------

def test_c06_patch_changes_name_country_active(client, eur_chf, make_entity):
    make_entity("FR01")
    r = client.patch(
        "/legal-entities/FR01",
        json={"name": "Nouveau nom", "country_code": "be", "is_active": False},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {
        "code": "FR01",
        "name": "Nouveau nom",
        "country_code": "BE",
        "accounting_currency": "EUR",
        "is_active": False,
    }
    assert client.get("/legal-entities/FR01").json() == r.json()


def test_c06_patch_lowercase_code_in_url(client, eur_chf, make_entity):
    make_entity("FR01")
    r = client.patch("/legal-entities/fr01", json={"name": "X"})
    assert r.status_code == 200 and r.json()["code"] == "FR01"


def test_c06_partial_patch_leaves_other_fields(client, eur_chf, make_entity):
    make_entity("FR01", name="Cabinet France", country_code="FR")
    r = client.patch("/legal-entities/FR01", json={"name": "Renommé"})
    assert r.status_code == 200
    assert r.json() == {
        "code": "FR01",
        "name": "Renommé",
        "country_code": "FR",
        "accounting_currency": "EUR",
        "is_active": True,
    }


def test_c06_empty_patch_is_noop(client, eur_chf, make_entity):
    before = make_entity("FR01")
    r = client.patch("/legal-entities/FR01", json={})
    assert r.status_code == 200 and r.json() == before


def test_c06_reactivate(client, eur_chf, make_entity):
    make_entity("FR01", is_active=False)
    r = client.patch("/legal-entities/FR01", json={"is_active": True})
    assert r.json()["is_active"] is True


@pytest.mark.parametrize("value", ["EUR", "CHF", "eur", None])
def test_c06_patch_accounting_currency_refused_and_nothing_changed(
    client, eur_chf, make_entity, value
):
    before = make_entity("FR01")
    r = client.patch(
        "/legal-entities/FR01",
        json={"accounting_currency": value, "name": "Piraté", "is_active": False},
    )
    assert_error(r, 422, "REF-INVALID", "accounting_currency")
    assert client.get("/legal-entities/FR01").json() == before


def test_c06_invalid_patch_has_no_effect_on_other_fields(client, eur_chf, make_entity):
    before = make_entity("FR01")
    r = client.patch(
        "/legal-entities/FR01",
        json={"name": "Changé", "country_code": "F1", "is_active": False},
    )
    assert_error(r, 422, "REF-INVALID", "country_code")
    assert client.get("/legal-entities/FR01").json() == before


def test_c06_patch_empty_name_refused(client, eur_chf, make_entity):
    before = make_entity("FR01")
    r = client.patch("/legal-entities/FR01", json={"name": "  "})
    assert_error(r, 422, "REF-INVALID", "name")
    assert client.get("/legal-entities/FR01").json() == before


def test_c06_patch_unknown_entity(client):
    r = client.patch("/legal-entities/ZZ99", json={"name": "X"})
    assert_error(r, 404, "REF-NOT-FOUND", "code")


# --- Critère 7 : absence ---------------------------------------------------

def test_c07_read_unknown_entity_404(client, eur_chf):
    r = client.get("/legal-entities/ZZ99")
    assert_error(r, 404, "REF-NOT-FOUND", "code")


def test_c07_read_existing_entity(client, eur_chf, make_entity):
    make_entity("CH01", accounting_currency="CHF", country_code="CH")
    r = client.get("/legal-entities/ch01")
    assert r.status_code == 200
    assert r.json()["code"] == "CH01" and r.json()["accounting_currency"] == "CHF"


# --- Critère 8 : services réutilisables ------------------------------------

def test_c08_get_accounting_currency(client, db_session, eur_chf, make_entity):
    make_entity("CH01", accounting_currency="CHF", country_code="CH")
    cur = services.get_accounting_currency(db_session, "CH01")
    assert cur.code == "CHF" and cur.decimals == 2


def test_c08_get_accounting_currency_zero_decimals(client, db_session, make_currency, make_entity):
    make_currency("JPY", "Yen", 0)
    make_entity("JP01", country_code="JP", accounting_currency="JPY")
    assert services.get_accounting_currency(db_session, "jp01").decimals == 0


def test_c08_get_legal_entity_ok(client, db_session, eur_chf, make_entity):
    make_entity("FR01")
    assert services.get_legal_entity(db_session, "FR01").code == "FR01"


def test_c08_get_legal_entity_unknown_raises_ref_unknown(db_session):
    with pytest.raises(BusinessRuleViolation) as exc:
        services.get_legal_entity(db_session, "ZZ99")
    assert exc.value.code == "REF-UNKNOWN"
    assert exc.value.status_code == 422
    assert exc.value.field


def test_c08_get_accounting_currency_unknown_entity(db_session):
    with pytest.raises(BusinessRuleViolation) as exc:
        services.get_accounting_currency(db_session, "ZZ99")
    assert exc.value.code == "REF-UNKNOWN"


# --- Critère 9 : intégrité en base -----------------------------------------

def test_c09_cannot_delete_currency_used_by_entity(client, db_session, eur_chf, make_entity):
    make_entity("FR01")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("DELETE FROM currency WHERE code = 'EUR'"))
    # La devise est toujours là
    assert client.get("/currencies/EUR").status_code == 200


def test_c09_unused_currency_can_be_deleted(client, db_session, eur_chf, make_entity):
    # Contre-épreuve : la contrainte ne bloque que les devises référencées
    make_entity("FR01")
    with db_session.begin_nested():
        db_session.execute(text("DELETE FROM currency WHERE code = 'CHF'"))
    assert client.get("/currencies/CHF").status_code == 404


def test_c09_fk_has_no_cascade(db_session):
    rule = db_session.execute(
        text(
            "SELECT rc.delete_rule FROM information_schema.referential_constraints rc "
            "JOIN information_schema.table_constraints tc "
            "ON tc.constraint_name = rc.constraint_name "
            "WHERE tc.table_name = 'legal_entity' AND tc.constraint_type = 'FOREIGN KEY'"
        )
    ).scalars().all()
    assert rule and all(r in ("NO ACTION", "RESTRICT") for r in rule)


# --- Contrôles en base ------------------------------------------------------

def test_db_unique_constraint_named(db_session):
    names = db_session.execute(
        text(
            "SELECT constraint_name FROM information_schema.table_constraints "
            "WHERE table_name = 'legal_entity' AND constraint_type = 'UNIQUE'"
        )
    ).scalars().all()
    assert "uq_legal_entity_code" in names


def test_db_unique_code_enforced_below_service(client, db_session, eur_chf, make_entity):
    make_entity("FR01")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text(
                    "INSERT INTO legal_entity (id, code, name, country_code, accounting_currency_id, "
                    "is_active, created_at, updated_at) "
                    "SELECT gen_random_uuid(), 'FR01', 'Dup', 'FR', id, true, now(), now() "
                    "FROM currency WHERE code = 'EUR'"
                )
            )


def test_db_not_null_columns(db_session):
    rows = db_session.execute(
        text(
            "SELECT column_name, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'legal_entity'"
        )
    ).all()
    nullable = {c for c, n in rows if n == "YES"}
    assert nullable == set(), nullable


# --- Critère 10 : migration -------------------------------------------------
