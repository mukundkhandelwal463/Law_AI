"""Tests for online deployment configuration normalization and single-origin SPA serving."""

from pathlib import Path

from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def test_postgres_urls_normalize_to_psycopg3() -> None:
    s1 = Settings(
        APP_ENV="production",
        SECRET_KEY="x" * 40,
        OBJECT_STORAGE_BACKEND="local",
        DATABASE_URL="postgres://user:pass@db.host:5432/bharatlaw",
    )
    assert s1.DATABASE_URL == "postgresql+psycopg://user:pass@db.host:5432/bharatlaw"

    s2 = Settings(
        APP_ENV="production",
        SECRET_KEY="x" * 40,
        OBJECT_STORAGE_BACKEND="local",
        DATABASE_URL="postgresql://user:pass@db.host:5432/bharatlaw",
    )
    assert s2.DATABASE_URL == "postgresql+psycopg://user:pass@db.host:5432/bharatlaw"


def test_serve_static_dir_enables_online_same_origin_spa(
    tmp_path: Path, monkeypatch: object
) -> None:
    from pytest import MonkeyPatch

    assert isinstance(monkeypatch, MonkeyPatch)
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>BharatLaw SPA</body></html>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setenv("SERVE_STATIC_DIR", str(dist))
    monkeypatch.setenv("APP_MODE", "online")

    app = create_app()
    client = TestClient(app)

    r_html = client.get("/website")
    assert r_html.status_code == 200
    assert "BharatLaw SPA" in r_html.text

    r_js = client.get("/assets/app.js")
    assert r_js.status_code == 200
    assert "console.log" in r_js.text

    r_missing_api = client.get("/api/v1/does-not-exist")
    assert r_missing_api.status_code == 404
