"""T-010 : numéros de document (RG-08), séquences continue / non continue, ordre, dry_run."""
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.foundation.models import Currency, LegalEntity
from app.modules.ledger.models import NumberSequence
from app.modules.ledger.services import allocate_number, allocate_number_detached
from tests.ledger.conftest import assert_error
from tests.ledger.posting_helpers import (
    cash, entries, error_codes, errors, journal_status, new_draft, piece, post, rev,
)

SEQ_URL = "/legal-entities/FR01/number-sequences/VCH-GEN"


def vouchers(resp):
    assert resp.status_code == 200, resp.text
    return [v["voucher"] for v in resp.json()["vouchers"]]


# --- Critère 2 : numéros --------------------------------------------------------

def test_c02_second_journal_deux_pieces_numeros_consecutifs(client, fr01_ready_to_post):
    assert vouchers(post(client, fr01_ready_to_post["number"])) == ["GEN-000001"]
    n = new_draft(client, [*piece("P1"), *piece("P2")])
    assert vouchers(post(client, n)) == ["GEN-000002", "GEN-000003"]


def test_c02_ordre_par_date_puis_voucher_group(client, fr01_ready_to_post):
    n = new_draft(client, [
        *piece("Z", date="2026-07-10"), *piece("B", date="2026-07-20"),
        *piece("A", date="2026-07-20"), *piece("C", date="2026-07-05")])
    r = post(client, n)
    got = [(v["voucher"], v["accounting_date"]) for v in r.json()["vouchers"]]
    assert got == [("GEN-000001", "2026-07-05"), ("GEN-000002", "2026-07-10"),
                   ("GEN-000003", "2026-07-20"), ("GEN-000004", "2026-07-20")]
    # À date égale, A avant B : retrouvé via les lignes validées
    by_voucher = {v["voucher"]: v for v in r.json()["vouchers"]}
    assert by_voucher["GEN-000003"]["lines"][0]["transaction_amount"] == "-100.00"


def test_c02_ordre_a_date_egale_selon_le_groupe(client, fr01_ready_to_post):
    n = new_draft(client, [*piece("B", amount="20.00"), *piece("A", amount="10.00")])
    r = post(client, n)
    amounts = {v["voucher"]: v["lines"][1]["accounting_amount"] for v in r.json()["vouchers"]}
    assert amounts == {"GEN-000001": "10.00", "GEN-000002": "20.00"}


def test_c02_echec_ne_consomme_aucun_numero_sequence_continue(client, fr01_ready_to_post):
    bad = new_draft(client, [*piece("A"), rev("1.00", voucher_group="B"),
                             cash("1.01", voucher_group="B")])
    assert error_codes(post(client, bad)) == ["RG-01"]
    assert journal_status(client, bad) == "DRAFT"
    good = new_draft(client, piece("P1"))
    assert vouchers(post(client, good)) == ["GEN-000001"]


def test_c02_sequence_non_continue_validation_nominale(client, fr01_ready_to_post):
    r = client.patch(SEQ_URL, json={"is_continuous": False})
    assert r.status_code == 200 and r.json()["is_continuous"] is False
    assert vouchers(post(client, fr01_ready_to_post["number"])) == ["GEN-000001"]
    n = new_draft(client, [*piece("P1"), *piece("P2")])
    assert vouchers(post(client, n)) == ["GEN-000002", "GEN-000003"]
    assert client.get(SEQ_URL).json()["is_continuous"] is False


def test_c02_sequence_non_continue_echec_de_controle_ne_consomme_rien(client,
                                                                      fr01_ready_to_post):
    """Les contrôles précèdent toute attribution : même non continue, une validation refusée
    par les règles comptables ne consomme pas de numéro (le trou n'apparaît qu'en cas
    d'échec après l'attribution, cf. test de séquence détachée)."""
    client.patch(SEQ_URL, json={"is_continuous": False})
    bad = new_draft(client, [rev("1.00"), cash("1.01")])
    assert error_codes(post(client, bad)) == ["RG-01"]
    good = new_draft(client, piece("P1"))
    assert vouchers(post(client, good)) == ["GEN-000001"]


def test_c02_is_continuous_modifiable_avant_la_premiere_attribution_seulement(
        client, fr01_ready_to_post):
    r = client.patch(SEQ_URL, json={"is_continuous": False})
    assert r.status_code == 200
    r = client.patch(SEQ_URL, json={"is_continuous": True})
    assert r.status_code == 200 and r.json()["is_continuous"] is True
    assert post(client, fr01_ready_to_post["number"]).status_code == 200
    assert_error(client.patch(SEQ_URL, json={"is_continuous": False}), 422, "REF-INVALID",
                 "is_continuous")
    # valeur identique : accepté
    assert client.patch(SEQ_URL, json={"is_continuous": True}).status_code == 200


def test_c02_is_continuous_defaut_vrai(client, fr01_ready_to_post):
    assert client.get(SEQ_URL).json()["is_continuous"] is True


# --- Trou d'une séquence non continue : vraie connexion séparée ---------------------

@pytest.fixture
def real_sequence(engine):
    suffix = uuid.uuid4().hex[:6].upper()
    setup = Session(bind=engine)
    try:
        cur = Currency(code="ZY" + suffix[:1], name="Test trou", decimals=2)
        setup.add(cur)
        setup.flush()
        ent = LegalEntity(code="ZY" + suffix[1:3], name="Trou", country_code="FR",
                          accounting_currency_id=cur.id)
        setup.add(ent)
        setup.flush()
        seq = NumberSequence(legal_entity_id=ent.id, code="HOLE", name="Trou", prefix="H-",
                             padding=4, is_continuous=False)
        setup.add(seq)
        setup.commit()
        ids = dict(cur=cur.id, ent=ent.id, seq=seq.id)
    finally:
        setup.close()
    yield ids
    with engine.begin() as c:
        c.execute(text("DELETE FROM number_sequence WHERE id = :i"), {"i": ids["seq"]})
        c.execute(text("DELETE FROM legal_entity WHERE id = :i"), {"i": ids["ent"]})
        c.execute(text("DELETE FROM currency WHERE id = :i"), {"i": ids["cur"]})


def _next_number(engine, seq_id):
    with engine.connect() as c:
        return c.execute(text("SELECT next_number FROM number_sequence WHERE id = :i"),
                         {"i": seq_id}).scalar()


def test_c02_sequence_non_continue_le_numero_reste_consomme_apres_rollback(engine,
                                                                          real_sequence):
    seq_id = real_sequence["seq"]
    caller = Session(bind=engine)  # get_bind() -> engine : l'attribution détachée est séparée
    try:
        number = allocate_number_detached(caller, seq_id)
        assert number == "H-0001"
        caller.rollback()  # l'appelant échoue ensuite
    finally:
        caller.close()
    assert _next_number(engine, seq_id) == 2  # numéro consommé : trou admis
    caller = Session(bind=engine)
    try:
        assert allocate_number_detached(caller, seq_id) == "H-0002"
        caller.commit()
    finally:
        caller.close()


def test_c02_sequence_continue_le_numero_est_rendu_apres_rollback(engine, real_sequence):
    seq_id = real_sequence["seq"]
    caller = Session(bind=engine)
    try:
        assert allocate_number(caller, seq_id) == "H-0001"
        caller.rollback()
    finally:
        caller.close()
    assert _next_number(engine, seq_id) == 1  # aucun trou
    caller = Session(bind=engine)
    try:
        assert allocate_number(caller, seq_id) == "H-0001"
        caller.rollback()
    finally:
        caller.close()


# --- RG-08 -----------------------------------------------------------------------

def test_rg08_format_parametrable(client, fr01_ready_to_post):
    r = client.patch(SEQ_URL, json={"prefix": "OD", "padding": 5})
    assert r.status_code == 200, r.text
    assert vouchers(post(client, fr01_ready_to_post["number"])) == ["OD00001"]
    got = client.get("/legal-entities/FR01/vouchers/OD00001")
    assert got.status_code == 200


def test_rg08_unicite_par_entite_en_base(client, db_session, fr01_ready_to_post):
    post(client, fr01_ready_to_post["number"])
    with pytest.raises(IntegrityError) as exc:
        with db_session.begin_nested():
            db_session.execute(text(
                "INSERT INTO general_journal_entry (id, legal_entity_id, voucher, "
                "accounting_date, fiscal_period_id, journal_header_id, journal_name_id, "
                "transaction_type, posted_at) SELECT gen_random_uuid(), legal_entity_id, "
                "voucher, accounting_date, fiscal_period_id, journal_header_id, "
                "journal_name_id, transaction_type, posted_at FROM general_journal_entry"))
    assert "voucher" in str(exc.value)


def test_rg08_meme_numero_dans_deux_entites_autorise(client, fr01_ready_to_post):
    assert vouchers(post(client, fr01_ready_to_post["number"])) == ["GEN-000001"]
    for code, name in (("VCH-GEN", "Pièces"), ("JRN", "Journaux")):
        r = client.post("/legal-entities/FR02/number-sequences",
                        json={"code": code, "name": name,
                              "prefix": "GEN-" if code == "VCH-GEN" else "J-"})
        assert r.status_code == 201, r.text
    assert client.patch("/legal-entities/FR02/ledger",
                        json={"journal_sequence": "JRN"}).status_code == 200
    r = client.post("/legal-entities/FR02/journal-names",
                    json={"code": "GEN", "description": "Général", "journal_type": "GENERAL",
                          "voucher_sequence": "VCH-GEN"})
    assert r.status_code == 201, r.text
    assert client.patch("/legal-entities/FR02/period-statuses/JUL-JUN/2026-2027/1",
                        json={"status": "OPEN"}).status_code == 200
    n = new_draft(client, [
        {"account": "706100", "credit": "5.00",
         "dimensions": {"Agence": "TLS", "TypeMission": "CO_TEN"}},
        {"account": "530000", "debit": "5.00",
         "dimensions": {"Agence": "TLS", "NatureFlux": "ENC_CLI"}}], entity="FR02")
    assert vouchers(post(client, n, entity="FR02")) == ["GEN-000001"]
    # une pièce n'est lisible que dans son entité
    assert client.get("/legal-entities/FR02/vouchers/GEN-000001").json()["lines"][0][
        "display_value"].startswith("706100-TLS")
    assert len(entries(client, "FR01")) == 1 and len(entries(client, "FR02")) == 1


# --- RG-08 : collision de numéro entre deux séquences de même préfixe --------------

def _second_gen_journal(client, continuous=True):
    """Journal GEN2 dont la séquence VCH-GEN2 a aussi le préfixe `GEN-` (donc produit
    `GEN-000001`, déjà pris par GEN une fois la première pièce validée)."""
    r = client.post("/legal-entities/FR01/number-sequences",
                    json={"code": "VCH-GEN2", "name": "Pièces 2", "prefix": "GEN-"})
    assert r.status_code == 201, r.text
    if not continuous:
        r = client.patch("/legal-entities/FR01/number-sequences/VCH-GEN2",
                         json={"is_continuous": False})
        assert r.status_code == 200, r.text
    r = client.post("/legal-entities/FR01/journal-names",
                    json={"code": "GEN2", "description": "Général 2", "journal_type": "GENERAL",
                          "voucher_sequence": "VCH-GEN2"})
    assert r.status_code == 201, r.text


def test_rg08_collision_detectee_au_controle(client, fr01_ready_to_post):
    assert vouchers(post(client, fr01_ready_to_post["number"])) == ["GEN-000001"]
    _second_gen_journal(client)
    n = new_draft(client, piece("P1"), journal_name="GEN2")
    errs = post(client, n)
    assert error_codes(errs) == ["RG-08"]
    assert "GEN-000001" in errs.json()["errors"][0]["message"]
    assert "VCH-GEN2" in errs.json()["errors"][0]["message"]
    assert journal_status(client, n) == "DRAFT"


@pytest.mark.parametrize("continuous", [True, False])
def test_rg08_collision_a_l_ecriture_violation_metier_et_non_500(
        client, db_session, fr01_ready_to_post, monkeypatch, continuous):
    """Le contrôle préalable est neutralisé pour simuler une collision survenant après lui
    (course entre deux validations) : l'IntegrityError d'unicité (entité, voucher) est
    traduite en RG-08 (422), toute l'écriture est annulée et le journal reste DRAFT."""
    from app.modules.ledger import posting

    assert vouchers(post(client, fr01_ready_to_post["number"])) == ["GEN-000001"]
    _second_gen_journal(client, continuous)
    n = new_draft(client, piece("P1"), journal_name="GEN2")
    monkeypatch.setattr(posting, "_check_sequence", lambda *a, **k: None)
    r = post(client, n)
    errs = errors(r)
    assert [c for c, _ in errs] == ["RG-08"]
    assert "GEN-000001" in errs[0][1] and "VCH-GEN2" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"
    assert db_session.execute(text(
        "SELECT count(*) FROM general_journal_entry")).scalar() == 1
    # séquence continue : le numéro tenté est rendu ; non continue : il reste consommé.
    nxt = db_session.execute(text(
        "SELECT next_number FROM number_sequence WHERE code = 'VCH-GEN2'")).scalar()
    assert nxt == (1 if continuous else 2)


# --- Critère 9 : validation à blanc --------------------------------------------------

def test_c09_dry_run_pieces_prevues_sans_effet(client, db_session, fr01_ready_to_post):
    n = fr01_ready_to_post["number"]
    r = post(client, n, dry_run=True)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dry_run"] is True and body["status"] == "DRAFT"
    v = body["vouchers"][0]
    assert v["voucher"] == "GEN-000001" and v["provisional"] is True
    assert v["period"]["number"] == 1 and v["posted_at"] is None
    assert [ln["accounting_amount"] for ln in v["lines"]] == ["-1000.00", "1000.00"]
    assert journal_status(client, n) == "DRAFT"
    assert entries(client) == []
    assert db_session.execute(text(
        "SELECT next_number FROM number_sequence WHERE code = 'VCH-GEN'")).scalar() == 1
    # un second dry_run donne le même résultat
    r2 = post(client, n, dry_run=True)
    assert r2.json() == body
    # la validation réelle attribue bien le numéro annoncé
    assert vouchers(post(client, n)) == ["GEN-000001"]


def test_c09_dry_run_numeros_previsionnels_consecutifs(client, fr01_ready_to_post):
    n = new_draft(client, [*piece("A"), *piece("B"), *piece("C")])
    r = post(client, n, dry_run=True)
    assert [v["voucher"] for v in r.json()["vouchers"]] == [
        "GEN-000001", "GEN-000002", "GEN-000003"]
    assert all(v["provisional"] for v in r.json()["vouchers"])


def test_c09_dry_run_remonte_les_violations(client, fr01_ready_to_post):
    n = new_draft(client, [rev("1.00"), cash("1.01")])
    assert error_codes(post(client, n, dry_run=True)) == ["RG-01"]


def test_c09_dry_run_sequence_non_continue_ne_consomme_rien(client, db_session,
                                                            fr01_ready_to_post):
    client.patch(SEQ_URL, json={"is_continuous": False})
    post(client, fr01_ready_to_post["number"], dry_run=True)
    assert client.get(SEQ_URL).json()["is_continuous"] is False  # toujours modifiable
    assert db_session.execute(text(
        "SELECT next_number FROM number_sequence WHERE code = 'VCH-GEN'")).scalar() == 1


def test_c09_dry_run_n_ecrit_rien_sur_journal_deja_valide(client, fr01_ready_to_post):
    n = fr01_ready_to_post["number"]
    post(client, n)
    assert_error(post(client, n, dry_run=True), 422, "REF-INVALID")


def test_rg08_sequence_inactive_refusee(client, fr01_ready_to_post):
    assert client.patch(SEQ_URL, json={"is_active": False}).status_code == 200
    r = post(client, fr01_ready_to_post["number"])
    assert r.status_code == 422
    assert journal_status(client, fr01_ready_to_post["number"]) == "DRAFT"


def test_rg08_piece_validee_unique_par_journal_et_pas_de_reattribution(client,
                                                                       fr01_ready_to_post):
    n = fr01_ready_to_post["number"]
    assert vouchers(post(client, n)) == ["GEN-000001"]
    r = post(client, n)
    assert_error(r, 422, "REF-INVALID")
    assert len(entries(client)) == 1
    n2 = new_draft(client, piece("P1"))
    assert vouchers(post(client, n2)) == ["GEN-000002"]

