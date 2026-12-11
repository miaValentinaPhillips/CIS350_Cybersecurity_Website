"""Tests training operations and the training attempt lifecycle."""

from unittest import mock

import flask
import flask_wtf
import pytest
from sqlalchemy import exc
from werkzeug import exceptions

import config
from backend import admin
from backend import auth
from backend import database
from backend import models
from backend import results
from backend import training

DB = database.db
SERVICE = training.TrainingService


@pytest.fixture
def clients():
    """Creates separate learner and administrator clients."""
    app = flask.Flask(__name__)
    app.config.from_object(config.TestingConfig)

    flask_wtf.CSRFProtect(app)
    database.DatabaseManager.init_app(app)
    auth.AuthenticationService.init_app(app)
    training.TrainingService.init_app(app)
    admin.AdministratorService.init_app(app)
    results.ResultsService.init_app(app)

    try:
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

            DB.session.add_all(users)
            DB.session.commit()

            user_ids = [user.user_id for user in users]

        test_clients = [app.test_client() for _ in user_ids]

        for client, user_id in zip(
            test_clients, user_ids, strict=True
        ):
            with client.session_transaction() as session:
                session["_user_id"] = str(user_id)
                session["_fresh"] = True

        yield test_clients

    finally:
        with app.app_context():
            DB.session.remove()
            DB.engine.dispose()


@pytest.fixture
def learner(clients):
    """Returns the authenticated learner client."""
    return clients[0]


@pytest.fixture
def app(clients):
    """Provides an application context for service tests."""
    with clients[0].application.app_context():
        yield clients[0].application


def start_attempt(client, module_id=1):
    """Starts a training attempt and returns its identifier."""
    response = client.post(f"/training/{module_id}/start")

    assert response.status_code == 201

    return response.get_json()["attempt_id"]


def attempt_path(attempt_id):
    """Returns the base URL for a training attempt."""
    return f"/training/attempt/{attempt_id}"


def make_answer(scenario):
    """Creates an answer submission from a serialized scenario."""
    return {
        "scenario_id": scenario["scenario_id"],
        "selected_answer_id": (
            scenario["answer_options"][0]["answer_id"]
        ),
    }


def create_empty_module():
    """Creates a module without active training scenarios."""
    module = models.TrainingModule(
        module_name="Empty Module",
        description="Module without scenarios.",
        category="testing",
        difficulty="beginner",
    )

    DB.session.add(module)
    DB.session.commit()

    return module


# Existing training lifecycle regression tests.


def test_resume_then_abandon_unblocks_admin_scenario_edit(clients):
    """Verifies abandoning an attempt permits administrative edits."""
    learner, administrator = clients

    started = learner.post("/training/1/start")

    assert started.status_code == 201

    attempt_id = started.get_json()["attempt_id"]
    attempt_url = attempt_path(attempt_id)

    scenario = learner.get(f"{attempt_url}/next").get_json()
    scenario_id = scenario["scenario_id"]
    answer = make_answer(scenario)

    submitted = learner.post(
        f"{attempt_url}/answer",
        json=answer,
    )

    assert submitted.status_code == 200
    assert submitted.get_json()["is_complete"] is False

    resumed = learner.post("/training/1/start")

    assert resumed.status_code == 200
    assert resumed.get_json() == started.get_json()

    next_scenario = learner.get(
        f"{attempt_url}/next"
    ).get_json()

    assert next_scenario["scenario_id"] != scenario_id

    edit_url = f"/api/admin/scenarios/{scenario_id}"

    edit = {
        "prompt": "What should you do with a suspicious email?",
        "explanation": "Use your organization's reporting process.",
        "answer_options": [
            {
                "answer_text": "Report it",
                "is_correct": True,
            },
            {
                "answer_text": "Reply to the sender",
                "is_correct": False,
            },
        ],
    }

    abandon_url = f"{attempt_url}/abandon"

    assert administrator.post(abandon_url).status_code == 404

    blocked_edit = administrator.put(edit_url, json=edit)

    assert blocked_edit.status_code == 400
    assert "active training attempts" in (
        blocked_edit.get_json()["error"]
    )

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

    rejected = learner.post(
        f"{attempt_url}/answer",
        json=answer,
    )

    assert rejected.status_code == 400
    assert learner.get("/api/results").get_json() == []

    saved_edit = administrator.put(edit_url, json=edit)

    assert saved_edit.status_code == 200
    assert saved_edit.get_json()["prompt"] == edit["prompt"]

    with learner.application.app_context():
        attempt = DB.session.get(
            models.TrainingAttempt,
            attempt_id,
        )

        assert attempt.score is None
        assert len(attempt.responses) == 1
        assert attempt.responses[0].scenario_id == scenario_id

    restarted = learner.post("/training/1/start")

    assert restarted.status_code == 201
    assert restarted.get_json()["attempt_id"] != attempt_id


def test_resume_keeps_legacy_attempt_with_more_answers(clients):
    """Verifies resuming preserves the attempt with more progress."""
    learner, administrator = clients

    with learner.application.app_context():
        older = models.TrainingAttempt(
            user_id=1,
            module_id=1,
        )

        older.responses.append(
            models.TrainingResponse(
                scenario_id=1,
                selected_answer_id=2,
                is_correct=1,
            )
        )

        DB.session.add(older)
        DB.session.flush()

        newer = models.TrainingAttempt(
            user_id=1,
            module_id=1,
        )

        DB.session.add(newer)
        DB.session.commit()

        older_id = older.attempt_id
        newer_id = newer.attempt_id

    resumed = learner.post("/training/1/start")

    assert resumed.status_code == 200
    assert resumed.get_json()["attempt_id"] == older_id

    another_learner = administrator.post("/training/1/start")

    assert another_learner.status_code == 201
    assert another_learner.get_json()["attempt_id"] not in (
        older_id,
        newer_id,
    )

    with learner.application.app_context():
        duplicate = DB.session.get(
            models.TrainingAttempt,
            newer_id,
        )

        assert duplicate.completion_status == "abandoned"
        assert duplicate.score is None


def test_completed_attempt_cannot_be_abandoned(clients):
    """Verifies completed attempts cannot be abandoned."""
    learner, _ = clients

    attempt_id = start_attempt(learner)
    attempt_url = attempt_path(attempt_id)

    for _ in range(3):
        scenario = learner.get(
            f"{attempt_url}/next"
        ).get_json()

        submitted = learner.post(
            f"{attempt_url}/answer",
            json=make_answer(scenario),
        )

        assert submitted.status_code == 200

    feedback = submitted.get_json()

    assert feedback["is_complete"] is True
    assert learner.post(
        f"{attempt_url}/abandon"
    ).status_code == 409

    completed = learner.get(
        f"{attempt_url}/next"
    ).get_json()

    assert completed == {
        "is_complete": True,
        "score": feedback["score"],
    }


# Training module retrieval tests.


def test_get_modules(app):
    """Verifies all available training modules are returned."""
    modules = SERVICE.get_modules()

    assert len(modules) == 5

    assert [module.module_id for module in modules] == [
        1, 2, 3, 4, 5
    ]


def test_get_modules_by_category(app):
    """Verifies modules can be filtered by category."""
    modules = SERVICE.get_modules(category="phishing")

    assert len(modules) == 1
    assert modules[0].category == "phishing"


def test_get_modules_by_difficulty(app):
    """Verifies modules can be filtered by difficulty."""
    modules = SERVICE.get_modules(difficulty="beginner")

    assert modules
    assert all(
        module.difficulty == "beginner"
        for module in modules
    )


def test_get_modules_combined_filters(app):
    """Verifies category and difficulty filters work together."""
    modules = SERVICE.get_modules(
        category="phishing",
        difficulty="beginner",
    )

    assert len(modules) == 1
    assert modules[0].module_id == 1


def test_get_modules_no_matches(app):
    """Verifies unmatched filters return an empty list."""
    assert SERVICE.get_modules(category="unknown") == []


def test_get_module(app):
    """Verifies retrieval of a specific training module."""
    module = SERVICE.get_module(1)

    assert module.module_id == 1
    assert module.module_name == "Phishing Awareness"


def test_get_missing_module(app):
    """Verifies missing modules raise HTTP 404."""
    with pytest.raises(exceptions.NotFound):
        SERVICE.get_module(999)


def test_get_active_scenarios(app):
    """Verifies inactive scenarios are excluded."""
    scenario = DB.session.get(models.TrainingScenario, 1)
    scenario.is_active = 0

    DB.session.commit()

    scenarios = SERVICE.get_scenarios(1)

    assert len(scenarios) == 2
    assert all(
        scenario.is_active == 1
        for scenario in scenarios
    )


# Training attempt creation tests.


def test_start_attempt_service(app):
    """Verifies a new attempt is created and persisted."""
    attempt, created = SERVICE.start_attempt(1, 1)

    assert created is True
    assert attempt.user_id == 1
    assert attempt.module_id == 1
    assert attempt.completion_status == "in_progress"
    assert attempt.score is None


def test_start_attempt_missing_module(learner):
    """Verifies starting a nonexistent module returns HTTP 404."""
    response = learner.post("/training/999/start")

    assert response.status_code == 404


def test_start_attempt_empty_module(app):
    """Verifies modules without scenarios cannot be started."""
    module = create_empty_module()

    with pytest.raises(
        ValueError,
        match="Training module contains no scenarios",
    ):
        SERVICE.start_attempt(1, module.module_id)


def test_start_attempt_invalid_answer_options(app):
    """Verifies scenarios without correct answers are rejected."""
    scenario = DB.session.get(models.TrainingScenario, 1)

    for answer in scenario.answer_options:
        answer.is_correct = 0

    DB.session.commit()

    with pytest.raises(
        ValueError,
        match="A training scenario has invalid answer options",
    ):
        SERVICE.start_attempt(1, 1)


def test_start_attempt_database_failure(app):
    """Verifies failed attempt creation rolls back changes."""
    with mock.patch.object(
        DB.session,
        "commit",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        with pytest.raises(exc.SQLAlchemyError):
            SERVICE.start_attempt(1, 1)

    attempts = DB.session.execute(
        DB.select(models.TrainingAttempt)
    ).scalars().all()

    assert attempts == []


def test_resume_attempt_service(app):
    """Verifies starting twice resumes the existing attempt."""
    first, first_created = SERVICE.start_attempt(1, 1)
    second, second_created = SERVICE.start_attempt(1, 1)

    assert first_created is True
    assert second_created is False
    assert first.attempt_id == second.attempt_id


# Attempt ownership tests.


def test_get_attempt(app):
    """Verifies an attempt can be retrieved by its owner."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    retrieved = SERVICE.get_attempt(attempt.attempt_id, 1)

    assert retrieved.attempt_id == attempt.attempt_id


def test_get_missing_attempt(app):
    """Verifies nonexistent attempts raise HTTP 404."""
    with pytest.raises(exceptions.NotFound):
        SERVICE.get_attempt(999, 1)


def test_get_other_users_attempt(app):
    """Verifies users cannot access another learner's attempt."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    with pytest.raises(exceptions.NotFound):
        SERVICE.get_attempt(attempt.attempt_id, 2)


@pytest.mark.parametrize(
    "method,suffix",
    [
        ("GET", ""),
        ("GET", "/next"),
        ("POST", "/answer"),
        ("POST", "/abandon"),
    ],
)
def test_attempt_api_ownership(clients, method, suffix):
    """Verifies attempt routes enforce user ownership."""
    learner, administrator = clients

    attempt_id = start_attempt(learner)

    response = administrator.open(
        attempt_path(attempt_id) + suffix,
        method=method,
        json={
            "scenario_id": 1,
            "selected_answer_id": 1,
        },
    )

    assert response.status_code == 404


# Attempt abandonment tests.


def test_abandon_attempt_service(app):
    """Verifies an active attempt becomes abandoned."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    attempt_id = attempt.attempt_id

    SERVICE.abandon_attempt(attempt_id, 1)

    saved = SERVICE.get_attempt(attempt_id, 1)

    assert saved.completion_status == "abandoned"
    assert saved.score is None


def test_abandon_attempt_database_failure(app):
    """Verifies failed abandonment rolls back the status change."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    attempt_id = attempt.attempt_id

    with mock.patch.object(
        DB.session,
        "commit",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        with pytest.raises(exc.SQLAlchemyError):
            SERVICE.abandon_attempt(attempt_id, 1)

    saved = SERVICE.get_attempt(attempt_id, 1)

    assert saved.completion_status == "in_progress"


# Next scenario retrieval tests.


def test_get_next_scenario(app):
    """Verifies the first unanswered scenario is returned."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    scenario = SERVICE.get_next_scenario(attempt)

    assert scenario.scenario_id == 1


def test_get_next_scenario_preloaded(app):
    """Verifies previously loaded scenarios can be reused."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenarios = SERVICE.get_scenarios(1)

    scenario = SERVICE.get_next_scenario(
        attempt,
        scenarios,
    )

    assert scenario.scenario_id == scenarios[0].scenario_id


def test_get_next_scenario_empty(app):
    """Verifies no scenario is returned for an empty collection."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    assert SERVICE.get_next_scenario(attempt, []) is None


def test_get_next_scenario_all_answered(app):
    """Verifies no scenario remains after all answers are submitted."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    for scenario in SERVICE.get_scenarios(1):
        SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            scenario.scenario_id,
            scenario.answer_options[0].answer_id,
        )

    assert SERVICE.get_next_scenario(attempt) is None


# Answer submission tests.


@pytest.mark.parametrize("correct", [True, False])
def test_submit_answer_feedback(app, correct):
    """Verifies correct and incorrect answers produce feedback."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_next_scenario(attempt)

    answer = next(
        answer
        for answer in scenario.answer_options
        if bool(answer.is_correct) == correct
    )

    feedback = SERVICE.submit_answer(
        attempt.attempt_id,
        1,
        scenario.scenario_id,
        answer.answer_id,
    )

    assert feedback["is_correct"] is correct
    assert feedback["explanation"] == scenario.explanation
    assert feedback["progress"] == 33.33
    assert feedback["is_complete"] is False
    assert feedback["score"] is None


def test_submit_answer_missing_scenario(app):
    """Verifies nonexistent scenarios are rejected."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    with pytest.raises(
        ValueError,
        match="Training scenario does not exist",
    ):
        SERVICE.submit_answer(
            attempt.attempt_id, 1, 999, 1
        )


def test_submit_answer_wrong_module(app):
    """Verifies scenarios must belong to the current module."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_scenarios(2)[0]

    with pytest.raises(
        ValueError,
        match="Scenario does not belong to this training module",
    ):
        SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            scenario.scenario_id,
            scenario.answer_options[0].answer_id,
        )


def test_submit_answer_inactive_scenario(app):
    """Verifies inactive scenarios cannot receive answers."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_next_scenario(attempt)

    scenario.is_active = 0

    DB.session.commit()

    with pytest.raises(
        ValueError,
        match="Training scenario is inactive",
    ):
        SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            scenario.scenario_id,
            scenario.answer_options[0].answer_id,
        )


def test_submit_answer_changed_content(app):
    """Verifies changed training content invalidates the attempt."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    first = SERVICE.get_next_scenario(attempt)

    SERVICE.submit_answer(
        attempt.attempt_id,
        1,
        first.scenario_id,
        first.answer_options[0].answer_id,
    )

    # Simulates historical or externally modified training content.
    first.is_active = 0

    DB.session.commit()

    second = SERVICE.get_next_scenario(attempt)

    with pytest.raises(
        ValueError,
        match="Training content changed during this attempt",
    ):
        SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            second.scenario_id,
            second.answer_options[0].answer_id,
        )


def test_submit_duplicate_answer(app):
    """Verifies previously answered scenarios are rejected."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_next_scenario(attempt)

    arguments = (
        attempt.attempt_id,
        1,
        scenario.scenario_id,
        scenario.answer_options[0].answer_id,
    )

    SERVICE.submit_answer(*arguments)

    with pytest.raises(
        ValueError,
        match="This scenario has already been answered",
    ):
        SERVICE.submit_answer(*arguments)

    assert len(attempt.responses) == 1


def test_submit_answer_out_of_order(app):
    """Verifies learners cannot skip the current question."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_scenarios(1)[1]

    with pytest.raises(
        ValueError,
        match="Answer the current scenario first",
    ):
        SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            scenario.scenario_id,
            scenario.answer_options[0].answer_id,
        )


def test_submit_answer_invalid_answer_id(app):
    """Verifies answers must belong to the current scenario."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_next_scenario(attempt)

    with pytest.raises(ValueError):
        SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            scenario.scenario_id,
            999999,
        )

    assert len(attempt.responses) == 0


def test_submit_answer_abandoned_attempt(app):
    """Verifies abandoned attempts reject new answers."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    attempt_id = attempt.attempt_id
    scenario = SERVICE.get_next_scenario(attempt)

    SERVICE.abandon_attempt(attempt_id, 1)

    with pytest.raises(
        ValueError,
        match="Training attempt is not active",
    ):
        SERVICE.submit_answer(
            attempt_id,
            1,
            scenario.scenario_id,
            scenario.answer_options[0].answer_id,
        )


def test_submit_answer_status_conflict(app):
    """Verifies answers are rejected if the attempt becomes inactive."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenario = SERVICE.get_next_scenario(attempt)

    with mock.patch.object(
        SERVICE,
        "_update_active_attempt_status",
        return_value=False,
    ):
        with pytest.raises(
            ValueError,
            match="Training attempt is not active",
        ):
            SERVICE.submit_answer(
                attempt.attempt_id,
                1,
                scenario.scenario_id,
                scenario.answer_options[0].answer_id,
            )

    assert len(attempt.responses) == 0


def test_submit_answer_database_failure(app):
    """Verifies failed answer submissions roll back changes."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    attempt_id = attempt.attempt_id
    scenario = SERVICE.get_next_scenario(attempt)

    with mock.patch.object(
        DB.session,
        "commit",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        with pytest.raises(exc.SQLAlchemyError):
            SERVICE.submit_answer(
                attempt_id,
                1,
                scenario.scenario_id,
                scenario.answer_options[0].answer_id,
            )

    saved = SERVICE.get_attempt(attempt_id, 1)

    assert len(saved.responses) == 0
    assert saved.score is None
    assert saved.completion_status == "in_progress"


# Training completion tests.


def test_complete_incomplete_attempt(app):
    """Verifies incomplete attempts cannot receive final scores."""
    attempt, _ = SERVICE.start_attempt(1, 1)

    required_ids = [
        scenario.scenario_id
        for scenario in SERVICE.get_scenarios(1)
    ]

    with pytest.raises(
        ValueError,
        match="Training attempt is incomplete",
    ):
        SERVICE.complete_attempt(
            attempt,
            required_ids,
        )

    assert attempt.score is None


@pytest.mark.parametrize(
    "correct_flags,expected_score",
    [
        ([True, True, True], 100.0),
        ([False, False, False], 0.0),
        ([True, False, False], 33.33),
        ([True, True, False], 66.67),
    ],
)
def test_complete_attempt_score(
    app,
    correct_flags,
    expected_score,
):
    """Verifies completed attempts store accurate final scores."""
    attempt, _ = SERVICE.start_attempt(1, 1)
    scenarios = SERVICE.get_scenarios(1)

    for scenario, correct in zip(
        scenarios,
        correct_flags,
        strict=True,
    ):
        answer = next(
            answer
            for answer in scenario.answer_options
            if bool(answer.is_correct) == correct
        )

        feedback = SERVICE.submit_answer(
            attempt.attempt_id,
            1,
            scenario.scenario_id,
            answer.answer_id,
        )

    assert feedback["is_complete"] is True
    assert feedback["progress"] == 100.0
    assert feedback["score"] == expected_score
    assert attempt.score == expected_score
    assert attempt.completion_status == "completed"
    assert attempt.completed_at is not None
    assert len(attempt.responses) == 3


# Scenario serialization tests.


def test_serialize_scenario(app):
    """Verifies scenarios contain the required frontend fields."""
    scenario = SERVICE.get_scenarios(1)[0]

    serialized = SERVICE.serialize_scenario(scenario)

    assert serialized["scenario_id"] == scenario.scenario_id
    assert serialized["prompt"] == scenario.prompt
    assert len(serialized["answer_options"]) == 4


def test_serialize_scenario_hides_correct_answers(app):
    """Verifies correct answers are not exposed before submission."""
    scenario = SERVICE.get_scenarios(1)[0]

    serialized = SERVICE.serialize_scenario(scenario)

    assert "explanation" not in serialized
    assert "is_correct" not in serialized

    for answer in serialized["answer_options"]:
        assert set(answer) == {
            "answer_id",
            "answer_text",
        }


# Training module API tests.


def test_training_modules_api(learner):
    """Verifies available modules are returned through the API."""
    response = learner.get("/training")

    assert response.status_code == 200

    modules = response.get_json()

    assert len(modules) == 5

    assert set(modules[0]) == {
        "module_id",
        "module_name",
        "description",
        "category",
        "difficulty",
    }


@pytest.mark.parametrize(
    "filters,expected_category,expected_difficulty",
    [
        ({"category": "phishing"}, "phishing", None),
        ({"difficulty": "beginner"}, None, "beginner"),
        (
            {
                "category": "phishing",
                "difficulty": "beginner",
            },
            "phishing",
            "beginner",
        ),
    ],
)
def test_training_modules_api_filters(
    learner,
    filters,
    expected_category,
    expected_difficulty,
):
    """Verifies training module API filters."""
    response = learner.get(
        "/training",
        query_string=filters,
    )

    assert response.status_code == 200

    modules = response.get_json()

    assert modules

    for module in modules:
        if expected_category:
            assert module["category"] == expected_category

        if expected_difficulty:
            assert module["difficulty"] == expected_difficulty


def test_training_modules_api_empty(learner):
    """Verifies unmatched filters return an empty response."""
    response = learner.get(
        "/training",
        query_string={"category": "unknown"},
    )

    assert response.status_code == 200
    assert response.get_json() == []


# Training start API error tests.


def test_start_training_api_empty_module(learner):
    """Verifies invalid training modules return HTTP 400."""
    with learner.application.app_context():
        module = create_empty_module()
        module_id = module.module_id

    response = learner.post(
        f"/training/{module_id}/start"
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "Training module contains no scenarios."
    )


def test_start_training_api_database_error(learner):
    """Verifies database failures return HTTP 500."""
    with mock.patch.object(
        SERVICE,
        "start_attempt",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        response = learner.post("/training/1/start")

    assert response.status_code == 500
    assert response.get_json()["error"] == (
        "Unable to start training."
    )


# Training page tests.


def test_training_attempt_page(learner):
    """Verifies the training template receives attempt information."""
    attempt_id = start_attempt(learner)

    with mock.patch(
        "backend.training.flask.render_template",
        return_value="Training page",
    ) as render:
        response = learner.get(attempt_path(attempt_id))

    assert response.status_code == 200

    render.assert_called_once_with(
        "training.html",
        attempt_id=attempt_id,
        module_name="Phishing Awareness",
        module_category="phishing",
        completion_status="in_progress",
    )


# Next scenario API tests.


def test_next_scenario_api(learner):
    """Verifies the next question includes current progress."""
    attempt_id = start_attempt(learner)

    response = learner.get(
        f"{attempt_path(attempt_id)}/next"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["scenario_id"] == 1
    assert data["progress"] == 0.0
    assert len(data["answer_options"]) == 4


def test_next_scenario_api_no_remaining_scenarios(learner):
    """Verifies missing active scenarios return HTTP 409."""
    attempt_id = start_attempt(learner)

    with learner.application.app_context():
        for scenario in SERVICE.get_scenarios(1):
            scenario.is_active = 0

        DB.session.commit()

    response = learner.get(
        f"{attempt_path(attempt_id)}/next"
    )

    assert response.status_code == 409
    assert response.get_json()["error"] == (
        "No unanswered active scenarios remain."
    )


# Answer API validation tests.


@pytest.mark.parametrize(
    "payload",
    [
        [],
        "invalid",
        123,
        True,
    ],
)
def test_answer_api_invalid_json(learner, payload):
    """Verifies answer submissions require a JSON object."""
    attempt_id = start_attempt(learner)

    response = learner.post(
        f"{attempt_path(attempt_id)}/answer",
        json=payload,
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "Invalid request data."
    )


def test_answer_api_missing_json(learner):
    """Verifies requests without JSON data are rejected."""
    attempt_id = start_attempt(learner)

    response = learner.post(
        f"{attempt_path(attempt_id)}/answer"
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "scenario_id,answer_id",
    [
        (None, 1),
        (1, None),
        (True, 1),
        (1, True),
        ("1", 1),
        (1, "1"),
        (1.5, 1),
        (1, 1.5),
        (0, 1),
        (1, 0),
        (-1, 1),
        (1, -1),
    ],
)
def test_answer_api_invalid_identifiers(
    learner,
    scenario_id,
    answer_id,
):
    """Verifies answer identifiers must be positive integers."""
    attempt_id = start_attempt(learner)

    response = learner.post(
        f"{attempt_path(attempt_id)}/answer",
        json={
            "scenario_id": scenario_id,
            "selected_answer_id": answer_id,
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "Valid scenario and answer IDs are required."
    )


def test_answer_api_missing_scenario(learner):
    """Verifies invalid scenarios return HTTP 400."""
    attempt_id = start_attempt(learner)

    response = learner.post(
        f"{attempt_path(attempt_id)}/answer",
        json={
            "scenario_id": 999,
            "selected_answer_id": 1,
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "Training scenario does not exist."
    )


# Answer API database error tests.


def test_answer_api_integrity_error(learner):
    """Verifies database integrity conflicts return HTTP 409."""
    attempt_id = start_attempt(learner)

    error = exc.IntegrityError(
        "statement",
        {},
        Exception("Integrity conflict"),
    )

    with mock.patch.object(
        SERVICE,
        "submit_answer",
        side_effect=error,
    ):
        response = learner.post(
            f"{attempt_path(attempt_id)}/answer",
            json={
                "scenario_id": 1,
                "selected_answer_id": 1,
            },
        )

    assert response.status_code == 409
    assert response.get_json()["error"] == (
        "Answer conflicts with an existing response."
    )


def test_answer_api_database_error(learner):
    """Verifies unexpected database failures return HTTP 500."""
    attempt_id = start_attempt(learner)

    with mock.patch.object(
        SERVICE,
        "submit_answer",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        response = learner.post(
            f"{attempt_path(attempt_id)}/answer",
            json={
                "scenario_id": 1,
                "selected_answer_id": 1,
            },
        )

    assert response.status_code == 500
    assert response.get_json()["error"] == (
        "Unable to save training answer."
    )


# Training authentication tests.


@pytest.mark.parametrize(
    "method,endpoint",
    [
        ("GET", "/training"),
        ("POST", "/training/1/start"),
        ("GET", "/training/attempt/1"),
        ("GET", "/training/attempt/1/next"),
        ("POST", "/training/attempt/1/answer"),
        ("POST", "/training/attempt/1/abandon"),
    ],
)
def test_guest_training_access_denied(
    clients,
    method,
    endpoint,
):
    """Verifies training routes require authentication."""
    guest = clients[0].application.test_client()

    response = guest.open(
        endpoint,
        method=method,
        json={
            "scenario_id": 1,
            "selected_answer_id": 1,
        },
    )

    assert response.status_code in (302, 401)