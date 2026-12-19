"""Aides communes aux tests de validation des journaux (T-010)."""
from decimal import Decimal

BASE = "/legal-entities/FR01"
PAR_TM = {"Agence": "PAR", "TypeMission": "CO_TEN"}
PAR_ENC = {"Agence": "PAR", "NatureFlux": "ENC_CLI"}


def rev(amount="1000.00", side="credit", **over):
    """Ligne 706100 (par défaut crédit)."""
    body = {"account": "706100", side: amount, "dimensions": dict(PAR_TM)}
    body.update(over)
    return body


def cash(amount="1000.00", side="debit", **over):
    """Ligne 530000 (par défaut débit)."""
    body = {"account": "530000", side: amount, "dimensions": dict(PAR_ENC)}
    body.update(over)
    return body


def stat(account="860100", amount="7", side="debit", **over):
    body = {"account": account, side: amount,
            "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"}}
    body.update(over)
    return body


def new_draft(client, lines, entity="FR01", journal_name="GEN", date="2026-07-15",
              group="P1", currency="EUR"):
    """Crée un brouillon et y ajoute `lines` (dicts d'API ; `group`, `date`, `currency`
    surchargeables par ligne). Retourne le numéro de journal."""
    r = client.post(f"/legal-entities/{entity}/journals", json={"journal_name": journal_name})
    assert r.status_code == 201, r.text
    number = r.json()["journal_number"]
    for ln in lines:
        body = {"accounting_date": date, "voucher_group": group, "currency": currency, **ln}
        if body.get("voucher_group", "") is None:
            del body["voucher_group"]
        r = client.post(f"/legal-entities/{entity}/journals/{number}/lines", json=body)
        assert r.status_code == 201, r.text
    return number


def piece(group, date="2026-07-15", amount="100.00", **over):
    """Deux lignes équilibrées d'une pièce (706100 crédit / 530000 débit)."""
    kw = {"voucher_group": group, "accounting_date": date, **over}
    return [rev(amount, **kw), cash(amount, **kw)]


def post(client, number, entity="FR01", dry_run=None):
    params = {} if dry_run is None else {"dry_run": str(dry_run).lower()}
    return client.post(f"/legal-entities/{entity}/journals/{number}/post", params=params)


def errors(resp):
    assert resp.status_code == 422, resp.text
    return [(e["code"], e["message"]) for e in resp.json()["errors"]]


def error_codes(resp):
    return [c for c, _ in errors(resp)]


def entries(client, entity="FR01", **params):
    r = client.get(f"/legal-entities/{entity}/general-journal-entries", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def journal_status(client, number, entity="FR01"):
    r = client.get(f"/legal-entities/{entity}/journals/{number}")
    assert r.status_code == 200, r.text
    return r.json()["status"]


def set_period(client, number, status, entity="FR01"):
    r = client.patch(f"/legal-entities/{entity}/period-statuses/JUL-JUN/2026-2027/{number}",
                     json={"status": status})
    assert r.status_code == 200, r.text


def add_rate(client, a, b, valid_from, rate):
    r = client.post("/exchange-rates", json={"from_currency": a, "to_currency": b,
                                             "valid_from": valid_from, "rate": rate})
    assert r.status_code == 201, r.text


def dec(s):
    return Decimal(s)
