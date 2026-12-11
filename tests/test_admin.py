"""Tests for administrative training content operations."""

from unittest import mock

import flask
import flask_login
import pytest
from sqlalchemy import exc
from werkzeug import exceptions

from backend import admin
from backend import database
from backend import models

SERVICE = admin.AdministratorService
DB = database.db
BASE_URL = "/api/admin/scenarios"


@pytest.fixture
def app():
    """Creates an isolated application for administrator testing."""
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
    """Authenticates the test client as the specified user."""
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def make_answer_options():
    """Creates a valid collection of answer options."""
    return [
        {
            "answer_text": "Correct answer",
            "is_correct": True,
        },
        {
            "answer_text": "Incorrect answer",
            "is_correct": False,
        },
    ]


def make_payload(**overrides):
    """Creates valid scenario data with optional field overrides."""
    payload = {
        "module_id": 1,
        "prompt": "Which action is secure?",
        "explanation": "Always verify suspicious requests.",
        "answer_options": make_answer_options(),
    }

    payload.update(overrides)

    return payload


def seed_test_data():
    """Populates the isolated database with administrative records."""
    users = [
        models.User(
            user_id=1,
            username="administrator",
            email="admin@example.com",
            external_auth_id="admin-1",
            role="admin",
        ),
        models.User(
            user_id=2,
            username="student",
            email="student@example.com",
            external_auth_id="student-1",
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
    ]

    DB.session.add_all(users + modules)
    DB.session.flush()

    scenarios = [
        make_scenario(1, 1, "First phishing question", 1),
        make_scenario(2, 1, "Second phishing question", 1),
        make_scenario(3, 2, "Password security question", 1),
        make_scenario(4, 1, "Historical phishing question", 0),
    ]

    DB.session.add_all(scenarios)
    DB.session.commit()


def make_scenario(scenario_id, module_id, prompt, is_active):
    """Creates a scenario with two valid answer options."""
    scenario = SERVICE.build_scenario(
        module_id,
        prompt,
        "Training explanation.",
        make_answer_options(),
    )

    scenario.scenario_id = scenario_id
    scenario.is_active = is_active

    return scenario


def create_active_attempt(module_id=1):
    """Creates an active training attempt for the student."""
    attempt = models.TrainingAttempt(
        user_id=2,
        module_id=module_id,
        completion_status="in_progress",
    )

    DB.session.add(attempt)
    DB.session.commit()

    return attempt


# Scenario retrieval tests.


def test_get_scenarios(app):
    """Verifies retrieval of active scenarios."""
    scenarios = SERVICE.get_scenarios()

    assert [
        scenario.scenario_id for scenario in scenarios
    ] == [1, 2, 3]


def test_get_scenarios_by_module(app):
    """Verifies scenario filtering by module."""
    scenarios = SERVICE.get_scenarios(module_id=1)

    assert [
        scenario.scenario_id for scenario in scenarios
    ] == [1, 2]


def test_get_scenarios_include_inactive(app):
    """Verifies historical scenarios can also be retrieved."""
    scenarios = SERVICE.get_scenarios(
        include_inactive=True,
    )

    assert [
        scenario.scenario_id for scenario in scenarios
    ] == [1, 2, 4, 3]


def test_get_scenarios_empty_module(app):
    """Verifies an unmatched module returns an empty list."""
    assert SERVICE.get_scenarios(module_id=999) == []


def test_get_scenario(app):
    """Verifies retrieval of a specific scenario."""
    scenario = SERVICE.get_scenario(1)

    assert scenario.scenario_id == 1
    assert scenario.module_id == 1
    assert scenario.prompt == "First phishing question"


def test_get_scenario_not_found(app):
    """Verifies missing scenarios return HTTP 404."""
    with pytest.raises(exceptions.NotFound):
        SERVICE.get_scenario(999)


# Scenario validation tests.


def test_validate_scenario(app):
    """Verifies valid scenario information is accepted."""
    SERVICE.validate_scenario(**make_payload())


@pytest.mark.parametrize(
    "module_id",
    [None, True, False, "1", 1.5, 0, -1],
)
def test_validate_invalid_module_id(app, module_id):
    """Verifies invalid module identifiers are rejected."""
    with pytest.raises(
        ValueError,
        match="Invalid training module identifier",
    ):
        SERVICE.validate_scenario(
            **make_payload(module_id=module_id)
        )


def test_validate_missing_module(app):
    """Verifies nonexistent modules are rejected."""
    with pytest.raises(
        ValueError,
        match="Training module does not exist",
    ):
        SERVICE.validate_scenario(
            **make_payload(module_id=999)
        )


@pytest.mark.parametrize("prompt", [None, "", "   ", 123])
def test_validate_invalid_prompt(app, prompt):
    """Verifies invalid scenario prompts are rejected."""
    with pytest.raises(
        ValueError,
        match="Scenario prompt is required",
    ):
        SERVICE.validate_scenario(
            **make_payload(prompt=prompt)
        )


@pytest.mark.parametrize("explanation", [None, "", "   ", 123])
def test_validate_invalid_explanation(app, explanation):
    """Verifies invalid scenario explanations are rejected."""
    with pytest.raises(
        ValueError,
        match="Scenario explanation is required",
    ):
        SERVICE.validate_scenario(
            **make_payload(explanation=explanation)
        )


@pytest.mark.parametrize(
    "answer_options",
    [None, {}, "answers", 123, True],
)
def test_validate_invalid_answer_collection(app, answer_options):
    """Verifies answer options must be provided as a list."""
    with pytest.raises(
        TypeError,
        match="Answer options must be a list",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=answer_options)
        )


@pytest.mark.parametrize(
    "answer_options",
    [
        [],
        [{"answer_text": "Only answer", "is_correct": True}],
    ],
)
def test_validate_insufficient_answers(app, answer_options):
    """Verifies scenarios require at least two answer options."""
    with pytest.raises(
        ValueError,
        match="A scenario must contain at least two answer options",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=answer_options)
        )


@pytest.mark.parametrize("invalid_option", [None, 123, "answer", []])
def test_validate_invalid_answer_option(app, invalid_option):
    """Verifies each answer option must be a dictionary."""
    options = make_answer_options()
    options[1] = invalid_option

    with pytest.raises(
        TypeError,
        match="Invalid answer option",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=options)
        )


@pytest.mark.parametrize("answer_text", [None, "", "   ", 123])
def test_validate_invalid_answer_text(app, answer_text):
    """Verifies answer text is required."""
    options = make_answer_options()
    options[1]["answer_text"] = answer_text

    with pytest.raises(
        ValueError,
        match="Answer text is required",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=options)
        )


@pytest.mark.parametrize(
    "is_correct",
    [None, 0, 1, "true", "false", [], {}],
)
def test_validate_invalid_correctness(app, is_correct):
    """Verifies answer correctness must be a Boolean."""
    options = make_answer_options()
    options[1]["is_correct"] = is_correct

    with pytest.raises(
        ValueError,
        match="Answer correctness must be a Boolean value",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=options)
        )


@pytest.mark.parametrize(
    "duplicate_text",
    [
        "Correct answer",
        "CORRECT ANSWER",
        " correct answer ",
        "Correct Answer",
    ],
)
def test_validate_duplicate_answers(app, duplicate_text):
    """Verifies duplicate answers are rejected after normalization."""
    options = make_answer_options()
    options[1]["answer_text"] = duplicate_text

    with pytest.raises(
        ValueError,
        match="Duplicate answer options are not allowed",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=options)
        )


@pytest.mark.parametrize(
    "correct_flags",
    [
        [False, False],
        [True, True],
    ],
)
def test_validate_invalid_correct_answer_count(app, correct_flags):
    """Verifies scenarios require exactly one correct answer."""
    options = make_answer_options()

    for option, is_correct in zip(
        options,
        correct_flags,
        strict=True,
    ):
        option["is_correct"] = is_correct

    with pytest.raises(
        ValueError,
        match="A scenario must contain exactly one correct answer",
    ):
        SERVICE.validate_scenario(
            **make_payload(answer_options=options)
        )


# Scenario construction tests.


def test_build_scenario():
    """Verifies scenario construction and whitespace removal."""
    options = [
        {
            "answer_text": " Correct answer ",
            "is_correct": True,
        },
        {
            "answer_text": " Incorrect answer ",
            "is_correct": False,
        },
    ]

    scenario = SERVICE.build_scenario(
        module_id=1,
        prompt=" Question ",
        explanation=" Explanation ",
        answer_options=options,
    )

    assert scenario.module_id == 1
    assert scenario.prompt == "Question"
    assert scenario.explanation == "Explanation"
    assert scenario.is_active == 1

    assert len(scenario.answer_options) == 2
    assert scenario.answer_options[0].answer_text == "Correct answer"
    assert scenario.answer_options[0].is_correct == 1
    assert scenario.answer_options[1].is_correct == 0


# Module editability tests.


def test_module_editable(app):
    """Verifies modules without active attempts can be modified."""
    SERVICE.ensure_module_editable(1)


def test_module_not_editable(app):
    """Verifies active training prevents content modifications."""
    create_active_attempt()

    with pytest.raises(
        ValueError,
        match="Cannot modify a module with active training attempts",
    ):
        SERVICE.ensure_module_editable(1)


def test_other_module_remains_editable(app):
    """Verifies active training does not block unrelated modules."""
    create_active_attempt(module_id=1)

    SERVICE.ensure_module_editable(2)


# Scenario creation tests.


def test_add_scenario(app):
    """Verifies new scenarios and answers are persisted."""
    scenario = SERVICE.add_scenario(**make_payload())

    assert scenario.scenario_id is not None
    assert scenario.module_id == 1
    assert scenario.is_active == 1
    assert len(scenario.answer_options) == 2

    saved = DB.session.get(
        models.TrainingScenario,
        scenario.scenario_id,
    )

    assert saved.prompt == "Which action is secure?"


@pytest.mark.parametrize("module_id", [None, 0, -1, True, "1"])
def test_add_scenario_invalid_module(app, module_id):
    """Verifies scenario creation rejects invalid module identifiers."""
    with pytest.raises(ValueError):
        SERVICE.add_scenario(
            **make_payload(module_id=module_id)
        )


def test_add_scenario_active_attempt(app):
    """Verifies scenario creation is blocked during active training."""
    create_active_attempt()

    with pytest.raises(
        ValueError,
        match="Cannot modify a module with active training attempts",
    ):
        SERVICE.add_scenario(**make_payload())


def test_add_scenario_invalid_options_rollback(app):
    """Verifies invalid answer types trigger transaction rollback."""
    with mock.patch.object(
        DB.session,
        "rollback",
        wraps=DB.session.rollback,
    ) as rollback:
        with pytest.raises(TypeError):
            SERVICE.add_scenario(
                **make_payload(answer_options={})
            )

        rollback.assert_called_once()

    assert len(SERVICE.get_scenarios()) == 3


def test_add_scenario_database_error(app):
    """Verifies database failures trigger transaction rollback."""
    with mock.patch.object(
        DB.session,
        "commit",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        with pytest.raises(exc.SQLAlchemyError):
            SERVICE.add_scenario(**make_payload())

    assert len(SERVICE.get_scenarios()) == 3


# Scenario editing tests.


def test_edit_scenario(app):
    """Verifies editing preserves the historical scenario."""
    replacement = SERVICE.edit_scenario(
        scenario_id=1,
        prompt="Updated question",
        explanation="Updated explanation",
        answer_options=make_answer_options(),
    )

    original = SERVICE.get_scenario(1)

    assert original.is_active == 0
    assert original.prompt == "First phishing question"
    assert len(original.answer_options) == 2

    assert replacement.scenario_id != original.scenario_id
    assert replacement.module_id == original.module_id
    assert replacement.is_active == 1
    assert replacement.prompt == "Updated question"
    assert replacement.explanation == "Updated explanation"


def test_edit_inactive_scenario(app):
    """Verifies historical scenarios cannot be edited."""
    with pytest.raises(
        ValueError,
        match="Inactive scenarios cannot be edited",
    ):
        SERVICE.edit_scenario(
            4,
            "Updated question",
            "Updated explanation",
            make_answer_options(),
        )


def test_edit_missing_scenario(app):
    """Verifies nonexistent scenarios cannot be edited."""
    with pytest.raises(exceptions.NotFound):
        SERVICE.edit_scenario(
            999,
            "Updated question",
            "Updated explanation",
            make_answer_options(),
        )


def test_edit_scenario_active_attempt(app):
    """Verifies editing is blocked during active training."""
    create_active_attempt()

    with pytest.raises(
        ValueError,
        match="Cannot modify a module with active training attempts",
    ):
        SERVICE.edit_scenario(
            1,
            "Updated question",
            "Updated explanation",
            make_answer_options(),
        )

    assert SERVICE.get_scenario(1).is_active == 1


def test_edit_scenario_invalid_options_rollback(app):
    """Verifies invalid answer types trigger editing rollback."""
    with mock.patch.object(
        DB.session,
        "rollback",
        wraps=DB.session.rollback,
    ) as rollback:
        with pytest.raises(TypeError):
            SERVICE.edit_scenario(
                1,
                "Updated question",
                "Updated explanation",
                {},
            )

        rollback.assert_called_once()

    assert SERVICE.get_scenario(1).is_active == 1


def test_edit_scenario_database_error(app):
    """Verifies failed edits preserve the original scenario."""
    with mock.patch.object(
        DB.session,
        "commit",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        with pytest.raises(exc.SQLAlchemyError):
            SERVICE.edit_scenario(
                1,
                "Updated question",
                "Updated explanation",
                make_answer_options(),
            )

    original = SERVICE.get_scenario(1)

    assert original.is_active == 1
    assert original.prompt == "First phishing question"
    assert len(SERVICE.get_scenarios()) == 3


# Scenario deletion tests.


def test_delete_scenario(app):
    """Verifies deletion deactivates rather than removes records."""
    SERVICE.delete_scenario(1)

    scenario = SERVICE.get_scenario(1)

    assert scenario.is_active == 0
    assert len(scenario.answer_options) == 2

    active_ids = [
        scenario.scenario_id
        for scenario in SERVICE.get_scenarios()
    ]

    assert 1 not in active_ids


def test_delete_inactive_scenario(app):
    """Verifies inactive scenarios cannot be deleted again."""
    with pytest.raises(
        ValueError,
        match="Scenario is already inactive",
    ):
        SERVICE.delete_scenario(4)


def test_delete_last_active_scenario(app):
    """Verifies every module retains at least one active scenario."""
    with pytest.raises(
        ValueError,
        match="A training module must retain an active scenario",
    ):
        SERVICE.delete_scenario(3)

    assert SERVICE.get_scenario(3).is_active == 1


def test_delete_missing_scenario(app):
    """Verifies nonexistent scenarios cannot be deleted."""
    with pytest.raises(exceptions.NotFound):
        SERVICE.delete_scenario(999)


def test_delete_scenario_active_attempt(app):
    """Verifies deletion is blocked during active training."""
    create_active_attempt()

    with pytest.raises(
        ValueError,
        match="Cannot modify a module with active training attempts",
    ):
        SERVICE.delete_scenario(1)

    assert SERVICE.get_scenario(1).is_active == 1


def test_delete_scenario_database_error(app):
    """Verifies failed deletions restore the active scenario."""
    with mock.patch.object(
        DB.session,
        "commit",
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        with pytest.raises(exc.SQLAlchemyError):
            SERVICE.delete_scenario(1)

    assert SERVICE.get_scenario(1).is_active == 1


# Scenario serialization tests.


def test_serialize_scenario(app):
    """Verifies scenario information is correctly serialized."""
    scenario = SERVICE.get_scenario(1)
    result = SERVICE.serialize_scenario(scenario)

    assert result["scenario_id"] == 1
    assert result["module_id"] == 1
    assert result["prompt"] == "First phishing question"
    assert result["is_active"] is True
    assert len(result["answer_options"]) == 2

    assert result["answer_options"][0]["is_correct"] is True
    assert result["answer_options"][1]["is_correct"] is False

    assert result["created_at"] is not None
    assert result["updated_at"] is not None


def test_serialize_inactive_scenario(app):
    """Verifies inactive status is serialized as False."""
    scenario = SERVICE.get_scenario(4)

    result = SERVICE.serialize_scenario(scenario)

    assert result["is_active"] is False


def test_serialize_missing_timestamps():
    """Verifies missing timestamps are serialized as None."""
    scenario = models.TrainingScenario(
        scenario_id=1,
        module_id=1,
        prompt="Question",
        explanation="Explanation",
        is_active=1,
        created_at=None,
        updated_at=None,
    )

    result = SERVICE.serialize_scenario(scenario)

    assert result["created_at"] is None
    assert result["updated_at"] is None
    assert result["answer_options"] == []


# Administrator authorization tests.


@pytest.mark.parametrize(
    "method,endpoint",
    [
        ("GET", "/admin"),
        ("GET", BASE_URL),
        ("GET", f"{BASE_URL}/1"),
        ("POST", BASE_URL),
        ("PUT", f"{BASE_URL}/1"),
        ("DELETE", f"{BASE_URL}/1"),
    ],
)
def test_guest_access_denied(client, method, endpoint):
    """Verifies administrative routes require authentication."""
    response = client.open(
        endpoint,
        method=method,
        json=make_payload(),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "method,endpoint",
    [
        ("GET", "/admin"),
        ("GET", BASE_URL),
        ("GET", f"{BASE_URL}/1"),
        ("POST", BASE_URL),
        ("PUT", f"{BASE_URL}/1"),
        ("DELETE", f"{BASE_URL}/1"),
    ],
)
def test_regular_user_access_denied(client, method, endpoint):
    """Verifies regular users cannot manage training content."""
    login_as(client, 2)

    response = client.open(
        endpoint,
        method=method,
        json=make_payload(),
    )

    assert response.status_code == 403


# Administrator dashboard tests.


def test_admin_dashboard(client):
    """Verifies the dashboard receives scenarios and modules."""
    login_as(client, 1)

    with mock.patch(
        "backend.admin.flask.render_template",
        return_value="Administrator dashboard",
    ) as render:
        response = client.get("/admin")

    assert response.status_code == 200

    render.assert_called_once()

    args, kwargs = render.call_args

    assert args[0] == "admin.html"
    assert len(kwargs["scenarios"]) == 3
    assert len(kwargs["modules"]) == 2


# Scenario retrieval API tests.


def test_get_scenarios_api(client):
    """Verifies administrators can retrieve active scenarios."""
    login_as(client, 1)

    response = client.get(BASE_URL)

    assert response.status_code == 200
    assert len(response.get_json()) == 3


def test_get_scenarios_api_module_filter(client):
    """Verifies the API supports filtering by module."""
    login_as(client, 1)

    response = client.get(
        BASE_URL,
        query_string={"module_id": 1},
    )

    assert response.status_code == 200
    assert len(response.get_json()) == 2


def test_get_scenarios_api_include_inactive(client):
    """Verifies the API supports historical scenario retrieval."""
    login_as(client, 1)

    response = client.get(
        BASE_URL,
        query_string={"include_inactive": "true"},
    )

    assert response.status_code == 200
    assert len(response.get_json()) == 4


def test_get_scenario_api(client):
    """Verifies retrieval of a specific administrative scenario."""
    login_as(client, 1)

    response = client.get(f"{BASE_URL}/1")

    assert response.status_code == 200

    data = response.get_json()

    assert data["scenario_id"] == 1
    assert len(data["answer_options"]) == 2


def test_get_scenario_api_not_found(client):
    """Verifies missing scenarios return HTTP 404."""
    login_as(client, 1)

    response = client.get(f"{BASE_URL}/999")

    assert response.status_code == 404


# Scenario creation API tests.


def test_add_scenario_api(client):
    """Verifies administrators can create training scenarios."""
    login_as(client, 1)

    response = client.post(
        BASE_URL,
        json=make_payload(),
    )

    assert response.status_code == 201

    data = response.get_json()

    assert data["prompt"] == "Which action is secure?"
    assert data["is_active"] is True
    assert len(data["answer_options"]) == 2


@pytest.mark.parametrize("payload", [[], "invalid", 123, True])
def test_add_scenario_api_invalid_json(client, payload):
    """Verifies scenario creation requires a JSON object."""
    login_as(client, 1)

    response = client.post(BASE_URL, json=payload)

    assert response.status_code == 400
    assert response.get_json()["error"] == "Invalid request data."


@pytest.mark.parametrize(
    "overrides",
    [
        {"module_id": 999},
        {"prompt": ""},
        {"explanation": ""},
        {"answer_options": {}},
        {"answer_options": []},
    ],
)
def test_add_scenario_api_invalid_data(client, overrides):
    """Verifies invalid scenario data returns HTTP 400."""
    login_as(client, 1)

    response = client.post(
        BASE_URL,
        json=make_payload(**overrides),
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


# Scenario editing API tests.


def test_edit_scenario_api(client):
    """Verifies administrators can replace training scenarios."""
    login_as(client, 1)

    response = client.put(
        f"{BASE_URL}/1",
        json=make_payload(prompt="Updated question"),
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["scenario_id"] != 1
    assert data["prompt"] == "Updated question"
    assert data["is_active"] is True

    assert SERVICE.get_scenario(1).is_active == 0


@pytest.mark.parametrize("payload", [[], "invalid", 123, True])
def test_edit_scenario_api_invalid_json(client, payload):
    """Verifies scenario editing requires a JSON object."""
    login_as(client, 1)

    response = client.put(
        f"{BASE_URL}/1",
        json=payload,
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "Invalid request data."


@pytest.mark.parametrize(
    "overrides",
    [
        {"prompt": ""},
        {"explanation": ""},
        {"answer_options": {}},
        {"answer_options": []},
    ],
)
def test_edit_scenario_api_invalid_data(client, overrides):
    """Verifies invalid scenario edits return HTTP 400."""
    login_as(client, 1)

    response = client.put(
        f"{BASE_URL}/1",
        json=make_payload(**overrides),
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_edit_scenario_api_not_found(client):
    """Verifies editing a nonexistent scenario returns HTTP 404."""
    login_as(client, 1)

    response = client.put(
        f"{BASE_URL}/999",
        json=make_payload(),
    )

    assert response.status_code == 404


# Scenario deletion API tests.


def test_delete_scenario_api(client):
    """Verifies administrators can deactivate scenarios."""
    login_as(client, 1)

    response = client.delete(f"{BASE_URL}/1")

    assert response.status_code == 200
    assert response.get_json()["scenario_id"] == 1
    assert SERVICE.get_scenario(1).is_active == 0


@pytest.mark.parametrize("scenario_id", [3, 4])
def test_delete_scenario_api_invalid(client, scenario_id):
    """Verifies prohibited deletions return HTTP 400."""
    login_as(client, 1)

    response = client.delete(
        f"{BASE_URL}/{scenario_id}"
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_delete_scenario_api_not_found(client):
    """Verifies deleting a nonexistent scenario returns HTTP 404."""
    login_as(client, 1)

    response = client.delete(f"{BASE_URL}/999")

    assert response.status_code == 404


# Database error handling API tests.


@pytest.mark.parametrize(
    "method,endpoint,service_method",
    [
        ("POST", BASE_URL, "add_scenario"),
        ("PUT", f"{BASE_URL}/1", "edit_scenario"),
        ("DELETE", f"{BASE_URL}/1", "delete_scenario"),
    ],
)
def test_api_integrity_error(
    client,
    method,
    endpoint,
    service_method,
):
    """Verifies database integrity conflicts return HTTP 409."""
    login_as(client, 1)

    error = exc.IntegrityError(
        "statement",
        {},
        Exception("Integrity conflict"),
    )

    with mock.patch.object(
        SERVICE,
        service_method,
        side_effect=error,
    ):
        response = client.open(
            endpoint,
            method=method,
            json=make_payload(),
        )

    assert response.status_code == 409
    assert "error" in response.get_json()


@pytest.mark.parametrize(
    "method,endpoint,service_method",
    [
        ("POST", BASE_URL, "add_scenario"),
        ("PUT", f"{BASE_URL}/1", "edit_scenario"),
        ("DELETE", f"{BASE_URL}/1", "delete_scenario"),
    ],
)
def test_api_database_error(
    client,
    method,
    endpoint,
    service_method,
):
    """Verifies unexpected database failures return HTTP 500."""
    login_as(client, 1)

    with mock.patch.object(
        SERVICE,
        service_method,
        side_effect=exc.SQLAlchemyError("Database failure"),
    ):
        response = client.open(
            endpoint,
            method=method,
            json=make_payload(),
        )

    assert response.status_code == 500

    assert response.get_json()["error"] == (
        "Scenario operation failed."
    )
