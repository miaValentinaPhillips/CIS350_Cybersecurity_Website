"""Tests the Flask application's startup configuration."""

import runpy

import pytest

import config
from backend import database


@pytest.mark.parametrize(("environment", "debug", "secure_cookie"), [
    ("development", True, False),
    ("production", False, True),
])
def test_app_starts_with_selected_environment(
    monkeypatch, environment, debug, secure_cookie
):
    monkeypatch.setenv("APP_ENV", environment)
    monkeypatch.setattr(config.Config, "SECRET_KEY", "testing-only")
    monkeypatch.setattr(
        config.Config, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:"
    )

    app = runpy.run_module("app")["app"]
    try:
        assert app.debug is debug
        assert app.config["SESSION_COOKIE_SECURE"] is secure_cookie
    finally:
        with app.app_context():
            database.db.engine.dispose()
