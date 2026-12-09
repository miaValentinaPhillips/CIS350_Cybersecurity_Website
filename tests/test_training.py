"""Tests the training attempt lifecycle through the Flask routes."""

import flask
import flask_wtf
import pytest

import config
from backend import admin
from backend import auth
from backend import database
from backend import models
from backend import results
from backend import training


@pytest.fixture
def clients():
    """Creates separate learner and administrator clients with seeded data."""
    app = flask.Flask(__name__)
    app.config.from_object(config.TestingConfig)
    flask_wtf.CSRFProtect(app)
    database.DatabaseManager.init_app(app)
    auth.AuthenticationService.init_app(app)
    training.TrainingService.init_app(app)
    admin.AdministratorService.init_app(app)
    results.ResultsService.init_app(app)

    with app.app_context():
        database.DatabaseManager.initialize_database()
        database.DatabaseManager.seed_database()
        users = [
            models.User(
                username=role,
                email=f"{role}@example.com",
                external_auth_id=role,
                role=role,
            )
            for role in ("user", "admin")
        ]
        database.db.session.add_all(users)
        database.db.session.commit()
        user_ids = [user.user_id for user in users]

    test_clients = [app.test_client() for _ in user_ids]
    for client, user_id in zip(test_clients, user_ids):
        with client.session_transaction() as session:
            session["_user_id"] = str(user_id)
            session["_fresh"] = True

    yield test_clients

    with app.app_context():
        database.db.engine.dispose()


def test_resume_then_abandon_unblocks_admin_scenario_edit(clients):
    learner, administrator = clients
    started = learner.post("/training/1/start")
    assert started.status_code == 201
    attempt_id = started.get_json()["attempt_id"]
    attempt_url = f"/training/attempt/{attempt_id}"
    scenario = learner.get(f"{attempt_url}/next").get_json()
    scenario_id = scenario["scenario_id"]
    answer = {
        "scenario_id": scenario_id,
        "selected_answer_id": scenario["answer_options"][0]["answer_id"],
    }
    submitted = learner.post(f"{attempt_url}/answer", json=answer)
    assert submitted.status_code == 200
    assert submitted.get_json()["is_complete"] is False

    resumed = learner.post("/training/1/start")
    assert resumed.status_code == 200
    assert resumed.get_json() == started.get_json()
    next_scenario = learner.get(f"{attempt_url}/next").get_json()
    assert next_scenario["scenario_id"] != scenario_id

    edit_url = f"/api/admin/scenarios/{scenario_id}"
    edit = {
        "prompt": "What should you do with a suspicious email?",
        "explanation": "Use your organization's reporting process.",
        "answer_options": [
            {"answer_text": "Report it", "is_correct": True},
            {"answer_text": "Reply to the sender", "is_correct": False},
        ],
    }
    abandon_url = f"{attempt_url}/abandon"
    assert administrator.post(abandon_url).status_code == 404
    blocked_edit = administrator.put(edit_url, json=edit)
    assert blocked_edit.status_code == 400
    assert "active training attempts" in blocked_edit.get_json()["error"]

    abandoned = learner.post(abandon_url)
    assert abandoned.status_code == 200
    assert abandoned.get_json() == {
        "attempt_id": attempt_id,
        "completion_status": "abandoned",
    }
    retry = learner.post(abandon_url)
    assert retry.status_code == 200
    assert retry.get_json() == abandoned.get_json()
    assert learner.get(f"{attempt_url}/next").status_code == 409
    assert learner.post(f"{attempt_url}/answer", json=answer).status_code == 400
    assert learner.get("/api/results").get_json() == []

    saved_edit = administrator.put(edit_url, json=edit)
    assert saved_edit.status_code == 200
    assert saved_edit.get_json()["prompt"] == edit["prompt"]
    with learner.application.app_context():
        attempt = database.db.session.get(models.TrainingAttempt, attempt_id)
        assert attempt.score is None
        assert len(attempt.responses) == 1
        assert attempt.responses[0].scenario_id == scenario_id

    restarted = learner.post("/training/1/start")
    assert restarted.status_code == 201
    assert restarted.get_json()["attempt_id"] != attempt_id


def test_resume_keeps_legacy_attempt_with_more_answers(clients):
    learner, administrator = clients
    with learner.application.app_context():
        older = models.TrainingAttempt(user_id=1, module_id=1)
        older.responses.append(models.TrainingResponse(
            scenario_id=1, selected_answer_id=2, is_correct=1,
        ))
        database.db.session.add(older)
        database.db.session.flush()
        newer = models.TrainingAttempt(user_id=1, module_id=1)
        database.db.session.add(newer)
        database.db.session.commit()
        older_id, newer_id = older.attempt_id, newer.attempt_id

    resumed = learner.post("/training/1/start")
    assert resumed.status_code == 200
    assert resumed.get_json()["attempt_id"] == older_id
    another_learner = administrator.post("/training/1/start")
    assert another_learner.status_code == 201
    assert another_learner.get_json()["attempt_id"] not in (older_id, newer_id)

    with learner.application.app_context():
        duplicate = database.db.session.get(models.TrainingAttempt, newer_id)
        assert duplicate.completion_status == "abandoned"
        assert duplicate.score is None


def test_completed_attempt_cannot_be_abandoned(clients):
    learner, _ = clients
    started = learner.post("/training/1/start")
    assert started.status_code == 201
    attempt_id = started.get_json()["attempt_id"]
    attempt_url = f"/training/attempt/{attempt_id}"

    for _ in range(3):
        scenario = learner.get(f"{attempt_url}/next").get_json()
        submitted = learner.post(f"{attempt_url}/answer", json={
            "scenario_id": scenario["scenario_id"],
            "selected_answer_id": scenario["answer_options"][0]["answer_id"],
        })
        assert submitted.status_code == 200

    feedback = submitted.get_json()
    assert feedback["is_complete"] is True
    assert learner.post(f"{attempt_url}/abandon").status_code == 409
    completed = learner.get(f"{attempt_url}/next").get_json()
    assert completed == {"is_complete": True, "score": feedback["score"]}
