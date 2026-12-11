"""Manages training modules, attempts, and answer submissions."""

import datetime

import flask
import flask_login
from sqlalchemy import exc
from sqlalchemy import update

from backend import database
from backend import models
from backend import scoring

INACTIVE_ATTEMPT_ERROR = "Training attempt is not active."

training_blueprint = flask.Blueprint("training", __name__)

db = database.db


class TrainingService:
    """Provides training management and processing operations."""

    @staticmethod
    def init_app(app: flask.Flask) -> None:
        """Registers training routes with the Flask application.

        Args:
            app: Flask application instance.
        """
        app.register_blueprint(training_blueprint)

    @staticmethod
    def get_modules(
        category: str | None = None,
        difficulty: str | None = None,
    ) -> list[models.TrainingModule]:
        """Retrieves available training modules.

        Args:
            category: Optional training category filter.
            difficulty: Optional training difficulty filter.

        Returns:
            A list of matching training modules.
        """
        statement = db.select(models.TrainingModule)

        if category:
            statement = statement.where(
                models.TrainingModule.category == category
            )

        if difficulty:
            statement = statement.where(
                models.TrainingModule.difficulty == difficulty
            )

        statement = statement.order_by(
            models.TrainingModule.module_id
        )

        return list(db.session.execute(statement).scalars().all())

    @staticmethod
    def get_module(module_id: int) -> models.TrainingModule:
        """Retrieves a training module by its identifier.

        Args:
            module_id: Training module identifier.

        Returns:
            The requested training module.
        """
        module = db.session.get(models.TrainingModule, module_id)

        if module is None:
            flask.abort(404, description="Training module not found.")

        return module

    @staticmethod
    def get_scenarios(
        module_id: int,
    ) -> list[models.TrainingScenario]:
        """Retrieves active scenarios associated with a module.

        Args:
            module_id: Training module identifier.

        Returns:
            A list of active training scenarios.
        """
        statement = db.select(models.TrainingScenario).where(
            models.TrainingScenario.module_id == module_id,
            models.TrainingScenario.is_active == 1,
        ).order_by(models.TrainingScenario.scenario_id)

        return list(db.session.execute(statement).scalars().all())

    @staticmethod
    def start_attempt(
        user_id: int,
        module_id: int,
    ) -> tuple[models.TrainingAttempt, bool]:
        """Resumes an active attempt or creates a new one.

        Args:
            user_id: Authenticated user identifier.
            module_id: Selected training module identifier.

        Returns:
            The training attempt and whether it was newly created.

        Raises:
            ValueError: If the module contains no active scenarios.
        """
        TrainingService.get_module(module_id)

        try:
            # Acquire the write lock before checking for an active attempt.
            # Concurrent starts by this learner must make that check in turn.
            db.session.execute(
                update(models.User).where(
                    models.User.user_id == user_id,
                ).values(role=models.User.role).execution_options(
                    synchronize_session=False,
                )
            )

            response_count = db.select(
                db.func.count(models.TrainingResponse.response_id)
            ).where(
                models.TrainingResponse.attempt_id
                == models.TrainingAttempt.attempt_id,
            ).scalar_subquery()
            active_attempts = db.session.scalars(
                db.select(models.TrainingAttempt).where(
                    models.TrainingAttempt.user_id == user_id,
                    models.TrainingAttempt.module_id == module_id,
                    models.TrainingAttempt.completion_status == "in_progress",
                ).order_by(
                    response_count.desc(),
                    models.TrainingAttempt.attempt_id.desc(),
                )
            ).all()

            if active_attempts:
                # Keep the most progress when older releases made duplicates.
                attempt, *duplicates = active_attempts
                for duplicate in duplicates:
                    TrainingService._update_active_attempt_status(
                        duplicate.attempt_id, user_id, "abandoned"
                    )
            else:
                scenarios = TrainingService.get_scenarios(module_id)
                if not scenarios:
                    raise ValueError("Training module contains no scenarios.")

                for scenario in scenarios:
                    correct_count = sum(
                        answer.is_correct == 1
                        for answer in scenario.answer_options
                    )
                    if correct_count != 1:
                        raise ValueError(
                            "A training scenario has invalid answer options."
                        )

                attempt = models.TrainingAttempt(
                    user_id=user_id,
                    module_id=module_id,
                    completion_status="in_progress",
                )
                db.session.add(attempt)

            db.session.commit()
        except (ValueError, exc.SQLAlchemyError):
            db.session.rollback()
            raise

        return attempt, not active_attempts

    @staticmethod
    def get_attempt(
        attempt_id: int,
        user_id: int,
    ) -> models.TrainingAttempt:
        """Retrieves a training attempt belonging to a user.

        Args:
            attempt_id: Training attempt identifier.
            user_id: Authenticated user identifier.

        Returns:
            The requested training attempt.
        """
        attempt = db.session.get(
            models.TrainingAttempt,
            attempt_id,
        )

        if attempt is None or attempt.user_id != user_id:
            flask.abort(404, description="Training attempt not found.")

        return attempt

    @staticmethod
    def _update_active_attempt_status(
        attempt_id: int,
        user_id: int,
        status: str,
    ) -> bool:
        """Updates the status only if the user's attempt is still active.

        Args:
            attempt_id: Training attempt identifier.
            user_id: Authenticated user identifier.
            status: New attempt status.

        Returns:
            Whether an active attempt was updated.
        """
        statement = update(models.TrainingAttempt).where(
            models.TrainingAttempt.attempt_id == attempt_id,
            models.TrainingAttempt.user_id == user_id,
            models.TrainingAttempt.completion_status == "in_progress",
        ).values(completion_status=status).execution_options(
            synchronize_session=False,
        )
        return db.session.execute(statement).rowcount == 1

    @staticmethod
    def abandon_attempt(attempt_id: int, user_id: int) -> None:
        """Abandons an active attempt, allowing a retry of the request.

        Args:
            attempt_id: Training attempt identifier.
            user_id: Authenticated user identifier.
        """
        try:
            updated = TrainingService._update_active_attempt_status(
                attempt_id, user_id, "abandoned"
            )
            db.session.commit()
        except exc.SQLAlchemyError:
            db.session.rollback()
            raise

        if not updated:
            attempt = TrainingService.get_attempt(attempt_id, user_id)
            if attempt.completion_status != "abandoned":
                flask.abort(409, description="Training is already complete.")

    @staticmethod
    def get_next_scenario(
        attempt: models.TrainingAttempt,
        scenarios: list[models.TrainingScenario] | None = None,
    ) -> models.TrainingScenario | None:
        """Retrieves the next unanswered training scenario.

        Args:
            attempt: Current training attempt.
            scenarios: Active module scenarios, if already loaded.

        Returns:
            The next unanswered scenario, or None if all are answered.
        """
        if scenarios is None:
            scenarios = TrainingService.get_scenarios(attempt.module_id)

        answered_ids = {
            response.scenario_id
            for response in attempt.responses
        }

        for scenario in scenarios:
            if scenario.scenario_id not in answered_ids:
                return scenario

        return None

    @staticmethod
    def submit_answer(
        attempt_id: int,
        user_id: int,
        scenario_id: int,
        selected_answer_id: int,
    ) -> dict:
        """Evaluates and stores a submitted training answer.

        Args:
            attempt_id: Current training attempt identifier.
            user_id: Authenticated user identifier.
            scenario_id: Training scenario identifier.
            selected_answer_id: Selected answer identifier.

        Returns:
            A dictionary containing feedback and training progress.

        Raises:
            ValueError: If the submitted answer or attempt is invalid.
        """
        attempt = TrainingService.get_attempt(
            attempt_id,
            user_id,
        )

        if attempt.completion_status != "in_progress":
            raise ValueError(INACTIVE_ATTEMPT_ERROR)

        scenario = db.session.get(
            models.TrainingScenario,
            scenario_id,
        )

        if scenario is None:
            raise ValueError("Training scenario does not exist.")

        if scenario.module_id != attempt.module_id:
            raise ValueError(
                "Scenario does not belong to this training module."
            )

        if scenario.is_active != 1:
            raise ValueError("Training scenario is inactive.")

        scenarios = TrainingService.get_scenarios(
            attempt.module_id
        )

        required_ids = [
            item.scenario_id for item in scenarios
        ]

        answered_ids = {
            response.scenario_id
            for response in attempt.responses
        }

        if not answered_ids.issubset(set(required_ids)):
            raise ValueError(
                "Training content changed during this attempt."
            )

        if scenario_id in answered_ids:
            raise ValueError(
                "This scenario has already been answered."
            )

        next_scenario = TrainingService.get_next_scenario(attempt, scenarios)

        if (
            next_scenario is None
            or next_scenario.scenario_id != scenario_id
        ):
            raise ValueError("Answer the current scenario first.")

        is_correct = scoring.ScoringService.evaluate_answer(
            scenario,
            selected_answer_id,
        )

        response = models.TrainingResponse(
            scenario_id=scenario_id,
            selected_answer_id=selected_answer_id,
            is_correct=int(is_correct),
        )

        try:
            # Hold the attempt for writing so it cannot be abandoned while
            # the answer and any resulting score are being saved.
            if not TrainingService._update_active_attempt_status(
                attempt_id, user_id, "in_progress"
            ):
                raise ValueError(INACTIVE_ATTEMPT_ERROR)

            attempt.responses.append(response)
            db.session.flush()

            is_complete = (
                scoring.ScoringService.is_training_complete(
                    attempt.responses,
                    required_ids,
                )
            )

            if is_complete:
                TrainingService.complete_attempt(
                    attempt,
                    required_ids,
                )

            progress = scoring.ScoringService.calculate_progress(
                len(attempt.responses),
                len(required_ids),
            )

            feedback = {
                "is_correct": is_correct,
                "explanation": scenario.explanation,
                "progress": progress,
                "is_complete": is_complete,
                "score": attempt.score,
            }

            db.session.commit()

        except (ValueError, exc.SQLAlchemyError):
            db.session.rollback()
            raise

        return feedback

    @staticmethod
    def complete_attempt(
        attempt: models.TrainingAttempt,
        required_scenario_ids: list[int],
    ) -> None:
        """Calculates and records the final training score.

        Args:
            attempt: Current training attempt.
            required_scenario_ids: Required training scenarios.

        Raises:
            ValueError: If the training attempt is incomplete.
        """
        if not scoring.ScoringService.is_training_complete(
            attempt.responses,
            required_scenario_ids,
        ):
            raise ValueError("Training attempt is incomplete.")

        attempt.score = (
            scoring.ScoringService.calculate_attempt_score(
                attempt.responses,
                len(required_scenario_ids),
            )
        )

        attempt.completed_at = datetime.datetime.now(
            datetime.timezone.utc
        ).replace(tzinfo=None)

        attempt.completion_status = "completed"

    @staticmethod
    def serialize_scenario(
        scenario: models.TrainingScenario,
    ) -> dict:
        """Prepares a scenario for display on the frontend.

        Args:
            scenario: Training scenario to serialize.

        Returns:
            Scenario information without the correct answer.
        """
        return {
            "scenario_id": scenario.scenario_id,
            "prompt": scenario.prompt,
            "answer_options": [
                {
                    "answer_id": answer.answer_id,
                    "answer_text": answer.answer_text,
                }
                for answer in sorted(
                    scenario.answer_options,
                    key=lambda option: option.answer_id,
                )
            ],
        }


@training_blueprint.route("/training", methods=["GET"])
@flask_login.login_required
def training_modules() -> flask.Response:
    """Returns available training modules."""
    category = flask.request.args.get("category")
    difficulty = flask.request.args.get("difficulty")

    modules = TrainingService.get_modules(
        category,
        difficulty,
    )

    return flask.jsonify([
        {
            "module_id": module.module_id,
            "module_name": module.module_name,
            "description": module.description,
            "category": module.category,
            "difficulty": module.difficulty,
        }
        for module in modules
    ])


@training_blueprint.route(
    "/training/<int:module_id>/start",
    methods=["POST"],
)
@flask_login.login_required
def start_training(module_id: int) -> tuple[flask.Response, int]:
    """Starts or resumes a training attempt for the authenticated user."""
    try:
        attempt, created = TrainingService.start_attempt(
            flask_login.current_user.user_id,
            module_id,
        )

        return flask.jsonify({
            "attempt_id": attempt.attempt_id,
            "module_id": attempt.module_id,
            "completion_status": attempt.completion_status,
        }), 201 if created else 200

    except ValueError as error:
        return flask.jsonify({"error": str(error)}), 400
    except exc.SQLAlchemyError:
        flask.current_app.logger.error("Unable to start training attempt.")
        return flask.jsonify({"error": "Unable to start training."}), 500


@training_blueprint.route(
    "/training/attempt/<int:attempt_id>",
    methods=["GET"],
)
@flask_login.login_required
def training_attempt(attempt_id: int) -> str:
    """Displays the current training attempt."""
    attempt = TrainingService.get_attempt(
        attempt_id,
        flask_login.current_user.user_id,
    )

    return flask.render_template(
        "training.html",
        attempt_id=attempt.attempt_id,
        module_name=attempt.module.module_name,
        module_category=attempt.module.category,
        completion_status=attempt.completion_status,
    )


@training_blueprint.route(
    "/training/attempt/<int:attempt_id>/abandon",
    methods=["POST"],
)
@flask_login.login_required
def abandon_training_attempt(attempt_id: int) -> flask.Response:
    """Ends an unfinished attempt without recording a score."""
    TrainingService.abandon_attempt(
        attempt_id, flask_login.current_user.user_id
    )
    return flask.jsonify({
        "attempt_id": attempt_id,
        "completion_status": "abandoned",
    })


@training_blueprint.route(
    "/training/attempt/<int:attempt_id>/next",
    methods=["GET"],
)
@flask_login.login_required
def next_scenario(
    attempt_id: int,
) -> flask.Response | tuple[flask.Response, int]:
    """Returns the next unanswered training scenario."""
    attempt = TrainingService.get_attempt(
        attempt_id,
        flask_login.current_user.user_id,
    )

    if attempt.completion_status == "completed":
        return flask.jsonify({
            "is_complete": True,
            "score": attempt.score,
        })

    if attempt.completion_status != "in_progress":
        return flask.jsonify({
            "error": INACTIVE_ATTEMPT_ERROR,
        }), 409

    scenarios = TrainingService.get_scenarios(attempt.module_id)
    scenario = TrainingService.get_next_scenario(attempt, scenarios)

    if scenario is None:
        return flask.jsonify({
            "error": "No unanswered active scenarios remain.",
        }), 409

    active_ids = {item.scenario_id for item in scenarios}
    answered = sum(r.scenario_id in active_ids for r in attempt.responses)
    question = TrainingService.serialize_scenario(scenario)
    question["progress"] = scoring.ScoringService.calculate_progress(
        answered, len(scenarios)
    )
    return flask.jsonify(question)


@training_blueprint.route(
    "/training/attempt/<int:attempt_id>/answer",
    methods=["POST"],
)
@flask_login.login_required
def submit_training_answer(
    attempt_id: int,
) -> flask.Response | tuple[flask.Response, int]:
    """Processes a submitted training answer."""
    data = flask.request.get_json(silent=True)

    if not isinstance(data, dict):
        return flask.jsonify({
            "error": "Invalid request data.",
        }), 400

    scenario_id = data.get("scenario_id")
    selected_answer_id = data.get("selected_answer_id")

    if (
        type(scenario_id) is not int
        or type(selected_answer_id) is not int
        or scenario_id <= 0
        or selected_answer_id <= 0
    ):
        return flask.jsonify({
            "error": "Valid scenario and answer IDs are required.",
        }), 400

    try:
        feedback = TrainingService.submit_answer(
            attempt_id,
            flask_login.current_user.user_id,
            scenario_id,
            selected_answer_id,
        )

        return flask.jsonify(feedback)

    except ValueError as error:
        return flask.jsonify({"error": str(error)}), 400

    except exc.IntegrityError:
        return flask.jsonify({
            "error": "Answer conflicts with an existing response.",
        }), 409
    except exc.SQLAlchemyError:
        flask.current_app.logger.error("Unable to save training answer.")
        return flask.jsonify({"error": "Unable to save training answer."}), 500