"""Manages training results, progress, and performance history."""

import collections
from typing import Any

import flask
import flask_login

from backend import database
from backend import models
from backend import scoring

results_blueprint = flask.Blueprint("results", __name__)

db = database.db


class ResultsService:
    """Provides training result and user progress operations."""

    @staticmethod
    def init_app(app: flask.Flask) -> None:
        """Registers result routes with the Flask application.

        Args:
            app: Flask application instance.
        """
        app.register_blueprint(results_blueprint)

    @staticmethod
    def get_completed_attempts(
        user_id: int,
    ) -> list[models.TrainingAttempt]:
        """Retrieves all completed training attempts for a user.

        Args:
            user_id: Authenticated user identifier.

        Returns:
            Completed training attempts ordered by completion date.
        """
        statement = db.select(models.TrainingAttempt).where(
            models.TrainingAttempt.user_id == user_id,
            models.TrainingAttempt.completion_status == "completed",
        ).order_by(
            models.TrainingAttempt.completed_at.desc(),
            models.TrainingAttempt.attempt_id.desc(),
        )

        return list(db.session.execute(statement).scalars().all())

    @staticmethod
    def get_result(
        attempt_id: int,
        user_id: int,
    ) -> models.TrainingAttempt:
        """Retrieves a specific completed training attempt.

        Args:
            attempt_id: Training attempt identifier.
            user_id: Authenticated user identifier.

        Returns:
            The requested completed training attempt.
        """
        attempt = db.session.get(
            models.TrainingAttempt,
            attempt_id,
        )

        if attempt is None or attempt.user_id != user_id:
            flask.abort(404, description="Training result not found.")

        if attempt.completion_status != "completed":
            flask.abort(409, description="Training is not complete.")

        return attempt

    @staticmethod
    def get_incorrect_responses(
        attempt: models.TrainingAttempt,
    ) -> list[models.TrainingResponse]:
        """Retrieves incorrectly answered training scenarios.

        Args:
            attempt: Completed training attempt.

        Returns:
            A list of incorrect training responses.
        """
        return [
            response
            for response in attempt.responses
            if response.is_correct == 0
        ]

    @staticmethod
    def calculate_average_score(
        attempts: list[models.TrainingAttempt],
    ) -> float | None:
        """Calculates the average score across completed attempts.

        Args:
            attempts: Completed training attempts.

        Returns:
            Average percentage score, or None if no scores exist.
        """
        scores = [
            attempt.score
            for attempt in attempts
            if attempt.score is not None
        ]

        if not scores:
            return None

        return round(sum(scores) / len(scores), 2)

    @staticmethod
    def calculate_highest_score(
        attempts: list[models.TrainingAttempt],
    ) -> float | None:
        """Determines the highest recorded training score.

        Args:
            attempts: Completed training attempts.

        Returns:
            Highest percentage score, or None if no scores exist.
        """
        scores = [
            attempt.score
            for attempt in attempts
            if attempt.score is not None
        ]

        return max(scores) if scores else None

    @staticmethod
    def get_module_progress(user_id: int) -> list[dict[str, Any]]:
        """Retrieves module progress for the specified user."""
        attempts = ResultsService.get_completed_attempts(user_id)
        return ResultsService._build_module_progress(attempts)

    @staticmethod
    def _build_module_progress(
        attempts: list[models.TrainingAttempt],
    ) -> list[dict[str, Any]]:
        """Retrieves the user's progress for each training module.

        Args:
            attempts: Completed attempts for one user, newest first.

        Returns:
            A list containing module completion and score information.
        """
        statement = db.select(
            models.TrainingModule
        ).order_by(models.TrainingModule.module_id)

        modules = db.session.execute(statement).scalars().all()

        attempts_by_module: dict[int, list[models.TrainingAttempt]] = (
            collections.defaultdict(list)
        )
        for attempt in attempts:
            attempts_by_module[attempt.module_id].append(attempt)

        progress = []

        for module in modules:
            module_attempts = attempts_by_module[module.module_id]

            progress.append({
                "module_id": module.module_id,
                "module_name": module.module_name,
                "category": module.category,
                "difficulty": module.difficulty,
                "is_completed": bool(module_attempts),
                "attempt_count": len(module_attempts),
                "highest_score": (
                    ResultsService.calculate_highest_score(
                        module_attempts
                    )
                ),
                "average_score": (
                    ResultsService.calculate_average_score(
                        module_attempts
                    )
                ),
                "latest_score": (
                    module_attempts[0].score
                    if module_attempts else None
                ),
            })

        return progress

    @staticmethod
    def get_user_progress(user_id: int) -> dict[str, Any]:
        """Calculates overall training progress for a user.

        Args:
            user_id: Authenticated user identifier.

        Returns:
            A dictionary containing completion and performance data.
        """
        attempts = ResultsService.get_completed_attempts(user_id)
        module_progress = ResultsService._build_module_progress(attempts)

        total_modules = len(module_progress)

        completed_modules = sum(
            module["is_completed"]
            for module in module_progress
        )

        completion_percentage = (
            scoring.ScoringService.calculate_progress(
                completed_modules,
                total_modules,
            )
            if total_modules > 0 else 0.0
        )

        return {
            "total_modules": total_modules,
            "completed_modules": completed_modules,
            "remaining_modules": (
                total_modules - completed_modules
            ),
            "completion_percentage": completion_percentage,
            "total_attempts": len(attempts),
            "average_score": (
                ResultsService.calculate_average_score(attempts)
            ),
            "highest_score": (
                ResultsService.calculate_highest_score(attempts)
            ),
            "modules": module_progress,
        }

    @staticmethod
    def serialize_result(
        attempt: models.TrainingAttempt,
    ) -> dict[str, Any]:
        """Converts a completed attempt into displayable data.

        Args:
            attempt: Completed training attempt.

        Returns:
            A dictionary containing training result information.
        """
        correct_answers = (
            scoring.ScoringService.count_correct_answers(
                attempt.responses
            )
        )

        incorrect_answers = (
            scoring.ScoringService.count_incorrect_answers(
                attempt.responses
            )
        )

        return {
            "attempt_id": attempt.attempt_id,
            "module_id": attempt.module_id,
            "module_name": attempt.module.module_name,
            "score": attempt.score,
            "total_questions": len(attempt.responses),
            "correct_answers": correct_answers,
            "incorrect_answers": incorrect_answers,
            "completion_status": attempt.completion_status,
            "started_at": (
                attempt.started_at.isoformat()
                if attempt.started_at else None
            ),
            "completed_at": (
                attempt.completed_at.isoformat()
                if attempt.completed_at else None
            ),
        }

    @staticmethod
    def serialize_incorrect_response(
        response: models.TrainingResponse,
    ) -> dict[str, Any]:
        """Prepares an incorrect response for user review.

        Args:
            response: Incorrect training response.

        Returns:
            Scenario, selected answer, and educational feedback.
        """
        scenario = db.session.get(
            models.TrainingScenario,
            response.scenario_id,
        )

        selected_answer = response.selected_answer

        correct_answer = next(
            (
                answer
                for answer in scenario.answer_options
                if answer.is_correct == 1
            ),
            None,
        )

        return {
            "scenario_id": scenario.scenario_id,
            "prompt": scenario.prompt,
            "selected_answer": selected_answer.answer_text,
            "correct_answer": (
                correct_answer.answer_text
                if correct_answer else None
            ),
            "explanation": scenario.explanation,
            "is_correct": bool(response.is_correct),
        }


@results_blueprint.route("/results", methods=["GET"])
@flask_login.login_required
def results_page() -> str:
    """Displays the user's completed training results."""
    attempts = ResultsService.get_completed_attempts(
        flask_login.current_user.user_id
    )

    results = [
        ResultsService.serialize_result(attempt)
        for attempt in attempts
    ]

    return flask.render_template(
        "results.html",
        results=results,
    )


@results_blueprint.route("/api/results", methods=["GET"])
@flask_login.login_required
def get_results() -> flask.Response:
    """Returns the user's completed training results as JSON."""
    attempts = ResultsService.get_completed_attempts(
        flask_login.current_user.user_id
    )

    return flask.jsonify([
        ResultsService.serialize_result(attempt)
        for attempt in attempts
    ])


@results_blueprint.route(
    "/api/results/<int:attempt_id>",
    methods=["GET"],
)
@flask_login.login_required
def get_result(attempt_id: int) -> flask.Response:
    """Returns a specific completed training result."""
    attempt = ResultsService.get_result(
        attempt_id,
        flask_login.current_user.user_id,
    )

    return flask.jsonify(
        ResultsService.serialize_result(attempt)
    )


@results_blueprint.route(
    "/api/results/<int:attempt_id>/incorrect",
    methods=["GET"],
)
@flask_login.login_required
def get_incorrect_answers(attempt_id: int) -> flask.Response:
    """Returns incorrectly answered scenarios for review."""
    attempt = ResultsService.get_result(
        attempt_id,
        flask_login.current_user.user_id,
    )

    responses = ResultsService.get_incorrect_responses(attempt)

    return flask.jsonify([
        ResultsService.serialize_incorrect_response(response)
        for response in responses
    ])


@results_blueprint.route("/progress", methods=["GET"])
@flask_login.login_required
def progress_page() -> str:
    """Displays the user's overall training progress."""
    progress = ResultsService.get_user_progress(
        flask_login.current_user.user_id
    )

    return flask.render_template(
        "progress.html",
        progress=progress,
    )


@results_blueprint.route("/api/progress", methods=["GET"])
@flask_login.login_required
def get_progress() -> flask.Response:
    """Returns the user's overall training progress as JSON."""
    progress = ResultsService.get_user_progress(
        flask_login.current_user.user_id
    )

    return flask.jsonify(progress)
