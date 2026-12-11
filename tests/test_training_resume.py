"""Regression test for reloading a partially completed module."""

import flask
import flask_wtf
import pytest

from backend import auth
from backend import database
from backend import models
from backend import results
from backend import training
from backend import url_reputation


@pytest.fixture
def client():
    """Creates an authenticated learner with seeded training content."""
    app = flask.Flask(__name__, template_folder="../templates")

    app.config.update(
        TESTING=True,
        SECRET_KEY="local-test-only",
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI="sqlite://",
        AUTH_CLIENT_ID="",
        AUTH_CLIENT_SECRET="",
        AUTH_SERVER_METADATA_URL="",
    )

    flask_wtf.CSRFProtect(app)
    database.DatabaseManager.init_app(app)
    auth.AuthenticationService.init_app(app)
    training.TrainingService.init_app(app)
    results.ResultsService.init_app(app)
    url_reputation.URLReputationService.init_app(app)

    try:
        with app.app_context():
            database.DatabaseManager.initialize_database()
            database.DatabaseManager.seed_database()

            learner = models.User(
                username="tester",
                email="test@example.test",
                external_auth_id="test-learner",
            )

            database.db.session.add(learner)
            database.db.session.commit()

            learner_id = learner.get_id()

        test_client = app.test_client()

        with test_client.session_transaction() as session:
            session["_user_id"] = learner_id
            session["_fresh"] = True

        yield test_client

    finally:
        with app.app_context():
            database.db.session.remove()
            database.db.engine.dispose()


def test_refresh_restores_next_question_and_progress(client) -> None:
    """Verifies that refreshing restores saved training progress."""
    start = client.post("/training/1/start")

    assert start.status_code == 201

    path = f"/training/attempt/{start.get_json()['attempt_id']}"

    first = client.get(f"{path}/next").get_json()

    assert first["progress"] == 0

    response = client.post(
        f"{path}/answer",
        json={
            "scenario_id": first["scenario_id"],
            "selected_answer_id": (
                first["answer_options"][0]["answer_id"]
            ),
        },
    )

    assert response.status_code == 200
    assert client.get(path).status_code == 200

    next_question = client.get(f"{path}/next").get_json()

    assert next_question["scenario_id"] != first["scenario_id"]
    assert (
        next_question["progress"]
        == response.get_json()["progress"]
        == 33.33
    )