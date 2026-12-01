"""Handles answer evaluation and training score calculations."""

from collections.abc import Sequence

from backend import models


class ScoringService:
    """Provides answer evaluation and score calculation operations."""

    @staticmethod
    def evaluate_answer(
        scenario: models.TrainingScenario,
        selected_answer_id: int,
    ) -> bool:
        """Evaluates a submitted answer against the correct answer.

        Args:
            scenario: Training scenario being evaluated.
            selected_answer_id: Identifier of the selected answer.

        Returns:
            True if the selected answer is correct, otherwise False.

        Raises:
            ValueError: If the scenario has invalid answer options or
                the selected answer does not belong to the scenario.
        """
        correct_answers = [
            answer for answer in scenario.answer_options
            if answer.is_correct == 1
        ]

        if len(correct_answers) != 1:
            raise ValueError(
                "Scenario must contain exactly one correct answer."
            )

        for answer in scenario.answer_options:
            if answer.answer_id == selected_answer_id:
                return answer.is_correct == 1

        raise ValueError(
            "Selected answer does not belong to this scenario."
        )

    @staticmethod
    def calculate_score(
        correct_answers: int,
        total_questions: int,
    ) -> float:
        """Calculates a percentage score for a training attempt.

        Args:
            correct_answers: Number of correctly answered questions.
            total_questions: Total number of training questions.

        Returns:
            Percentage score between 0 and 100.

        Raises:
            ValueError: If the question or answer counts are invalid.
        """
        if total_questions <= 0:
            raise ValueError(
                "Total questions must be greater than zero."
            )

        if correct_answers < 0:
            raise ValueError(
                "Correct answer count cannot be negative."
            )

        if correct_answers > total_questions:
            raise ValueError(
                "Correct answers cannot exceed total questions."
            )

        return round(
            (correct_answers / total_questions) * 100, 2
        )

    @staticmethod
    def count_correct_answers(
        responses: Sequence[models.TrainingResponse],
    ) -> int:
        """Counts the number of correct training responses.

        Args:
            responses: Collection of submitted training responses.

        Returns:
            Number of correctly answered questions.
        """
        return sum(
            response.is_correct == 1 for response in responses
        )

    @staticmethod
    def count_incorrect_answers(
        responses: Sequence[models.TrainingResponse],
    ) -> int:
        """Counts the number of incorrect training responses.

        Args:
            responses: Collection of submitted training responses.

        Returns:
            Number of incorrectly answered questions.
        """
        return sum(
            response.is_correct == 0 for response in responses
        )

    @staticmethod
    def calculate_attempt_score(
        responses: Sequence[models.TrainingResponse],
        total_questions: int,
    ) -> float:
        """Calculates the score of a completed training attempt.

        Args:
            responses: Collection of submitted training responses.
            total_questions: Total number of required questions.

        Returns:
            Percentage score for the completed training attempt.

        Raises:
            ValueError: If the training attempt is incomplete or
                contains duplicate responses.
        """
        if total_questions <= 0:
            raise ValueError(
                "Total questions must be greater than zero."
            )

        if len(responses) != total_questions:
            raise ValueError(
                "All training questions must be answered."
            )

        scenario_ids = {
            response.scenario_id for response in responses
        }

        if len(scenario_ids) != len(responses):
            raise ValueError(
                "Duplicate scenario responses are not allowed."
            )

        correct_answers = ScoringService.count_correct_answers(
            responses
        )

        return ScoringService.calculate_score(
            correct_answers,
            total_questions,
        )

    @staticmethod
    def calculate_progress(
        answered_questions: int,
        total_questions: int,
    ) -> float:
        """Calculates the completion percentage of a training session.

        Args:
            answered_questions: Number of answered questions.
            total_questions: Total number of required questions.

        Returns:
            Completion percentage between 0 and 100.
        """
        return ScoringService.calculate_score(
            answered_questions,
            total_questions,
        )

    @staticmethod
    def is_training_complete(
        responses: Sequence[models.TrainingResponse],
        required_scenario_ids: Sequence[int],
    ) -> bool:
        """Determines whether all required scenarios are answered.

        Args:
            responses: Collection of submitted training responses.
            required_scenario_ids: Identifiers of required scenarios.

        Returns:
            True if every required scenario has exactly one response,
            otherwise False.
        """
        required_ids = set(required_scenario_ids)

        answered_ids = {
            response.scenario_id for response in responses
        }

        return (
            bool(required_ids)
            and len(required_ids) == len(required_scenario_ids)
            and len(responses) == len(answered_ids)
            and answered_ids == required_ids
        )
