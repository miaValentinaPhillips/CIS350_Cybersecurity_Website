"""Tests user authentication, roles, and access permissions."""

import datetime

import pytest
import flask
from flask_wtf.csrf import CSRFProtect

from backend import auth
from backend import admin
from backend import database
from backend import models
from backend import results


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
    results.ResultsService.init_app(app)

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


def test_results_are_only_visible_to_their_owner(app, client):
    with app.app_context():
        module = models.TrainingModule(
            module_name="Example module",
            description="Example training module",
            category="phishing",
            difficulty="beginner",
        )
        attempts = [
            models.TrainingAttempt(
                module=module,
                user_id=user_id,
                completion_status="completed",
                completed_at=datetime.datetime(2026, 1, 1),
                score=80,
            )
            for user_id in (1, 2)
        ]
        database.db.session.add_all(attempts)
        database.db.session.commit()
        own_attempt_id, other_attempt_id = [
            attempt.attempt_id for attempt in attempts
        ]

    login_as(client, 1)
    response = client.get("/api/results")
    assert response.status_code == 200
    assert [result["attempt_id"] for result in response.get_json()] == [
        own_attempt_id,
    ]

    for suffix in ("", "/incorrect"):
        own_result = client.get(f"/api/results/{own_attempt_id}{suffix}")
        other_result = client.get(f"/api/results/{other_attempt_id}{suffix}")
        assert own_result.status_code == 200
        assert other_result.status_code == 404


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


@pytest.mark.parametrize(("method", "url", "success_status"), [
    ("POST", "/api/admin/scenarios", 201),
    ("PUT", "/api/admin/scenarios/1", 200),
    ("DELETE", "/api/admin/scenarios/1", 200),
])
def test_only_admin_can_modify_scenarios(
    app, client, method, url, success_status
):
    with app.app_context():
        database.DatabaseManager.seed_database()

    scenario = {
        "module_id": 1,
        "prompt": "How should you handle an unexpected attachment?",
        "explanation": "Verify with the sender through a trusted channel.",
        "answer_options": [
            {"answer_text": "Verify before opening", "is_correct": True},
            {"answer_text": "Open it immediately", "is_correct": False},
        ],
    }

    with app.app_context():
        guest_response = client.open(url, method=method, json=scenario)
    assert guest_response.status_code == 302
    assert "/login" in guest_response.location

    with app.app_context():
        login_as(client, 1)
        user_response = client.open(url, method=method, json=scenario)
    assert user_response.status_code == 403

    with app.app_context():
        login_as(client, 2)
        admin_response = client.open(url, method=method, json=scenario)
    assert admin_response.status_code == success_status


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


# External authentication tests

def mock_identity_provider(monkeypatch, user_info):
    """Simulates an external identity provider response."""

    class MockProvider:
        def authorize_access_token(self):
            return {"userinfo": user_info}

    monkeypatch.setattr(
        auth.oauth,
        "identity_provider",
        MockProvider(),
    )


def test_authentication_not_configured(client):
    response = client.get("/auth/start")

    assert response.status_code == 503


def test_authentication_provider_redirect(app, client, monkeypatch):
    app.config.update(
        AUTH_CLIENT_ID="test-client",
        AUTH_CLIENT_SECRET="test-secret",
        AUTH_SERVER_METADATA_URL=(
            "https://example.com/.well-known/openid-configuration"
        ),
    )

    class MockProvider:
        def authorize_redirect(self, redirect_uri):
            assert redirect_uri.endswith("/auth/callback")
            return flask.redirect("https://example.com/login")

    monkeypatch.setattr(
        auth.oauth,
        "identity_provider",
        MockProvider(),
    )

    response = client.get("/auth/start")

    assert response.status_code == 302
    assert response.location == "https://example.com/login"


def test_successful_external_authentication(
    client, monkeypatch
):
    mock_identity_provider(
        monkeypatch,
        {
            "sub": "external-user-001",
            "email": "external@example.com",
            "email_verified": True,
            "preferred_username": "externaluser",
        },
    )

    response = client.get("/auth/callback")

    assert response.status_code == 302
    assert response.location == "/dashboard"

    user = models.User.query.filter_by(
        external_auth_id="external-user-001"
    ).first()

    assert user is not None
    assert user.role == "user"

    with client.session_transaction() as session:
        assert session["_user_id"] == str(user.user_id)


def test_external_admin_authentication(client, monkeypatch):
    mock_identity_provider(
        monkeypatch,
        {
            "sub": "test-admin-001",
            "email": "admin@example.com",
            "email_verified": True,
            "preferred_username": "testadmin",
        },
    )

    response = client.get("/auth/callback")

    assert response.status_code == 302
    assert response.location == "/admin"


def test_external_authentication_missing_identity(
    client, monkeypatch
):
    mock_identity_provider(monkeypatch, None)

    response = client.get("/auth/callback")

    assert response.status_code == 401


def test_external_authentication_missing_email(
    client, monkeypatch
):
    mock_identity_provider(
        monkeypatch,
        {
            "sub": "external-user-002",
            "email_verified": True,
        },
    )

    response = client.get("/auth/callback")

    assert response.status_code == 401


def test_external_authentication_unverified_email(
    client, monkeypatch
):
    mock_identity_provider(
        monkeypatch,
        {
            "sub": "external-user-003",
            "email": "unverified@example.com",
            "email_verified": False,
        },
    )

    response = client.get("/auth/callback")

    assert response.status_code == 403

    with client.session_transaction() as session:
        assert "_user_id" not in session


def test_external_authentication_username_fallback(
    client, monkeypatch
):
    mock_identity_provider(
        monkeypatch,
        {
            "sub": "external-user-004",
            "email": "fallback@example.com",
            "email_verified": True,
        },
    )

    response = client.get("/auth/callback")

    assert response.status_code == 302

    user = models.User.query.filter_by(
        external_auth_id="external-user-004"
    ).first()

    assert user.username == "fallback@example.com"


def test_external_authentication_provider_error(
    client, monkeypatch
):
    class MockProvider:
        def authorize_access_token(self):
            raise auth.flask_client.OAuthError(
                error="access_denied"
            )

    monkeypatch.setattr(
        auth.oauth,
        "identity_provider",
        MockProvider(),
    )

    response = client.get("/auth/callback")

    assert response.status_code == 401


def test_external_authentication_duplicate_email(
    client, monkeypatch
):
    mock_identity_provider(
        monkeypatch,
        {
            "sub": "different-external-id",
            "email": "user@example.com",
            "email_verified": True,
            "preferred_username": "differentuser",
        },
    )

    response = client.get("/auth/callback")

    assert response.status_code == 409


# Additional account validation tests

def test_missing_account_information(app):
    with pytest.raises(ValueError):
        auth.AuthenticationService.get_or_create_user(
            external_auth_id="",
            username="test",
            email="test@example.com",
        )


def test_invalid_session_user_identifier(app):
    assert auth.load_user("invalid-id") is None


def test_registration_page(client):
    response = client.get("/register")

    assert response.status_code == 200


def test_authenticated_registration_redirect(client):
    login_as(client, 1)

    response = client.get("/register")

    assert response.status_code == 302
    assert response.location == "/dashboard"
