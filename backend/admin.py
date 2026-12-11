"""Manages administrative training content operations."""

import datetime
from typing import Any

import flask
from sqlalchemy import exc
from sqlalchemy import update
from werkzeug import exceptions

from backend import auth
from backend import database
from backend import models

admin_blueprint = flask.Blueprint("admin", __name__)

db = database.db


class AdministratorService:
    """Provides administrative training management operations."""

    @staticmethod
    def init_app(app: flask.Flask) -> None:
        """Registers administrator routes with the application.

        Args:
            app: Flask application instance.
        """
        app.register_blueprint(admin_blueprint)

    @staticmethod
    def get_scenarios(
        module_id: int | None = None,
        include_inactive: bool = False,
    ) -> list[models.TrainingScenario]:
        """Retrieves training scenarios for administration.

        Args:
            module_id: Optional training module identifier.
            include_inactive: Whether to include inactive scenarios.

        Returns:
            A list of matching training scenarios.
        """
        statement = db.select(models.TrainingScenario)

        if module_id is not None:
            statement = statement.where(
                models.TrainingScenario.module_id == module_id
            )

        if not include_inactive:
            statement = statement.where(
                models.TrainingScenario.is_active == 1
            )

        statement = statement.order_by(
            models.TrainingScenario.module_id,
            models.TrainingScenario.scenario_id,
        )

        return list(db.session.execute(statement).scalars().all())

    @staticmethod
    def get_scenario(
        scenario_id: int,
    ) -> models.TrainingScenario:
        """Retrieves a scenario by its identifier.

        Args:
            scenario_id: Training scenario identifier.

        Returns:
            The requested training scenario.
        """
        scenario = db.session.get(
            models.TrainingScenario,
            scenario_id,
        )

        if scenario is None:
            flask.abort(404, description="Training scenario not found.")

        return scenario

    @staticmethod
    def validate_scenario(
        module_id: int,
        prompt: str,
        explanation: str,
        answer_options: list[dict[str, Any]],
    ) -> None:
        """Validates scenario information and answer options.

        Args:
            module_id: Training module identifier.
            prompt: Training scenario question.
            explanation: Educational answer explanation.
            answer_options: Available answers and correctness values.

        Raises:
            ValueError: If any scenario information is invalid.
        """
        if type(module_id) is not int or module_id <= 0:
            raise ValueError("Invalid training module identifier.")

        module = db.session.get(
            models.TrainingModule,
            module_id,
        )

        if module is None:
            raise ValueError("Training module does not exist.")

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Scenario prompt is required.")

        if (
            not isinstance(explanation, str)
            or not explanation.strip()
        ):
            raise ValueError("Scenario explanation is required.")

        if not isinstance(answer_options, list):
            raise TypeError("Answer options must be a list.")

        if len(answer_options) < 2:
            raise ValueError(
                "A scenario must contain at least two answer options."
            )

        correct_count = 0
        answer_texts = set()

        for option in answer_options:
            if not isinstance(option, dict):
                raise TypeError("Invalid answer option.")

            answer_text = option.get("answer_text")
            is_correct = option.get("is_correct")

            if (
                not isinstance(answer_text, str)
                or not answer_text.strip()
            ):
                raise ValueError("Answer text is required.")

            if type(is_correct) is not bool:
                raise ValueError(
                    "Answer correctness must be a Boolean value."
                )

            normalized_text = answer_text.strip().casefold()

            if normalized_text in answer_texts:
                raise ValueError(
                    "Duplicate answer options are not allowed."
                )

            answer_texts.add(normalized_text)

            if is_correct:
                correct_count += 1

        if correct_count != 1:
            raise ValueError(
                "A scenario must contain exactly one correct answer."
            )

    @staticmethod
    def ensure_module_editable(module_id: int) -> None:
        """Prevents content changes during active training attempts.

        Args:
            module_id: Training module identifier.

        Raises:
            ValueError: If the module has an active training attempt.
        """
        statement = db.select(
            models.TrainingAttempt.attempt_id
        ).where(
            models.TrainingAttempt.module_id == module_id,
            models.TrainingAttempt.completion_status == "in_progress",
        ).limit(1)

        active_attempt = db.session.execute(
            statement
        ).scalar_one_or_none()

        if active_attempt is not None:
            raise ValueError(
                "Cannot modify a module with active training attempts."
            )

    @staticmethod
    def build_scenario(
        module_id: int,
        prompt: str,
        explanation: str,
        answer_options: list[dict[str, Any]],
    ) -> models.TrainingScenario:
        """Constructs a scenario and its associated answer options.

        Args:
            module_id: Training module identifier.
            prompt: Training scenario question.
            explanation: Educational answer explanation.
            answer_options: Available answer options.

        Returns:
            A new training scenario object.
        """
        scenario = models.TrainingScenario(
            module_id=module_id,
            prompt=prompt.strip(),
            explanation=explanation.strip(),
            is_active=1,
        )

        for option in answer_options:
            answer = models.AnswerOption(
                answer_text=option["answer_text"].strip(),
                is_correct=int(option["is_correct"]),
            )

            scenario.answer_options.append(answer)

        return scenario

    @staticmethod
    def add_scenario(
        module_id: int,
        prompt: str,
        explanation: str,
        answer_options: list[dict[str, Any]],
    ) -> models.TrainingScenario:
        """Creates and stores a new training scenario.

        Args:
            module_id: Training module identifier.
            prompt: Training scenario question.
            explanation: Educational answer explanation.
            answer_options: Available answer options.

        Returns:
            The newly created training scenario.
        """
        try:
            if type(module_id) is not int or module_id <= 0:
                raise ValueError("Invalid training module identifier.")
            # Serialize content changes with SQLite training writes.
            db.session.execute(
                update(models.TrainingModule)
                .where(models.TrainingModule.module_id == module_id)
                .values(module_name=models.TrainingModule.module_name)
                .execution_options(synchronize_session=False)
            )
            AdministratorService.validate_scenario(
                module_id,
                prompt,
                explanation,
                answer_options,
            )

            AdministratorService.ensure_module_editable(module_id)

            scenario = AdministratorService.build_scenario(
                module_id,
                prompt,
                explanation,
                answer_options,
            )

            db.session.add(scenario)
            db.session.commit()

        except (
            TypeError,
            ValueError,
            exc.SQLAlchemyError,
            exceptions.HTTPException,
        ):
            db.session.rollback()
            raise

        return scenario

    @staticmethod
    def edit_scenario(
        scenario_id: int,
        prompt: str,
        explanation: str,
        answer_options: list[dict[str, Any]],
    ) -> models.TrainingScenario:
        """Replaces a scenario while preserving historical content.

        Args:
            scenario_id: Existing training scenario identifier.
            prompt: Updated training scenario question.
            explanation: Updated educational explanation.
            answer_options: Updated answer options.

        Returns:
            The replacement training scenario.

        Raises:
            ValueError: If the scenario cannot be edited.
        """
        try:
            # Serialize content changes with SQLite training writes.
            db.session.execute(
                update(models.TrainingModule)
                .where(
                    models.TrainingModule.module_id == db.select(
                        models.TrainingScenario.module_id
                    ).where(
                        models.TrainingScenario.scenario_id == scenario_id
                    ).scalar_subquery()
                )
                .values(module_name=models.TrainingModule.module_name)
                .execution_options(synchronize_session=False)
            )
            scenario = AdministratorService.get_scenario(scenario_id)

            if scenario.is_active != 1:
                raise ValueError("Inactive scenarios cannot be edited.")

            AdministratorService.validate_scenario(
                scenario.module_id,
                prompt,
                explanation,
                answer_options,
            )

            AdministratorService.ensure_module_editable(
                scenario.module_id
            )

            replacement = AdministratorService.build_scenario(
                scenario.module_id,
                prompt,
                explanation,
                answer_options,
            )

            scenario.is_active = 0

            scenario.updated_at = datetime.datetime.now(
                datetime.timezone.utc
            ).replace(tzinfo=None)

            db.session.add(replacement)
            db.session.commit()

        except (
            TypeError,
            ValueError,
            exc.SQLAlchemyError,
            exceptions.HTTPException,
        ):
            db.session.rollback()
            raise

        return replacement

    @staticmethod
    def delete_scenario(scenario_id: int) -> None:
        """Deactivates a scenario without deleting historical records.

        Args:
            scenario_id: Training scenario identifier.

        Raises:
            ValueError: If the scenario cannot be deactivated.
        """
        try:
            # Serialize content changes with SQLite training writes.
            db.session.execute(
                update(models.TrainingModule)
                .where(
                    models.TrainingModule.module_id == db.select(
                        models.TrainingScenario.module_id
                    ).where(
                        models.TrainingScenario.scenario_id == scenario_id
                    ).scalar_subquery()
                )
                .values(module_name=models.TrainingModule.module_name)
                .execution_options(synchronize_session=False)
            )
            scenario = AdministratorService.get_scenario(scenario_id)

            if scenario.is_active != 1:
                raise ValueError("Scenario is already inactive.")

            AdministratorService.ensure_module_editable(
                scenario.module_id
            )

            active_scenarios = AdministratorService.get_scenarios(
                scenario.module_id
            )

            if len(active_scenarios) <= 1:
                raise ValueError(
                    "A training module must retain an active scenario."
                )

            scenario.is_active = 0

            scenario.updated_at = datetime.datetime.now(
                datetime.timezone.utc
            ).replace(tzinfo=None)

            db.session.commit()

        except (ValueError, exc.SQLAlchemyError, exceptions.HTTPException):
            db.session.rollback()
            raise

    @staticmethod
    def serialize_scenario(
        scenario: models.TrainingScenario,
    ) -> dict[str, Any]:
        """Prepares complete scenario information for administrators.

        Args:
            scenario: Training scenario to serialize.

        Returns:
            Scenario information, including correct answer options.
        """
        return {
            "scenario_id": scenario.scenario_id,
            "module_id": scenario.module_id,
            "prompt": scenario.prompt,
            "explanation": scenario.explanation,
            "is_active": bool(scenario.is_active),
            "answer_options": [
                {
                    "answer_id": answer.answer_id,
                    "answer_text": answer.answer_text,
                    "is_correct": bool(answer.is_correct),
                }
                for answer in sorted(
                    scenario.answer_options,
                    key=lambda option: option.answer_id,
                )
            ],
            "created_at": (
                scenario.created_at.isoformat()
                if scenario.created_at else None
            ),
            "updated_at": (
                scenario.updated_at.isoformat()
                if scenario.updated_at else None
            ),
        }


@admin_blueprint.route("/admin", methods=["GET"])
@auth.admin_required
def admin_dashboard() -> str:
    """Displays the administrator dashboard."""
    scenarios = AdministratorService.get_scenarios()

    modules = db.session.execute(
        db.select(models.TrainingModule).order_by(
            models.TrainingModule.module_id
        )
    ).scalars().all()

    return flask.render_template(
        "admin.html",
        scenarios=[
            AdministratorService.serialize_scenario(scenario)
            for scenario in scenarios
        ],
        modules=modules,
    )


@admin_blueprint.route(
    "/api/admin/scenarios",
    methods=["GET"],
)
@auth.admin_required
def get_scenarios() -> flask.Response:
    """Returns training scenarios for administration."""
    module_id = flask.request.args.get("module_id", type=int)

    include_inactive = (
        flask.request.args.get("include_inactive", "false").lower()
        == "true"
    )

    scenarios = AdministratorService.get_scenarios(
        module_id,
        include_inactive,
    )

    return flask.jsonify([
        AdministratorService.serialize_scenario(scenario)
        for scenario in scenarios
    ])


@admin_blueprint.route(
    "/api/admin/scenarios/<int:scenario_id>",
    methods=["GET"],
)
@auth.admin_required
def get_scenario(scenario_id: int) -> flask.Response:
    """Returns a specific training scenario."""
    scenario = AdministratorService.get_scenario(scenario_id)

    return flask.jsonify(
        AdministratorService.serialize_scenario(scenario)
    )


@admin_blueprint.route(
    "/api/admin/scenarios",
    methods=["POST"],
)
@auth.admin_required
def add_scenario() -> flask.Response | tuple[flask.Response, int]:
    """Creates a new training scenario."""
    data = flask.request.get_json(silent=True)

    if not isinstance(data, dict):
        return flask.jsonify({
            "error": "Invalid request data.",
        }), 400

    try:
        scenario = AdministratorService.add_scenario(
            module_id=data.get("module_id"),
            prompt=data.get("prompt"),
            explanation=data.get("explanation"),
            answer_options=data.get("answer_options"),
        )

        return flask.jsonify(
            AdministratorService.serialize_scenario(scenario)
        ), 201

    except (TypeError, ValueError) as error:
        return flask.jsonify({"error": str(error)}), 400

    except exc.IntegrityError:
        return flask.jsonify({
            "error": "Scenario conflicts with existing records.",
        }), 409

    except exc.SQLAlchemyError:
        db.session.rollback()
        flask.current_app.logger.exception("Scenario operation failed.")
        return flask.jsonify({"error": "Scenario operation failed."}), 500


@admin_blueprint.route(
    "/api/admin/scenarios/<int:scenario_id>",
    methods=["PUT"],
)
@auth.admin_required
def edit_scenario(
    scenario_id: int,
) -> flask.Response | tuple[flask.Response, int]:
    """Updates an existing training scenario."""
    data = flask.request.get_json(silent=True)

    if not isinstance(data, dict):
        return flask.jsonify({
            "error": "Invalid request data.",
        }), 400

    try:
        scenario = AdministratorService.edit_scenario(
            scenario_id=scenario_id,
            prompt=data.get("prompt"),
            explanation=data.get("explanation"),
            answer_options=data.get("answer_options"),
        )

        return flask.jsonify(
            AdministratorService.serialize_scenario(scenario)
        )

    except (TypeError, ValueError) as error:
        return flask.jsonify({"error": str(error)}), 400

    except exc.IntegrityError:
        return flask.jsonify({
            "error": "Scenario update conflicts with existing records.",
        }), 409

    except exc.SQLAlchemyError:
        db.session.rollback()
        flask.current_app.logger.exception("Scenario operation failed.")
        return flask.jsonify({"error": "Scenario operation failed."}), 500


@admin_blueprint.route(
    "/api/admin/scenarios/<int:scenario_id>",
    methods=["DELETE"],
)
@auth.admin_required
def delete_scenario(
    scenario_id: int,
) -> flask.Response | tuple[flask.Response, int]:
    """Deactivates an existing training scenario."""
    try:
        AdministratorService.delete_scenario(scenario_id)

        return flask.jsonify({
            "message": "Training scenario removed successfully.",
            "scenario_id": scenario_id,
        })

    except ValueError as error:
        return flask.jsonify({"error": str(error)}), 400

    except exc.IntegrityError:
        return flask.jsonify({
            "error": "Scenario could not be removed.",
        }), 409

    except exc.SQLAlchemyError:
        db.session.rollback()
        flask.current_app.logger.exception("Scenario operation failed.")
        return flask.jsonify({"error": "Scenario operation failed."}), 500
