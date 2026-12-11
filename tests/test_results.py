"""Tests for training results, progress, and performance history."""

import datetime
from unittest import mock

import flask
import flask_login
import pytest
from werkzeug import exceptions

from backend import database
from backend import models
from backend import results

SERVICE = results.ResultsService
DB = database.db


@pytest.fixture
def app():
    """Creates an isolated application for results testing."""
    application = flask.Flask(__name__)

    application.config.update(
        TESTING=True,
        SECRET_KEY="testing-only",
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        WTF_CSRF_ENABLED=False,
    )

    DB.init_app(application)

    login_manager = flask_login.LoginManager()
    login_manager.session_protection = None
    login_manager.init_app(application)

    @login_manager.user_loader
    def load_user(user_id):
        return DB.session.get(models.User, int(user_id))

    SERVICE.init_app(application)

    with application.app_context():
        try:
            DB.create_all()
            seed_test_data()

            yield application

        finally:
            DB.session.remove()

            try:
                DB.drop_all()
            finally:
                DB.engine.dispose()


@pytest.fixture
def client(app):
    """Creates a Flask test client."""
    return app.test_client()


def login_as(client, user_id):
    """Authenticates a test client as the specified user."""
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def seed_test_data():
    """Populates the isolated database with training records."""
    users = [
        models.User(
            user_id=1,
            username="student",
            email="student@example.com",
            external_auth_id="student-1",
            role="user",
        ),
        models.User(
            user_id=2,
            username="other_student",
            email="other@example.com",
            external_auth_id="student-2",
            role="user",
        ),
        models.User(
            user_id=3,
            username="new_student",
            email="new@example.com",
            external_auth_id="student-3",
            role="user",
        ),
    ]

    modules = [
        models.TrainingModule(
            module_id=1,
            module_name="Phishing Awareness",
            description="Recognizing phishing attempts.",
            category="phishing",
            difficulty="beginner",
        ),
        models.TrainingModule(
            module_id=2,
            module_name="Password Security",
            description="Creating secure passwords.",
            category="passwords",
            difficulty="beginner",
        ),
        models.TrainingModule(
            module_id=3,
            module_name="Malware Awareness",
            description="Recognizing malicious software.",
            category="malware",
            difficulty="advanced",
        ),
    ]

    DB.session.add_all(users + modules)
    DB.session.flush()

    scenarios = [
        models.TrainingScenario(
            scenario_id=1,
            module_id=1,
            prompt="Which email is suspicious?",
            explanation="Verify unexpected email requests.",
            is_active=1,
        ),
        models.TrainingScenario(
            scenario_id=2,
            module_id=1,
            prompt="Should you open an unknown attachment?",
            explanation="Unknown attachments may be dangerous.",
            is_active=1,
        ),
        models.TrainingScenario(
            scenario_id=3,
            module_id=2,
            prompt="Which password is more secure?",
            explanation="Use long and unique passwords.",
            is_active=1,
        ),
    ]

    DB.session.add_all(scenarios)
    DB.session.flush()

    answers = [
        models.AnswerOption(
            answer_id=1,
            scenario_id=1,
            answer_text="An unexpected email requesting credentials.",
            is_correct=1,
        ),
        models.AnswerOption(
            answer_id=2,
            scenario_id=1,
            answer_text="Every email is safe.",
            is_correct=0,
        ),
        models.AnswerOption(
            answer_id=3,
            scenario_id=2,
            answer_text="Do not open the attachment.",
            is_correct=1,
        ),
        models.AnswerOption(
            answer_id=4,
            scenario_id=2,
            answer_text="Open the attachment immediately.",
            is_correct=0,
        ),
        models.AnswerOption(
            answer_id=5,
            scenario_id=3,
            answer_text="A long and unique password.",
            is_correct=1,
        ),
        models.AnswerOption(
            answer_id=6,
            scenario_id=3,
            answer_text="password123",
            is_correct=0,
        ),
    ]

    DB.session.add_all(answers)
    DB.session.flush()

    attempts = [
        make_attempt(1, 1, 1, 50.0, "completed", 1),
        make_attempt(2, 1, 1, 100.0, "completed", 2),
        make_attempt(3, 1, 2, 100.0, "completed", 3),
        make_attempt(4, 1, 3, None, "in_progress", 4),
        make_attempt(5, 2, 1, 100.0, "completed", 4),
        make_attempt(6, 1, 3, None, "abandoned", 5),
    ]

    DB.session.add_all(attempts)
    DB.session.flush()

    responses = [
        make_response(1, 1, 1, 1, 1),
        make_response(2, 1, 2, 4, 0),
        make_response(3, 2, 1, 1, 1),
        make_response(4, 2, 2, 3, 1),
        make_response(5, 3, 3, 5, 1),
        make_response(6, 5, 1, 1, 1),
        make_response(7, 5, 2, 3, 1),
    ]

    DB.session.add_all(responses)
    DB.session.commit()


def make_attempt(
    attempt_id,
    user_id,
    module_id,
    score,
    status,
    day,
):
    """Creates a training attempt with a predictable timestamp."""
    started_at = datetime.datetime(2026, 1, day, 10, 0)

    completed_at = (
        datetime.datetime(2026, 1, day, 10, 30)
        if status == "completed"
        else None
    )

    return models.TrainingAttempt(
        attempt_id=attempt_id,
        user_id=user_id,
        module_id=module_id,
        score=score,
        completion_status=status,
        started_at=started_at,
        completed_at=completed_at,
    )


def make_response(
    response_id,
    attempt_id,
    scenario_id,
    answer_id,
    is_correct,
):
    """Creates a training response for database testing."""
    return models.TrainingResponse(
        response_id=response_id,
        attempt_id=attempt_id,
        scenario_id=scenario_id,
        selected_answer_id=answer_id,
        is_correct=is_correct,
    )


# Completed attempt retrieval tests.


def test_get_completed_attempts(app):
    """Verifies completed attempts are returned newest first."""
    attempts = SERVICE.get_completed_attempts(1)

    assert len(attempts) == 3
    assert [attempt.attempt_id for attempt in attempts] == [3, 2, 1]


def test_completed_attempts_exclude_incomplete_attempts(app):
    """Verifies incomplete and abandoned attempts are excluded."""
    attempts = SERVICE.get_completed_attempts(1)

    assert all(
        attempt.completion_status == "completed"
        for attempt in attempts
    )

    attempt_ids = [
        attempt.attempt_id for attempt in attempts
    ]

    assert 4 not in attempt_ids
    assert 6 not in attempt_ids


def test_completed_attempts_are_user_specific(app):
    """Verifies attempts belonging to other users are excluded."""
    attempts = SERVICE.get_completed_attempts(2)

    assert len(attempts) == 1
    assert attempts[0].attempt_id == 5
    assert attempts[0].user_id == 2


def test_completed_attempts_empty(app):
    """Verifies users without completed attempts receive an empty list."""
    assert SERVICE.get_completed_attempts(3) == []


def test_completed_attempts_timestamp_tie(app):
    """Verifies attempt identifiers break completion date ties."""
    attempt = make_attempt(
        7, 1, 2, 100.0, "completed", 3
    )

    DB.session.add(attempt)
    DB.session.commit()

    attempts = SERVICE.get_completed_attempts(1)

    assert [attempt.attempt_id for attempt in attempts] == [
        7, 3, 2, 1
    ]


# Individual result retrieval tests.


def test_get_result(app):
    """Verifies retrieval of an owned completed training attempt."""
    attempt = SERVICE.get_result(1, 1)

    assert attempt.attempt_id == 1
    assert attempt.user_id == 1
    assert attempt.score == 50.0


@pytest.mark.parametrize("attempt_id", [4, 6])
def test_get_incomplete_result(app, attempt_id):
    """Verifies incomplete and abandoned results are rejected."""
    with pytest.raises(exceptions.Conflict):
        SERVICE.get_result(attempt_id, 1)


# Incorrect response tests.


def test_get_incorrect_responses(app):
    """Verifies only incorrectly answered questions are returned."""
    attempt = SERVICE.get_result(1, 1)

    responses = SERVICE.get_incorrect_responses(attempt)

    assert len(responses) == 1
    assert responses[0].scenario_id == 2
    assert responses[0].is_correct == 0


def test_get_incorrect_responses_empty(app):
    """Verifies perfect attempts have no incorrect responses."""
    attempt = SERVICE.get_result(2, 1)

    assert SERVICE.get_incorrect_responses(attempt) == []


# Average and highest score tests.


@pytest.mark.parametrize(
    "scores,expected",
    [
        ([], None),
        ([None], None),
        ([None, None], None),
        ([0.0], 0.0),
        ([100.0], 100.0),
        ([50.0, 100.0], 75.0),
        ([50.0, 100.0, 100.0], 83.33),
        ([None, 50.0, 100.0], 75.0),
        ([0.0, 100.0], 50.0),
    ],
)
def test_calculate_average_score(scores, expected):
    """Verifies average scores and missing score handling."""
    attempts = [
        models.TrainingAttempt(score=score)
        for score in scores
    ]

    assert SERVICE.calculate_average_score(attempts) == expected


@pytest.mark.parametrize(
    "scores,expected",
    [
        ([], None),
        ([None], None),
        ([None, None], None),
        ([0.0], 0.0),
        ([50.0], 50.0),
        ([50.0, 100.0], 100.0),
        ([None, 75.0, 50.0], 75.0),
        ([0.0, 0.0], 0.0),
    ],
)
def test_calculate_highest_score(scores, expected):
    """Verifies highest scores and missing score handling."""
    attempts = [
        models.TrainingAttempt(score=score)
        for score in scores
    ]

    assert SERVICE.calculate_highest_score(attempts) == expected


# Module progress tests.


def test_get_module_progress(app):
    """Verifies completion and score information for each module."""
    progress = SERVICE.get_module_progress(1)

    assert len(progress) == 3

    phishing = progress[0]
    passwords = progress[1]
    malware = progress[2]

    assert phishing == {
        "module_id": 1,
        "module_name": "Phishing Awareness",
        "category": "phishing",
        "difficulty": "beginner",
        "is_completed": True,
        "attempt_count": 2,
        "highest_score": 100.0,
        "average_score": 75.0,
        "latest_score": 100.0,
    }

    assert passwords["is_completed"] is True
    assert passwords["attempt_count"] == 1
    assert passwords["highest_score"] == 100.0
    assert passwords["average_score"] == 100.0

    assert malware["is_completed"] is False
    assert malware["attempt_count"] == 0
    assert malware["highest_score"] is None
    assert malware["average_score"] is None
    assert malware["latest_score"] is None


def test_module_progress_new_user(app):
    """Verifies modules are incomplete for users without attempts."""
    progress = SERVICE.get_module_progress(3)

    assert len(progress) == 3

    for module in progress:
        assert module["is_completed"] is False
        assert module["attempt_count"] == 0
        assert module["highest_score"] is None
        assert module["average_score"] is None
        assert module["latest_score"] is None


def test_module_progress_latest_score(app):
    """Verifies the latest score need not be the highest score."""
    attempt = make_attempt(
        7, 1, 1, 0.0, "completed", 6
    )

    DB.session.add(attempt)
    DB.session.commit()

    progress = SERVICE.get_module_progress(1)

    phishing = progress[0]

    assert phishing["attempt_count"] == 3
    assert phishing["highest_score"] == 100.0
    assert phishing["average_score"] == 50.0
    assert phishing["latest_score"] == 0.0


# Overall user progress tests.


def test_get_user_progress(app):
    """Verifies overall training completion and performance."""
    progress = SERVICE.get_user_progress(1)

    assert progress["total_modules"] == 3
    assert progress["completed_modules"] == 2
    assert progress["remaining_modules"] == 1
    assert progress["completion_percentage"] == 66.67
    assert progress["total_attempts"] == 3
    assert progress["average_score"] == 83.33
    assert progress["highest_score"] == 100.0
    assert len(progress["modules"]) == 3


def test_get_user_progress_new_user(app):
    """Verifies progress for users without completed attempts."""
    progress = SERVICE.get_user_progress(3)

    assert progress["total_modules"] == 3
    assert progress["completed_modules"] == 0
    assert progress["remaining_modules"] == 3
    assert progress["completion_percentage"] == 0.0
    assert progress["total_attempts"] == 0
    assert progress["average_score"] is None
    assert progress["highest_score"] is None


def test_get_user_progress_other_user(app):
    """Verifies progress calculations remain user-specific."""
    progress = SERVICE.get_user_progress(2)

    assert progress["total_modules"] == 3
    assert progress["completed_modules"] == 1
    assert progress["remaining_modules"] == 2
    assert progress["completion_percentage"] == 33.33
    assert progress["total_attempts"] == 1
    assert progress["average_score"] == 100.0


def test_get_user_progress_all_modules_completed(app):
    """Verifies completion reaches 100 percent."""
    attempt = make_attempt(
        7, 1, 3, 100.0, "completed", 6
    )

    DB.session.add(attempt)
    DB.session.commit()

    progress = SERVICE.get_user_progress(1)

    assert progress["completed_modules"] == 3
    assert progress["remaining_modules"] == 0
    assert progress["completion_percentage"] == 100.0
    assert progress["total_attempts"] == 4


def test_get_user_progress_no_modules(app):
    """Verifies progress calculations when no modules exist."""
    with mock.patch.object(
        SERVICE,
        "_build_module_progress",
        return_value=[],
    ):
        progress = SERVICE.get_user_progress(3)

    assert progress["total_modules"] == 0
    assert progress["completed_modules"] == 0
    assert progress["remaining_modules"] == 0
    assert progress["completion_percentage"] == 0.0
    assert progress["total_attempts"] == 0
    assert progress["modules"] == []


# Result serialization tests.


def test_serialize_result(app):
    """Verifies all serialized result fields."""
    attempt = SERVICE.get_result(1, 1)

    result = SERVICE.serialize_result(attempt)

    assert result == {
        "attempt_id": 1,
        "module_id": 1,
        "module_name": "Phishing Awareness",
        "score": 50.0,
        "total_questions": 2,
        "correct_answers": 1,
        "incorrect_answers": 1,
        "completion_status": "completed",
        "started_at": "2026-01-01T10:00:00",
        "completed_at": "2026-01-01T10:30:00",
    }


def test_serialize_perfect_result(app):
    """Verifies serialization of a perfect training score."""
    attempt = SERVICE.get_result(2, 1)

    result = SERVICE.serialize_result(attempt)

    assert result["score"] == 100.0
    assert result["total_questions"] == 2
    assert result["correct_answers"] == 2
    assert result["incorrect_answers"] == 0


def test_serialize_result_missing_timestamps():
    """Verifies optional timestamps are serialized as None."""
    attempt = models.TrainingAttempt(
        attempt_id=1,
        module_id=1,
        score=None,
        completion_status="in_progress",
        started_at=None,
        completed_at=None,
    )

    attempt.module = models.TrainingModule(
        module_id=1,
        module_name="Test Module",
    )

    result = SERVICE.serialize_result(attempt)

    assert result["started_at"] is None
    assert result["completed_at"] is None
    assert result["total_questions"] == 0
    assert result["correct_answers"] == 0
    assert result["incorrect_answers"] == 0


# Incorrect answer serialization tests.


def test_serialize_incorrect_response(app):
    """Verifies educational feedback for incorrect responses."""
    response = DB.session.get(
        models.TrainingResponse,
        2,
    )

    result = SERVICE.serialize_incorrect_response(response)

    assert result == {
        "scenario_id": 2,
        "prompt": "Should you open an unknown attachment?",
        "selected_answer": "Open the attachment immediately.",
        "correct_answer": "Do not open the attachment.",
        "explanation": "Unknown attachments may be dangerous.",
        "is_correct": False,
    }


def test_serialize_incorrect_response_without_correct_answer(app):
    """Verifies handling of scenarios without a correct option."""
    answer = DB.session.get(models.AnswerOption, 3)
    answer.is_correct = 0

    DB.session.commit()

    response = DB.session.get(
        models.TrainingResponse,
        2,
    )

    result = SERVICE.serialize_incorrect_response(response)

    assert result["correct_answer"] is None
    assert result["selected_answer"] == (
        "Open the attachment immediately."
    )
    assert result["is_correct"] is False


# API authentication tests.


@pytest.mark.parametrize(
    "endpoint",
    [
        "/results",
        "/progress",
        "/api/results",
        "/api/results/1",
        "/api/results/1/incorrect",
        "/api/progress",
    ],
)
def test_guest_access_denied(client, endpoint):
    """Verifies all results routes require authentication."""
    response = client.get(endpoint)

    assert response.status_code == 401


# Results API tests.


def test_results_api(client):
    """Verifies retrieval of completed results through the API."""
    login_as(client, 1)

    response = client.get("/api/results")

    assert response.status_code == 200

    data = response.get_json()

    assert len(data) == 3
    assert [result["attempt_id"] for result in data] == [3, 2, 1]


def test_results_api_empty(client):
    """Verifies an empty result list for new users."""
    login_as(client, 3)

    response = client.get("/api/results")

    assert response.status_code == 200
    assert response.get_json() == []


def test_results_api_other_user(client):
    """Verifies the API only returns the authenticated user's results."""
    login_as(client, 2)

    response = client.get("/api/results")

    assert response.status_code == 200

    data = response.get_json()

    assert len(data) == 1
    assert data[0]["attempt_id"] == 5


def test_individual_result_api(client):
    """Verifies retrieval of an individual training result."""
    login_as(client, 1)

    response = client.get("/api/results/1")

    assert response.status_code == 200

    data = response.get_json()

    assert data["attempt_id"] == 1
    assert data["score"] == 50.0
    assert data["correct_answers"] == 1
    assert data["incorrect_answers"] == 1


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/results/999",
        "/api/results/999/incorrect",
        "/api/results/5",
        "/api/results/5/incorrect",
    ],
)
def test_result_not_found_or_not_owned(client, endpoint):
    """Verifies missing and unauthorized results return HTTP 404."""
    login_as(client, 1)

    response = client.get(endpoint)

    assert response.status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/results/4",
        "/api/results/4/incorrect",
        "/api/results/6",
        "/api/results/6/incorrect",
    ],
)
def test_incomplete_result_api(client, endpoint):
    """Verifies incomplete results return HTTP 409."""
    login_as(client, 1)

    response = client.get(endpoint)

    assert response.status_code == 409


# Incorrect answers API tests.


def test_incorrect_answers_api(client):
    """Verifies incorrect answer review through the API."""
    login_as(client, 1)

    response = client.get("/api/results/1/incorrect")

    assert response.status_code == 200

    data = response.get_json()

    assert len(data) == 1
    assert data[0]["scenario_id"] == 2
    assert data[0]["is_correct"] is False
    assert data[0]["correct_answer"] == (
        "Do not open the attachment."
    )


def test_incorrect_answers_api_empty(client):
    """Verifies perfect attempts return no incorrect answers."""
    login_as(client, 1)

    response = client.get("/api/results/2/incorrect")

    assert response.status_code == 200
    assert response.get_json() == []


# Progress API tests.


def test_progress_api(client):
    """Verifies overall progress through the API."""
    login_as(client, 1)

    response = client.get("/api/progress")

    assert response.status_code == 200

    data = response.get_json()

    assert data["total_modules"] == 3
    assert data["completed_modules"] == 2
    assert data["remaining_modules"] == 1
    assert data["completion_percentage"] == 66.67
    assert data["average_score"] == 83.33


def test_progress_api_new_user(client):
    """Verifies progress responses for new users."""
    login_as(client, 3)

    response = client.get("/api/progress")

    assert response.status_code == 200

    data = response.get_json()

    assert data["completed_modules"] == 0
    assert data["completion_percentage"] == 0.0
    assert data["average_score"] is None
    assert data["highest_score"] is None


# Results and progress page tests.


def test_results_page(client):
    """Verifies results are supplied to the results template."""
    login_as(client, 1)

    with mock.patch(
        "backend.results.flask.render_template",
        return_value="Results page",
    ) as render:
        response = client.get("/results")

    assert response.status_code == 200

    render.assert_called_once()

    args, kwargs = render.call_args

    assert args[0] == "results.html"
    assert len(kwargs["results"]) == 3


def test_results_page_empty(client):
    """Verifies the results template receives an empty result list."""
    login_as(client, 3)

    with mock.patch(
        "backend.results.flask.render_template",
        return_value="Results page",
    ) as render:
        response = client.get("/results")

    assert response.status_code == 200

    render.assert_called_once_with(
        "results.html",
        results=[],
    )


def test_progress_page(client):
    """Verifies progress is supplied to the progress template."""
    login_as(client, 1)

    with mock.patch(
        "backend.results.flask.render_template",
        return_value="Progress page",
    ) as render:
        response = client.get("/progress")

    assert response.status_code == 200

    render.assert_called_once()

    args, kwargs = render.call_args

    assert args[0] == "progress.html"
    assert kwargs["progress"]["completed_modules"] == 2
    assert kwargs["progress"]["completion_percentage"] == 66.67