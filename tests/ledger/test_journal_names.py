"""T-008 : noms de journaux, séquence de journal du ledger (RG-09)."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.foundation.conftest import assert_error


def _seq(client, entity="FR01", code="VCH-GEN"):
    r = client.post(f"/legal-entities/{entity}/number-sequences",
                    json={"code": code, "name": "Pièces", "prefix": "GEN-"})
    assert r.status_code == 201, r.text


def _journal(client, entity="FR01", code="GEN", seq="VCH-GEN", jtype="GENERAL"):
    return client.post(f"/legal-entities/{entity}/journal-names", json={
        "code": code, "description": "Journal général", "journal_type": jtype,
        "voucher_sequence": seq})


def test_c07_creation_journal_gen(client, ledgers_ready):
    _seq(client)
    r = _journal(client)
    assert r.status_code == 201, r.text
    assert r.json() == {"code": "GEN", "description": "Journal général",
                        "journal_type": "GENERAL", "voucher_sequence": "VCH-GEN",
                        "is_active": True}
    assert client.get("/legal-entities/FR01/journal-names/GEN").json()["code"] == "GEN"


def test_c07_doublon_409(client, ledgers_ready):
    _seq(client)
    assert _journal(client).status_code == 201
    assert_error(_journal(client), 409, "REF-DUPLICATE")


def test_c07_sequence_autre_entite_refusee(client, ledgers_ready):
    _seq(client, "BE01")
    assert_error(_journal(client, "FR01"), 422, "REF-INVALID", "voucher_sequence")


def test_c07_sequence_inconnue(client, ledgers_ready):
    assert_error(_journal(client, seq="NOPE"), 422, "REF-UNKNOWN", "voucher_sequence")


def test_c07_type_inconnu(client, ledgers_ready):
    _seq(client)
    assert_error(_journal(client, jtype="AP"), 422, "REF-INVALID", "journal_type")


@pytest.mark.parametrize("code", ["", "A" * 11])
def test_c07_code_invalide(client, ledgers_ready, code):
    _seq(client)
    assert_error(_journal(client, code=code), 422, "REF-INVALID", "code")


def test_c07_journal_404(client, ledgers_ready):
    assert_error(client.get("/legal-entities/FR01/journal-names/NOPE"), 404, "REF-NOT-FOUND")
    assert_error(client.get("/legal-entities/XX99/journal-names"), 404, "REF-NOT-FOUND")


def test_rg09_journal_meme_entite_cas_valide_et_sql(client, db_session, ledgers_ready):
    _seq(client, "FR01"); _seq(client, "BE01")
    assert _journal(client, "FR01").status_code == 201
    # Violation en SQL brut : la FK composite refuse une séquence d'une autre entité
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "UPDATE journal_name SET voucher_sequence_id = ("
                " SELECT s.id FROM number_sequence s JOIN legal_entity e ON e.id = s.legal_entity_id"
                " WHERE e.code = 'BE01' AND s.code = 'VCH-GEN')"))


def test_rg09_ledger_sequence_sql_autre_entite(client, db_session, ledgers_ready):
    _seq(client, "BE01")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "UPDATE ledger SET journal_sequence_id = ("
                " SELECT s.id FROM number_sequence s JOIN legal_entity e ON e.id = s.legal_entity_id"
                " WHERE e.code = 'BE01' AND s.code = 'VCH-GEN')"
                " WHERE legal_entity_id = (SELECT id FROM legal_entity WHERE code = 'FR01')"))


def test_rg09_patch_journal_sequence_autre_entite(client, ledgers_ready):
    _seq(client, "FR01"); _seq(client, "BE01", "ONLY-BE")
    _journal(client)
    r = client.patch("/legal-entities/FR01/journal-names/GEN", json={"voucher_sequence": "ONLY-BE"})
    assert_error(r, 422, "REF-INVALID", "voucher_sequence")
    _seq(client, "FR01", "AUTRE")
    r = client.patch("/legal-entities/FR01/journal-names/GEN", json={"voucher_sequence": "AUTRE"})
    assert r.status_code == 200 and r.json()["voucher_sequence"] == "AUTRE"
    r = client.patch("/legal-entities/FR01/journal-names/GEN", json={"voucher_sequence": "NOPE"})
    assert_error(r, 422, "REF-UNKNOWN", "voucher_sequence")


def test_patch_journal_description_active_et_filtre(client, ledgers_ready):
    _seq(client)
    _journal(client)
    _journal(client, code="OD")
    r = client.patch("/legal-entities/FR01/journal-names/OD",
                     json={"description": "Opérations diverses", "is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert [j["code"] for j in client.get("/legal-entities/FR01/journal-names").json()] == ["GEN", "OD"]
    act = client.get("/legal-entities/FR01/journal-names", params={"is_active": True}).json()
    assert [j["code"] for j in act] == ["GEN"]
    ina = client.get("/legal-entities/FR01/journal-names", params={"is_active": False}).json()
    assert [j["code"] for j in ina] == ["OD"]
    assert_error(client.patch("/legal-entities/FR01/journal-names/GEN", json={"description": " "}),
                 422, "REF-INVALID", "description")
    for field in ("code", "journal_type"):
        r = client.patch("/legal-entities/FR01/journal-names/GEN", json={field: "X"})
        assert_error(r, 422, "REF-INVALID", field)
    assert_error(client.patch("/legal-entities/FR01/journal-names/NOPE", json={"is_active": True}),
                 404, "REF-NOT-FOUND")


def test_c08_ledger_journal_sequence(client, ledgers_ready):
    _seq(client, "FR01", "JRN"); _seq(client, "BE01", "JRN-BE")
    assert client.get("/legal-entities/FR01/ledger").json()["journal_sequence"] is None
    r = client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": "JRN"})
    assert r.status_code == 200 and r.json()["journal_sequence"] == "JRN"
    assert r.json()["chart_of_accounts"] == "PCG-CABINET"
    assert client.get("/legal-entities/FR01/ledger").json()["journal_sequence"] == "JRN"


def test_rg09_c08_ledger_sequence_autre_entite_refusee(client, ledgers_ready):
    _seq(client, "BE01", "JRN-BE")
    r = client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": "JRN-BE"})
    assert_error(r, 422, "REF-INVALID", "journal_sequence")
    assert client.get("/legal-entities/FR01/ledger").json()["journal_sequence"] is None
    r = client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": "NOPE"})
    assert_error(r, 422, "REF-UNKNOWN", "journal_sequence")


def test_c08_ledger_champs_immuables(client, ledgers_ready):
    _seq(client, "FR01", "JRN")
    r = client.patch("/legal-entities/FR01/ledger", json={"chart_of_accounts": "AUTRE"})
    assert_error(r, 422, "REF-INVALID", "chart_of_accounts")
    r = client.patch("/legal-entities/FR01/ledger",
                     json={"journal_sequence": "JRN", "fiscal_calendar": "X"})
    assert_error(r, 422, "REF-INVALID", "fiscal_calendar")
    assert client.get("/legal-entities/FR01/ledger").json()["journal_sequence"] is None


def test_c08_ledger_retrait_sequence_et_404(client, ledgers_ready):
    _seq(client, "FR01", "JRN")
    client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": "JRN"})
    r = client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": None})
    assert r.status_code == 200 and r.json()["journal_sequence"] is None
    assert_error(client.patch("/legal-entities/XX99/ledger", json={"journal_sequence": None}),
                 404, "REF-NOT-FOUND")


def test_c09_deux_entites_journal_gen_et_sequence_independants(client, db_session, ledgers_ready):
    for ent in ("FR01", "BE01"):
        _seq(client, ent)
        assert _journal(client, ent).status_code == 201
    from tests.ledger.test_number_sequences import _id
    from app.modules.ledger.services import allocate_number
    assert allocate_number(db_session, _id(db_session, "FR01", "VCH-GEN")) == "GEN-000001"
    assert allocate_number(db_session, _id(db_session, "FR01", "VCH-GEN")) == "GEN-000002"
    assert allocate_number(db_session, _id(db_session, "BE01", "VCH-GEN")) == "GEN-000001"


def test_fixture_fr01_gen_journal(client, fr01_gen_journal):
    assert fr01_gen_journal["code"] == "GEN"
    assert client.get("/legal-entities/FR01/ledger").json()["journal_sequence"] == "JRN"
    assert client.get("/legal-entities/FR01/number-sequences/JRN").json()["preview"] == "J-000001"
