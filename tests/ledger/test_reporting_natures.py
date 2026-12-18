def test_c02_top_level_nodes(client, loaded_chart):
    r = client.get("/reporting-natures")
    assert r.status_code == 200
    nodes = r.json()
    assert len(nodes) == 10
    headers = [n for n in nodes if n["is_header"]]
    loose = sorted(n["code"] for n in nodes if not n["is_header"])
    assert len(headers) == 7
    assert loose == ["PR08", "PR09", "PR16"]
    for h in headers:
        assert h["parent"] is None and h["children"]
        assert all(c["parent"] == h["code"] and not c["is_header"] for c in h["children"])
    assert all(n["children"] == [] for n in nodes if not n["is_header"])
    assert len(nodes) + sum(len(h["children"]) for h in headers) == 40


def test_c02_he01_to_he04_excluded(client, loaded_chart):
    nodes = {n["code"]: n for n in client.get("/reporting-natures").json()}
    he = {c["code"]: c for c in nodes["HE00"]["children"]}
    for code in ("HE01", "HE02", "HE03", "HE04"):
        assert he[code]["excluded_from_financial_statements"] is True
    ca = nodes["CA00"]
    assert ca["excluded_from_financial_statements"] is False
    assert all(not c["excluded_from_financial_statements"] for c in ca["children"])


def test_read_nature_with_chart_accounts(client, loaded_chart):
    r = client.get("/reporting-natures/FI10", params={"chart": "PCG-CABINET"})
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == "FI10"
    assert [a["account_number"] for a in body["main_accounts"]] == [
        "606800", "613520", "615610", "626200", "651000"
    ]


def test_read_nature_without_chart_has_no_accounts(client, loaded_chart):
    body = client.get("/reporting-natures/FI10").json()
    assert body["main_accounts"] == []


def test_read_nature_unknown_404(client, loaded_chart):
    r = client.get("/reporting-natures/ZZ99")
    assert r.status_code == 404
    assert r.json()["errors"][0]["code"] == "REF-NOT-FOUND"


def test_read_nature_unknown_chart_404(client, loaded_chart):
    r = client.get("/reporting-natures/FI10", params={"chart": "XXX"})
    assert r.status_code == 404
    assert r.json()["errors"][0]["code"] == "REF-NOT-FOUND"
