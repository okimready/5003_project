from campusconnect import create_app
from campusconnect import auth, dashboard, marketplace, rides


def test_home_and_form_token(monkeypatch):
    monkeypatch.setattr(dashboard, "one", lambda sql, params=(): {"n": 0})
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()
    page = client.get("/")
    assert page.status_code == 200
    assert "Choose a platform" in page.text
    assert 'class="app-tile market-tile" href="/market/"' in page.text
    assert 'class="app-tile ride-tile" href="/rides/"' in page.text
    assert "2 apps" in page.text
    assert client.post("/auth/logout").status_code == 400


def test_all_templates_parse():
    app = create_app({"TESTING": True})
    for name in app.jinja_env.list_templates():
        app.jinja_env.get_template(name)


def test_public_pages_render_without_records(monkeypatch):
    monkeypatch.setattr(dashboard, "one", lambda sql, params=(): {"n": 0, "pct": 0})
    for module in (dashboard, auth, marketplace, rides):
        monkeypatch.setattr(module, "all_rows", lambda sql, params=(): [])
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()
    for path in ("/", "/market/", "/rides/", "/stats", "/auth/login", "/auth/register"):
        response = client.get(path)
        assert response.status_code == 200, path


def test_platform_header_returns_to_hub_without_cross_platform_links(monkeypatch):
    for module in (marketplace, rides):
        monkeypatch.setattr(module, "all_rows", lambda sql, params=(): [])
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()
    for path in ("/market/", "/rides/"):
        page = client.get(path)
        nav = page.text.split("<nav", 1)[1].split("</nav>", 1)[0]
        assert 'class="back-to-hub" href="/"' in nav
        assert 'href="/market/"' not in nav
        assert 'href="/rides/"' not in nav
        assert 'href="/stats"' not in nav
        assert 'name="lang"' in nav
