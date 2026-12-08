"""Test the randomizer flask app end to end with webtest."""

from typing import TYPE_CHECKING

import webtest

import main

if TYPE_CHECKING:
    import pytest


def test_get():
    """GET / renders the modes page with all seven modes."""
    application = webtest.TestApp(main.app)

    response = application.get("/")
    assert response.status_int == 200
    for mode in main.MODES:
        assert mode.encode() in response.body


def test_a_shared_link_shows_a_card():
    """Both pages say what a link to the site looks like when shared, with whole addresses."""
    application = webtest.TestApp(main.app)

    for path in ("/", "/general"):
        page = application.get(path)
        assert '<meta property="og:image" content="http://localhost/static/social-card.png">' in page.text
        assert '<meta name="twitter:card" content="summary_large_image">' in page.text
    picture = application.get("/static/social-card.png")
    assert picture.content_type == "image/png"
    assert picture.body[:8] == b"\x89PNG\r\n\x1a\n"


def test_version():
    """GET /app/version reports the deploy stamp, when the image was built, when the server started and the serving revision."""
    application = webtest.TestApp(main.app)

    response = application.get("/app/version")
    assert response.status_int == 200
    for key in ("deploy_date", "git_describe", "built_at", "revision"):
        assert key in response.json
    assert response.json["started_at"].endswith("+00:00")


def test_favicon():
    """the icon is served under /static, named by every page, and answers /favicon.ico."""
    application = webtest.TestApp(main.app)

    icon = application.get("/static/favicon.svg")
    assert icon.status_int == 200
    assert icon.content_type == "image/svg+xml"
    for path in ("/", "/general"):
        assert b'<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">' in application.get(path).body
    response = application.get("/favicon.ico")
    assert response.content_type == "image/svg+xml"
    assert response.body == icon.body
    assert "max-age=86400" in response.headers["Cache-Control"]


def test_stylesheet():
    """the shared stylesheet is served and every page links it."""
    application = webtest.TestApp(main.app)

    style = application.get("/static/style.css")
    assert style.status_int == 200
    assert style.content_type == "text/css"
    for path in ("/", "/general"):
        assert b'<link rel="stylesheet" href="/static/style.css">' in application.get(path).body


def test_script():
    """the script that says times in the reader's locale is served and every page loads it."""
    application = webtest.TestApp(main.app)

    script = application.get("/static/app.js")
    assert script.status_int == 200
    assert b"localizeTimes" in script.body
    for path in ("/", "/general"):
        assert b'<script src="/static/app.js" defer></script>' in application.get(path).body


def test_general_post():
    """POST /general shuffles the submitted lines and drops blank ones."""
    application = webtest.TestApp(main.app)

    assert application.get("/general").status_int == 200
    response = application.post("/general", {"items": "scales\n\narpeggios\nchords\n"})
    assert response.status_int == 200
    for item in ("scales", "arpeggios", "chords"):
        assert item.encode() in response.body
    assert b"Randomized List" in response.body


def test_footer(monkeypatch: pytest.MonkeyPatch):
    """every page's footer says who wrote the site and which deploy is serving it."""
    monkeypatch.setitem(
        main.app.config, "build_info", {"deploy_date": "2026-11-27T19:37:59+00:00", "git_describe": "v1-3-gdc5cfe6"}
    )
    monkeypatch.setenv("K_REVISION", "randomizer-00009-j5g")
    application = webtest.TestApp(main.app)

    for path in ("/", "/general"):
        body = " ".join(application.get(path).text.split())
        assert "&copy; 2026 Mark Veltzer" in body
        assert '<a href="https://veltzer.org">veltzer.org</a>' in body
        assert "Randomizer is a system written by Mark Veltzer" in body
        assert 'from <a href="https://github.com/veltzer/gcp-randomizer">veltzer/gcp-randomizer</a>' in body
        assert '<a href="https://github.com/veltzer/gcp-randomizer/commit/dc5cfe6"><code>dc5cfe6</code></a>' in body
        assert (
            'on <time datetime="2026-11-27T19:37:59+00:00">2026-11-27 19:37 UTC</time>, serving as randomizer-00009-j5g' in body
        )


def test_footer_in_development(monkeypatch: pytest.MonkeyPatch):
    """without a deploy stamp the footer names no commit and no deploy time."""
    monkeypatch.setitem(main.app.config, "build_info", {"deploy_date": "unknown", "git_describe": "dev"})
    monkeypatch.delenv("K_REVISION", raising=False)
    application = webtest.TestApp(main.app)

    body = " ".join(application.get("/").text.split())
    assert "Built (local)" in body
    assert "/commit/" not in body
    assert "<time" not in body


def test_canonical_host(monkeypatch: pytest.MonkeyPatch):
    """with a canonical host set, other hostnames redirect to it and pages name it."""
    monkeypatch.setitem(main.app.config, "CANONICAL_HOST", "randomizer.veltzer.org")
    application = webtest.TestApp(main.app)

    response = application.get("/general?x=1", extra_environ={"HTTP_HOST": "randomizer-123.us-central1.run.app"})
    assert response.status_int == 302
    assert response.location == "https://randomizer.veltzer.org/general?x=1"
    # a revision can still be asked what it is on any hostname
    assert application.get("/app/version", extra_environ={"HTTP_HOST": "randomizer-123.us-central1.run.app"}).status_int == 200

    response = application.get("/general", extra_environ={"HTTP_HOST": "randomizer.veltzer.org"})
    assert response.status_int == 200
    assert b'<link rel="canonical" href="https://randomizer.veltzer.org/general">' in response.body


def test_no_canonical_host():
    """without a canonical host (development) nothing redirects and a page names the address it was asked on."""
    application = webtest.TestApp(main.app)

    response = application.get("/", extra_environ={"HTTP_HOST": "anything.example"})
    assert response.status_int == 200
    assert b'<link rel="canonical" href="http://anything.example/">' in response.body


def test_security_headers():
    """Every page says what it may load and that it may not be framed; the other headers go on every response."""
    application = webtest.TestApp(main.app)

    page = application.get("/")
    csp = page.headers["Content-Security-Policy"]
    assert csp.startswith("default-src 'self'; ")
    assert csp.endswith("object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    icon = application.get("/static/favicon.svg")
    # an SVG keeps its inline styles: no CSP on what is not a page
    assert "Content-Security-Policy" not in icon.headers
    for response in (page, icon):
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        # https only is said on Cloud Run, never in development
        assert "Strict-Transport-Security" not in response.headers


def test_health():
    """GET /app/health says the server is up, on any hostname."""
    application = webtest.TestApp(main.app)

    assert application.get("/app/health").json == {"status": "ok"}
