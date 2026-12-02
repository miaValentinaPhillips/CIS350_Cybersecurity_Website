"""Tests user authentication, roles, and access permissions."""

import pytest
import flask
from flask_wtf.csrf import CSRFProtect

from backend import auth
from backend import admin
from backend import database
from backend import models


@pytest.fixture
def app():
    """Creates an isolated application for testing."""

    app = flask.Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )

    app.config.update(
        TESTING=True,
        SECRET_KEY="testing-only",
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        WTF_CSRF_ENABLED=False,
        AUTH_CLIENT_ID="",
        AUTH_CLIENT_SECRET="",
        AUTH_SERVER_METADATA_URL="",
    )

    CSRFProtect(app)

    database.DatabaseManager.init_app(app)
    auth.AuthenticationService.init_app(app)

    app.register_blueprint(admin.admin_blueprint)

    @app.route("/")
    def index():
        return "Home"

    with app.app_context():
        database.db.create_all()

        regular_user = models.User(
            username="testuser",
            email="user@example.com",
            external_auth_id="test-user-001",
            role="user",
        )

        administrator = models.User(
            username="testadmin",
            email="admin@example.com",
            external_auth_id="test-admin-001",
            role="admin",
        )

        database.db.session.add_all(
            [regular_user, administrator]
        )

        database.db.session.commit()

        yield app

        database.db.session.remove()
        database.db.drop_all()
        database.db.engine.dispose()


@pytest.fixture
def client(app):
    """Creates a Flask test client."""
    return app.test_client()


def login_as(client, user_id):
    """Simulates an authenticated session during testing."""
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


# Authentication tests

def test_login_page(client):
    response = client.get("/login")
    assert response.status_code == 200


def test_guest_dashboard_access(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.location


def test_guest_admin_access(client):
    response = client.get("/admin")
    assert response.status_code == 302
    assert "/login" in response.location


def test_guest_admin_api_access(client):
    response = client.get("/api/admin/scenarios")
    assert response.status_code == 302
    assert "/login" in response.location


# Regular user tests

def test_user_dashboard_access(client):
    login_as(client, 1)

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert b"testuser" in response.data
    assert b"user@example.com" in response.data


def test_user_admin_access_denied(client):
    login_as(client, 1)

    response = client.get("/admin")

    assert response.status_code == 403


def test_user_admin_api_access_denied(client):
    login_as(client, 1)

    response = client.get("/api/admin/scenarios")

    assert response.status_code == 403


def test_user_login_redirect(client):
    login_as(client, 1)

    response = client.get("/login")

    assert response.status_code == 302
    assert response.location == "/dashboard"


# Administrator tests

def test_admin_dashboard_access(client):
    login_as(client, 2)

    response = client.get("/admin")

    assert response.status_code == 200


def test_admin_api_access(client):
    login_as(client, 2)

    response = client.get("/api/admin/scenarios")

    assert response.status_code == 200


def test_admin_login_redirect(client):
    login_as(client, 2)

    response = client.get("/login")

    assert response.status_code == 302
    assert response.location == "/admin"


def test_admin_user_dashboard_redirect(client):
    login_as(client, 2)

    response = client.get("/dashboard")

    assert response.status_code == 302
    assert response.location == "/admin"


# Account role tests

def test_new_account_default_role(app):
    user = auth.AuthenticationService.get_or_create_user(
        external_auth_id="new-user-001",
        username="newuser",
        email="newuser@example.com",
    )

    assert user.role == "user"
    assert not user.is_admin


def test_existing_admin_role_preserved(app):
    user = auth.AuthenticationService.get_or_create_user(
        external_auth_id="test-admin-001",
        username="testadmin",
        email="admin@example.com",
    )

    assert user.role == "admin"
    assert user.is_admin


# Session management tests

def test_logout(client):
    login_as(client, 1)

    response = client.post("/logout")

    assert response.status_code == 302
    assert response.location == "/"

    with client.session_transaction() as session:
        assert "_user_id" not in session


def test_dashboard_access_after_logout(client):
    login_as(client, 1)

    client.post("/logout")

    response = client.get("/dashboard")

    assert response.status_code == 302
    assert "/login" in response.location


def test_logout_requires_post(client):
    login_as(client, 1)

    response = client.get("/logout")

    assert response.status_code == 405
#test_auth.py

# CSRF protection tests

def test_logout_without_csrf_token(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    login_as(client, 1)

    response = client.post("/logout")

    assert response.status_code == 400


def test_logout_with_invalid_csrf_token(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    login_as(client, 1)

    response = client.post(
        "/logout",
        data={"csrf_token": "invalid-token"},
    )

    assert response.status_code == 400


def test_logout_with_valid_csrf_token(app, client):
    import re

    app.config["WTF_CSRF_ENABLED"] = True
    login_as(client, 1)

    dashboard = client.get("/dashboard")

    assert dashboard.status_code == 200

    token = re.search(
        r'name="csrf_token" value="([^"]+)"',
        dashboard.get_data(as_text=True),
    )

    assert token is not None

    response = client.post(
        "/logout",
        data={"csrf_token": token.group(1)},
    )

    assert response.status_code == 302
    assert response.location == "/"

    with client.session_transaction() as session:
        assert "_user_id" not in session


# Administrator provisioning tests

def test_promote_user_to_admin(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["promote-admin", "user@example.com"]
    )

    assert result.exit_code == 0
    assert "Successfully promoted" in result.output

    user = models.User.query.filter_by(
        email="user@example.com"
    ).first()

    assert user.role == "admin"
    assert user.is_admin


def test_promote_nonexistent_user(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["promote-admin", "missing@example.com"]
    )

    assert result.exit_code == 1
    assert "No account exists" in result.output


def test_promote_existing_admin(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["promote-admin", "admin@example.com"]
    )

    assert result.exit_code == 0
    assert "already an administrator" in result.output


def test_promoted_user_admin_access(app, client):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["promote-admin", "user@example.com"]
    )

    assert result.exit_code == 0

    login_as(client, 1)

    response = client.get("/admin")

    assert response.status_code == 200

    response = client.get("/dashboard")

    assert response.status_code == 302
    assert response.location == "/admin"
