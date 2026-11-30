import re
from pathlib import Path

from campusconnect import create_app, dashboard, marketplace
from campusconnect.i18n import ZH


def test_every_literal_interface_key_has_chinese_translation():
    root = Path(__file__).resolve().parents[1]
    keys = set()
    for template in (root / "templates").rglob("*.html"):
        keys.update(re.findall(r"\bt\('([^']+)'\)", template.read_text(encoding="utf-8")))
    assert keys <= ZH.keys(), sorted(keys - ZH.keys())


def test_language_switch_keeps_page_and_filter(monkeypatch):
    monkeypatch.setattr(dashboard, "one", lambda sql, params=(): {"n": 0})
    monkeypatch.setattr(marketplace, "all_rows", lambda sql, params=(): [])
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()

    english = client.get("/market/?q=book")
    assert b"Secondhand items" in english.data
    with client.session_transaction() as session:
        token = session["csrf_token"]
    switched = client.post("/language", data={"csrf_token": token, "lang": "zh", "next": "/market/?q=book"})
    assert switched.location.endswith("/market/?q=book")
    chinese = client.get(switched.location)
    assert 'lang="zh-CN"' in chinese.text
    assert "二手商品" in chinese.text
    assert "中文" not in chinese.text.split("language-button", 1)[1].split("</button>", 1)[0]
    assert "English" in chinese.text

    switched_back = client.post("/language", data={"csrf_token": token, "lang": "en", "next": "/market/?q=book"})
    assert "Secondhand items" in client.get(switched_back.location).text


def test_language_redirect_rejects_external_url(monkeypatch):
    monkeypatch.setattr(dashboard, "one", lambda sql, params=(): {"n": 0})
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()
    client.get("/")
    with client.session_transaction() as session:
        token = session["csrf_token"]
    response = client.post("/language", data={"csrf_token": token, "lang": "zh", "next": "//example.com"})
    assert response.location == "/"
    home = client.get("/")
    assert "选择平台" in home.text
    assert "二手交易平台" in home.text
    assert "校园拼车平台" in home.text


def test_error_page_has_language_switch():
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()
    page = client.get("/missing-page")
    assert page.status_code == 404
    assert "Page not found" in page.text
    assert 'name="lang"' in page.text
    with client.session_transaction() as session:
        token = session["csrf_token"]
    client.post("/language", data={"csrf_token": token, "lang": "zh", "next": "/missing-page"})
    assert "页面未找到" in client.get("/missing-page").text
