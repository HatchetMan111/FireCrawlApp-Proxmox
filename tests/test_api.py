"""API-/Parser-Tests (Demo-Modus, keine echten API-Calls).

Lauf:  .venv/bin/python -m pytest tests/ -q
Die DB wird auf ein tmp-Verzeichnis umgepatcht, der Scheduler startet mit.
"""
import os
import time

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import _int_env
from app.main import app
from app.scrapers.base import parse_price_value
from app.scrapers.tavily import extract_price


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "prices.db")
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    with TestClient(app) as c:
        # Demo-Seed + Altlasten weg, jeder Test startet leer.
        for p in db.list_products():
            db.delete_product(p["id"])
        for key in ("firecrawl_api_key", "tavily_api_key", "demo_mode", "log_success_events",
                    "telegram_bot_token", "telegram_chat_id"):
            db.set_setting(key, None)
        yield c


def wait_priced(c, pid, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        p = next((x for x in c.get("/api/products").json() if x["id"] == pid), None)
        if p and p["last_price"] is not None:
            return p
        time.sleep(0.1)
    raise AssertionError("Produkt wurde nicht bepreist (Demo-Simulation)")


def test_add_product_demo_and_payload(client):
    r = client.post("/api/products", json={"url": "example.com/widget", "interval_hours": 3})
    assert r.status_code == 201
    pid = r.json()["id"]
    p = wait_priced(client, pid)
    assert p["retailer"] == "Example"
    assert p["interval_hours"] == 3
    assert p["last_source"] == "demo"
    assert p["avg_30d"] is not None and p["min_30d"] == p["avg_30d"] == p["max_30d"]
    assert p["name"] == "Demo Produkt"  # Takeover aus der Simulation


def test_invalid_url_400(client):
    assert client.post("/api/products", json={"url": "ftp://x/y"}).status_code == 400
    assert client.post("/api/products", json={"url": "  "}).status_code == 400


def test_duplicate_real_product_409(client):
    pid = db.create_product("https://shop.example/artikel/1", "Artikel", "Shop")
    db.update_after_check(pid, 99.0, "EUR", "in stock", "firecrawl")
    db.insert_history(pid, 99.0, "EUR", "in stock", "firecrawl")
    r = client.post("/api/products", json={"url": "https://shop.example/artikel/1"})
    assert r.status_code == 409
    assert r.json()["detail"]["product_id"] == pid


def test_patch_clamps_and_truncates(client):
    r = client.post("/api/products", json={"url": "https://shop.example/a"})
    pid = r.json()["id"]
    wait_priced(client, pid)
    p = client.patch(f"/api/products/{pid}", json={"interval_hours": 99999}).json()
    assert p["interval_hours"] == 24 * 30
    p = client.patch(f"/api/products/{pid}", json={"interval_hours": 0, "active": False}).json()
    assert p["interval_hours"] == 1 and p["active"] is False
    p = client.patch(f"/api/products/{pid}", json={"note": "x" * 5000}).json()
    assert len(p["note"]) == 2000
    assert client.patch("/api/products/9999", json={"active": True}).status_code == 404


def test_settings_keys_masked_and_removable(client):
    s = client.post("/api/settings", json={"firecrawl_api_key": "fc-secret-1234"}).json()
    assert s["firecrawl"]["configured"] is True
    assert s["firecrawl"]["masked"].endswith("1234")
    assert "fc-secret" not in str(s)
    # Ohne Feld: Key bleibt. Mit "" (UI: "Entfernen"-Checkbox): Key weg.
    s = client.post("/api/settings", json={"demo_mode": "auto"}).json()
    assert s["firecrawl"]["configured"] is True
    s = client.post("/api/settings", json={"firecrawl_api_key": ""}).json()
    assert s["firecrawl"]["configured"] is False


def test_log_success_events_toggle(client):
    s = client.get("/api/settings").json()
    assert s["log_success_events"] is True
    s = client.post("/api/settings", json={"log_success_events": False}).json()
    assert s["log_success_events"] is False
    assert db.get_setting("log_success_events") == "0"


def test_demo_clear_products(client):
    r = client.post("/api/products", json={"url": "https://shop.example/demo"})
    wait_priced(client, r.json()["id"])
    out = client.post("/api/demo/clear-products").json()
    assert out["removed"] >= 1
    assert client.get("/api/products").json() == []


def test_history_and_events_endpoints(client):
    r = client.post("/api/products", json={"url": "https://shop.example/hist"})
    pid = r.json()["id"]
    wait_priced(client, pid)
    hist = client.get(f"/api/products/{pid}/history?days=9999").json()
    assert len(hist) == 1 and hist[0]["price"] is not None
    assert client.get("/api/products/9999/history").status_code == 404
    events = client.get("/api/events").json()
    assert any(e["type"] == "success" for e in events)


def test_parse_price_value():
    assert parse_price_value("1.299,99 €") == 1299.99
    assert parse_price_value("701,00 eur") == 701.00
    assert parse_price_value("1,299.99 EUR") == 1299.99
    assert parse_price_value("12.99") == 12.99
    assert parse_price_value("1.299") == 1299.0  # deutsches Tausenderformat
    assert parse_price_value(0) is None
    assert parse_price_value(None) is None
    assert parse_price_value("kein Preis") is None


def test_tavily_extract_price():
    assert extract_price("Jetzt nur 701,00 € sparen") == 701.0
    assert extract_price("Statt 999,00 € jetzt 701,00 €") == 701.0
    assert extract_price("89,- €") == 89.0
    assert extract_price("ohne Preisangabe") is None


def test_target_price_set_clear_and_validation(client):
    r = client.post("/api/products", json={"url": "https://shop.example/ziel", "target_price": 50})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert r.json()["target_price"] == 50.0
    wait_priced(client, pid)
    p = client.patch(f"/api/products/{pid}", json={"target_price": 42.50}).json()
    assert p["target_price"] == 42.50
    # Ohne Feld bleibt der Wunschpreis unangetastet.
    p = client.patch(f"/api/products/{pid}", json={"note": "n"}).json()
    assert p["target_price"] == 42.50
    # 0 = Ziel loeschen; negativ = 400.
    p = client.patch(f"/api/products/{pid}", json={"target_price": 0}).json()
    assert p["target_price"] is None
    assert client.patch(f"/api/products/{pid}", json={"target_price": -5}).status_code == 400


def test_target_transition_logic():
    from app.services import target_transition

    base = {"target_price": 100.0, "target_alerted": 0}
    assert target_transition(base, 90.0) == "hit"          # unterschritten, noch nicht alarmiert
    assert target_transition(base, 100.0) == "hit"         # genau am Ziel zaehlt
    assert target_transition({**base, "target_alerted": 1}, 90.0) == ""   # schon alarmiert
    assert target_transition({**base, "target_alerted": 1}, 110.0) == "rearm"
    assert target_transition(base, 110.0) == ""
    assert target_transition({"target_price": None, "target_alerted": 0}, 1.0) == ""


def test_telegram_settings_masked(client):
    s = client.post("/api/settings", json={
        "telegram_bot_token": "123456:secret-token-9999",
        "telegram_chat_id": "424242",
    }).json()
    assert s["telegram"]["configured"] is True
    assert s["telegram"]["masked"].endswith("9999")
    assert s["telegram"]["chat_id"] == "424242"
    assert "secret-token" not in str(s)
    s = client.post("/api/settings", json={"telegram_bot_token": ""}).json()
    assert s["telegram"]["configured"] is False


def test_telegram_test_endpoint_uses_sender(client, monkeypatch):
    from app import main as main_module

    seen = {}

    async def fake_send(text, token=None, chat_id=None):
        seen.update(text=text, token=token, chat_id=chat_id)
        return True, ""

    monkeypatch.setattr(main_module.notify, "send_telegram", fake_send)
    client.post("/api/settings", json={"telegram_bot_token": "tok-1", "telegram_chat_id": "77"})
    r = client.post("/api/settings/telegram-test", json={}).json()
    assert r["ok"] is True
    assert seen["token"] == "tok-1" and seen["chat_id"] == "77"
    assert "Testnachricht" in seen["text"]


def test_target_hit_sends_telegram_once(client, monkeypatch):
    from app import services

    sent = []

    async def fake_send(text, token=None, chat_id=None):
        sent.append(text)
        return True, ""

    monkeypatch.setattr(services.notify, "send_telegram", fake_send)
    r = client.post("/api/products", json={"url": "https://shop.example/alarm"})
    pid = r.json()["id"]
    wait_priced(client, pid)
    # Wunschpreis weit ueber dem (simulierten) Preis -> naechster Check loest aus.
    client.patch(f"/api/products/{pid}", json={"target_price": 999999})
    client.post(f"/api/products/{pid}/check")
    deadline = time.time() + 10
    product = None
    while time.time() < deadline:
        product = next((x for x in client.get("/api/products").json() if x["id"] == pid), None)
        if product and product.get("target_alerted") == 1:
            break
        time.sleep(0.1)
    assert product and product["target_alerted"] == 1
    assert len(sent) == 1 and "Wunschpreis erreicht" in sent[0]
    hit_events = [e for e in client.get("/api/events").json() if e["type"] == "target_hit"]
    assert hit_events


def test_int_env_robust(monkeypatch):
    monkeypatch.setenv("FC_TEST_INT", "42")
    assert _int_env("FC_TEST_INT", 15) == 42
    monkeypatch.setenv("FC_TEST_INT", "keine-zahl")
    assert _int_env("FC_TEST_INT", 15) == 15
    monkeypatch.delenv("FC_TEST_INT")
    assert _int_env("FC_TEST_INT", 15) == 15
    assert "FC_TEST_INT" not in os.environ
