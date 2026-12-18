"""T-008 : séquences de numérotation (RG-08)."""
import threading
import time
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.foundation.models import Currency, LegalEntity
from app.modules.ledger.models import NumberSequence
from app.modules.ledger.services import allocate_number, preview_next_number
from tests.foundation.conftest import assert_error


def _seq(client, entity="FR01", code="VCH-GEN", **kw):
    body = {"code": code, "name": "Pièces", "prefix": "GEN-", **kw}
    return client.post(f"/legal-entities/{entity}/number-sequences", json=body)


def _id(db_session, entity, code):
    return db_session.scalar(
        select(NumberSequence.id).join(LegalEntity).where(
            LegalEntity.code == entity, NumberSequence.code == code)
    )


def test_c01_allocation_sequentielle_et_preview(client, db_session, ledgers_ready):
    # Étant donné une séquence VCH-GEN (GEN-, 6 chiffres) pour FR01
    r = _seq(client)
    assert r.status_code == 201, r.text
    assert r.json()["preview"] == "GEN-000001"
    sid = _id(db_session, "FR01", "VCH-GEN")
    # Quand trois attributions
    got = [allocate_number(db_session, sid) for _ in range(3)]
    # Alors
    assert got == ["GEN-000001", "GEN-000002", "GEN-000003"]
    body = client.get("/legal-entities/FR01/number-sequences/VCH-GEN").json()
    assert body["preview"] == "GEN-000004"
    assert body["next_number"] == 4 and body["last_allocated"] == 3
    assert preview_next_number(db_session, sid) == "GEN-000004"
    assert preview_next_number(db_session, sid) == "GEN-000004"  # sans effet


def test_rg08_c02_sans_trou_savepoint_annule(client, db_session, ledgers_ready):
    _seq(client)
    sid = _id(db_session, "FR01", "VCH-GEN")
    assert allocate_number(db_session, sid) == "GEN-000001"
    sp = db_session.begin_nested()
    assert allocate_number(db_session, sid) == "GEN-000002"
    sp.rollback()
    # la transaction annulée n'a rien consommé
    assert allocate_number(db_session, sid) == "GEN-000002"
    assert allocate_number(db_session, sid) == "GEN-000003"


def test_rg08_unicite_des_numeros(client, db_session, ledgers_ready):
    _seq(client)
    sid = _id(db_session, "FR01", "VCH-GEN")
    nums = [allocate_number(db_session, sid) for _ in range(20)]
    assert len(set(nums)) == 20


def test_c03_concurrence_deux_connexions(engine):
    """Deux connexions réelles : la seconde attend le verrou de la première."""
    suffix = uuid.uuid4().hex[:6].upper()
    cur_code, ent_code = "ZZZ", "ZZ" + suffix[:2]
    ids = {}
    setup = Session(bind=engine)
    try:
        cur = Currency(code=cur_code, name="Test concurrence", decimals=2)
        setup.add(cur)
        setup.flush()
        ent = LegalEntity(code=ent_code, name="Concurrence", country_code="FR",
                          accounting_currency_id=cur.id)
        setup.add(ent)
        setup.flush()
        seq = NumberSequence(legal_entity_id=ent.id, code="CONC", name="Conc", prefix="C-",
                             padding=4)
        setup.add(seq)
        setup.commit()
        ids.update(cur=cur.id, ent=ent.id, seq=seq.id)
    finally:
        setup.close()

    conn_a, conn_b, conn_mon = engine.connect(), engine.connect(), engine.connect()
    sess_a, sess_b = Session(bind=conn_a), Session(bind=conn_b)
    result, errors = {}, []
    try:
        result["a"] = allocate_number(sess_a, ids["seq"])  # verrou tenu, non validé

        def worker():
            try:
                result["b"] = allocate_number(sess_b, ids["seq"])
                sess_b.commit()
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        # attendre que la seconde soit réellement bloquée sur un verrou
        blocked = False
        for _ in range(100):
            n = conn_mon.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                "AND datname = current_database()")).scalar()
            conn_mon.rollback()
            if n:
                blocked = True
                break
            time.sleep(0.05)
        assert blocked, "la seconde attribution ne semble pas attendre le verrou"
        assert "b" not in result
        sess_a.commit()
        t.join(timeout=10)
        assert not t.is_alive(), "timeout : la seconde attribution est restée bloquée"
        assert not errors, errors
        assert result == {"a": "C-0001", "b": "C-0002"}
    finally:
        sess_a.rollback(); sess_b.rollback()
        sess_a.close(); sess_b.close()
        conn_a.close(); conn_b.close(); conn_mon.close()
        with engine.begin() as c:
            c.execute(text("DELETE FROM number_sequence WHERE id = :i"), {"i": ids["seq"]})
            c.execute(text("DELETE FROM legal_entity WHERE id = :i"), {"i": ids["ent"]})
            c.execute(text("DELETE FROM currency WHERE id = :i"), {"i": ids["cur"]})


def test_c04_next_number_a_la_hausse_seulement(client, ledgers_ready):
    _seq(client, next_number=10)
    url = "/legal-entities/FR01/number-sequences/VCH-GEN"
    r = client.patch(url, json={"next_number": 50})
    assert r.status_code == 200 and r.json()["next_number"] == 50
    assert r.json()["preview"] == "GEN-000050"
    r = client.patch(url, json={"next_number": 20})
    assert_error(r, 422, "REF-INVALID", "next_number")
    assert client.get(url).json()["next_number"] == 50


def test_rg08_next_number_ne_recule_jamais_meme_valeur_haute(client, ledgers_ready):
    _seq(client)
    r = client.patch("/legal-entities/FR01/number-sequences/VCH-GEN", json={"next_number": 0})
    assert_error(r, 422, "REF-INVALID", "next_number")


def test_c04_prefix_modifiable_avant_attribution_refuse_apres(client, db_session, ledgers_ready):
    _seq(client)
    url = "/legal-entities/FR01/number-sequences/VCH-GEN"
    r = client.patch(url, json={"prefix": "OD-", "padding": 8})
    assert r.status_code == 200 and r.json()["preview"] == "OD-00000001"
    allocate_number(db_session, _id(db_session, "FR01", "VCH-GEN"))
    assert_error(client.patch(url, json={"prefix": "XX-"}), 422, "REF-INVALID", "prefix")
    assert_error(client.patch(url, json={"padding": 9}), 422, "REF-INVALID", "padding")
    # valeurs identiques : pas de changement, accepté
    assert client.patch(url, json={"prefix": "OD-"}).status_code == 200
    # name et next_number restent modifiables
    assert client.patch(url, json={"name": "Autre", "next_number": 10}).status_code == 200


def test_c05_epuisement(client, db_session, ledgers_ready):
    _seq(client, prefix="", padding=2, next_number=99)
    sid = _id(db_session, "FR01", "VCH-GEN")
    assert allocate_number(db_session, sid) == "99"
    with pytest.raises(Exception) as exc:
        allocate_number(db_session, sid)
    assert exc.value.code == "REF-INVALID"
    # pas de numéro plus long consommé
    body = client.get("/legal-entities/FR01/number-sequences/VCH-GEN").json()
    assert body["next_number"] == 100 and body["last_allocated"] == 99
    assert body["preview"] is None  # GET d'une séquence épuisée


def test_c05_next_number_trop_long_refuse_a_l_attribution(client, db_session, ledgers_ready):
    r = _seq(client, prefix="", padding=2, next_number=500)
    assert r.status_code == 201  # accepté à la création
    with pytest.raises(Exception) as exc:
        allocate_number(db_session, _id(db_session, "FR01", "VCH-GEN"))
    assert exc.value.code == "REF-INVALID"


def test_c06_sequence_inactive_refusee(client, db_session, ledgers_ready):
    _seq(client, is_active=False)
    sid = _id(db_session, "FR01", "VCH-GEN")
    with pytest.raises(Exception) as exc:
        allocate_number(db_session, sid)
    assert exc.value.code == "REF-INVALID"
    # réactivée : attribution possible
    client.patch("/legal-entities/FR01/number-sequences/VCH-GEN", json={"is_active": True})
    assert allocate_number(db_session, sid) == "GEN-000001"


def test_allocate_sequence_inconnue(db_session, ledgers_ready):
    with pytest.raises(Exception) as exc:
        allocate_number(db_session, uuid.uuid4())
    assert exc.value.code == "REF-UNKNOWN"


def test_c09_sequences_independantes_par_entite(client, db_session, ledgers_ready):
    assert _seq(client, "FR01").status_code == 201
    assert _seq(client, "BE01").status_code == 201
    a = allocate_number(db_session, _id(db_session, "FR01", "VCH-GEN"))
    allocate_number(db_session, _id(db_session, "FR01", "VCH-GEN"))
    b = allocate_number(db_session, _id(db_session, "BE01", "VCH-GEN"))
    assert a == b == "GEN-000001"


# --- validation de la création / API ---------------------------------------

def test_creation_doublon_409(client, ledgers_ready):
    assert _seq(client).status_code == 201
    assert_error(_seq(client), 409, "REF-DUPLICATE")
    assert_error(_seq(client, code="vch-gen"), 409, "REF-DUPLICATE")  # normalisation


@pytest.mark.parametrize("body,field", [
    ({"code": "", "name": "x"}, "code"),
    ({"code": "A" * 21, "name": "x"}, "code"),
    ({"code": "S1", "name": ""}, "name"),
    ({"code": "S1", "name": "x", "prefix": "ab c"}, "prefix"),
    ({"code": "S1", "name": "x", "prefix": "A" * 11}, "prefix"),
    ({"code": "S1", "name": "x", "padding": 0}, "padding"),
    ({"code": "S1", "name": "x", "padding": 13}, "padding"),
    ({"code": "S1", "name": "x", "next_number": 0}, "next_number"),
])
def test_creation_invalide(client, ledgers_ready, body, field):
    r = client.post("/legal-entities/FR01/number-sequences", json=body)
    assert_error(r, 422, "REF-INVALID", field)


def test_creation_bornes_valides(client, ledgers_ready):
    for i, (prefix, padding) in enumerate((("", 1), ("A" * 10, 12), ("a_b-9", 6))):
        r = client.post("/legal-entities/FR01/number-sequences",
                        json={"code": f"S{i}", "name": "x", "prefix": prefix, "padding": padding})
        assert r.status_code == 201, r.text
    assert client.get("/legal-entities/FR01/number-sequences/S2").json()["prefix"] == "A_B-9"


def test_lecture_liste_et_404(client, ledgers_ready):
    _seq(client, code="B"); _seq(client, code="A")
    assert [s["code"] for s in client.get("/legal-entities/FR01/number-sequences").json()] == ["A", "B"]
    assert client.get("/legal-entities/BE01/number-sequences").json() == []
    assert_error(client.get("/legal-entities/FR01/number-sequences/NOPE"), 404, "REF-NOT-FOUND")
    assert_error(client.get("/legal-entities/XX99/number-sequences"), 404, "REF-NOT-FOUND")
    assert_error(client.patch("/legal-entities/FR01/number-sequences/NOPE", json={"name": "x"}),
                 404, "REF-NOT-FOUND")
    # une séquence d'une autre entité n'est pas visible
    assert_error(client.get("/legal-entities/BE01/number-sequences/A"), 404, "REF-NOT-FOUND")


def test_patch_champ_non_modifiable(client, ledgers_ready):
    _seq(client)
    r = client.patch("/legal-entities/FR01/number-sequences/VCH-GEN", json={"code": "AUTRE"})
    assert_error(r, 422, "REF-INVALID", "code")


def test_check_db_last_allocated_inferieur_next(client, db_session, ledgers_ready):
    _seq(client)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "UPDATE number_sequence SET last_allocated = next_number"))
