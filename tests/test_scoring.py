"""Tests for answer evaluation and training score calculations."""

import pytest

from backend import models
from backend import scoring

SERVICE = scoring.ScoringService


def make_scenario(correct_flags):
    """Creates a training scenario with specified answer options."""
    scenario = models.TrainingScenario(
        scenario_id=1,
        module_id=1,
        prompt="Select the correct answer.",
        explanation="Training answer explanation.",
    )

    for answer_id, is_correct in enumerate(correct_flags, start=1):
        scenario.answer_options.append(
            models.AnswerOption(
                answer_id=answer_id,
                scenario_id=1,
                answer_text=f"Answer {answer_id}",
                is_correct=is_correct,
            )
        )

    return scenario


def make_responses(scenario_ids, correct_flags):
    """Creates training responses for scoring tests."""
    return [
        models.TrainingResponse(
            response_id=response_id,
            attempt_id=1,
            scenario_id=scenario_id,
            selected_answer_id=response_id,
            is_correct=is_correct,
        )
        for response_id, (scenario_id, is_correct) in enumerate(
            zip(scenario_ids, correct_flags, strict=True),
            start=1,
        )
    ]


# Answer evaluation tests.


@pytest.mark.parametrize(
    "selected_answer_id,expected",
    [
        (1, False),
        (2, True),
        (3, False),
        (4, False),
    ],
)
def test_evaluate_answer(selected_answer_id, expected):
    """Verifies correct and incorrect answer evaluation."""
    scenario = make_scenario([0, 1, 0, 0])

    result = SERVICE.evaluate_answer(
        scenario,
        selected_answer_id,
    )

    assert result is expected


@pytest.mark.parametrize(
    "correct_flags",
    [
        [],
        [0, 0, 0, 0],
        [1, 1, 0, 0],
        [1, 1, 1, 1],
    ],
)
def test_evaluate_answer_invalid_scenario(correct_flags):
    """Verifies rejection of scenarios without one correct answer."""
    scenario = make_scenario(correct_flags)

    with pytest.raises(
        ValueError,
        match="Scenario must contain exactly one correct answer",
    ):
        SERVICE.evaluate_answer(scenario, 1)


@pytest.mark.parametrize(
    "selected_answer_id",
    [
        -1,
        0,
        5,
        999,
    ],
)
def test_evaluate_answer_invalid_id(selected_answer_id):
    """Verifies rejection of answers outside the scenario."""
    scenario = make_scenario([0, 1, 0, 0])

    with pytest.raises(
        ValueError,
        match="Selected answer does not belong to this scenario",
    ):
        SERVICE.evaluate_answer(
            scenario,
            selected_answer_id,
        )


# Percentage score calculation tests.


@pytest.mark.parametrize(
    "correct_answers,total_questions,expected",
    [
        (0, 1, 0.0),
        (1, 1, 100.0),
        (0, 10, 0.0),
        (10, 10, 100.0),
        (5, 10, 50.0),
        (1, 3, 33.33),
        (2, 3, 66.67),
        (1, 6, 16.67),
        (3, 4, 75.0),
        (7, 8, 87.5),
        (99, 100, 99.0),
        (1, 100, 1.0),
    ],
)
def test_calculate_score(
    correct_answers,
    total_questions,
    expected,
):
    """Verifies score calculations and percentage rounding."""
    result = SERVICE.calculate_score(
        correct_answers,
        total_questions,
    )

    assert result == expected


@pytest.mark.parametrize(
    "correct_answers,total_questions",
    [
        (0, 0),
        (1, 0),
        (0, -1),
        (5, -10),
    ],
)
def test_calculate_score_invalid_total(
    correct_answers,
    total_questions,
):
    """Verifies rejection of nonpositive question counts."""
    with pytest.raises(
        ValueError,
        match="Total questions must be greater than zero",
    ):
        SERVICE.calculate_score(
            correct_answers,
            total_questions,
        )


@pytest.mark.parametrize("correct_answers", [-1, -5, -100])
def test_calculate_score_negative_correct_answers(correct_answers):
    """Verifies rejection of negative correct answer counts."""
    with pytest.raises(
        ValueError,
        match="Correct answer count cannot be negative",
    ):
        SERVICE.calculate_score(correct_answers, 10)


@pytest.mark.parametrize(
    "correct_answers,total_questions",
    [
        (2, 1),
        (11, 10),
        (101, 100),
    ],
)
def test_calculate_score_excess_correct_answers(
    correct_answers,
    total_questions,
):
    """Verifies that correct answers cannot exceed total questions."""
    with pytest.raises(
        ValueError,
        match="Correct answers cannot exceed total questions",
    ):
        SERVICE.calculate_score(
            correct_answers,
            total_questions,
        )


# Answer counting tests.


@pytest.mark.parametrize(
    "correct_flags,expected",
    [
        ([], 0),
        ([0], 0),
        ([1], 1),
        ([1, 1, 1], 3),
        ([0, 0, 0], 0),
        ([1, 0, 1, 0], 2),
        ([1, 1, 0, 1, 0], 3),
    ],
)
def test_count_correct_answers(correct_flags, expected):
    """Verifies counting of correct training responses."""
    responses = make_responses(
        range(1, len(correct_flags) + 1),
        correct_flags,
    )

    assert SERVICE.count_correct_answers(responses) == expected


@pytest.mark.parametrize(
    "correct_flags,expected",
    [
        ([], 0),
        ([0], 1),
        ([1], 0),
        ([1, 1, 1], 0),
        ([0, 0, 0], 3),
        ([1, 0, 1, 0], 2),
        ([1, 1, 0, 1, 0], 2),
    ],
)
def test_count_incorrect_answers(correct_flags, expected):
    """Verifies counting of incorrect training responses."""
    responses = make_responses(
        range(1, len(correct_flags) + 1),
        correct_flags,
    )

    assert SERVICE.count_incorrect_answers(responses) == expected


def test_answer_counts_match_response_count():
    """Verifies that correct and incorrect counts account for all answers."""
    responses = make_responses(
        [1, 2, 3, 4, 5],
        [1, 0, 1, 1, 0],
    )

    correct = SERVICE.count_correct_answers(responses)
    incorrect = SERVICE.count_incorrect_answers(responses)

    assert correct == 3
    assert incorrect == 2
    assert correct + incorrect == len(responses)


# Completed training attempt score tests.


@pytest.mark.parametrize(
    "correct_flags,expected",
    [
        ([1], 100.0),
        ([0], 0.0),
        ([1, 1, 1], 100.0),
        ([0, 0, 0], 0.0),
        ([1, 0, 0], 33.33),
        ([1, 1, 0], 66.67),
        ([1, 0, 1, 0], 50.0),
        ([1, 1, 1, 0], 75.0),
    ],
)
def test_calculate_attempt_score(correct_flags, expected):
    """Verifies scores for completed training attempts."""
    responses = make_responses(
        range(1, len(correct_flags) + 1),
        correct_flags,
    )

    result = SERVICE.calculate_attempt_score(
        responses,
        len(correct_flags),
    )

    assert result == expected


@pytest.mark.parametrize("total_questions", [0, -1, -10])
def test_calculate_attempt_score_invalid_total(total_questions):
    """Verifies rejection of invalid training question counts."""
    with pytest.raises(
        ValueError,
        match="Total questions must be greater than zero",
    ):
        SERVICE.calculate_attempt_score([], total_questions)


@pytest.mark.parametrize(
    "scenario_ids,correct_flags,total_questions",
    [
        ([], [], 3),
        ([1], [1], 3),
        ([1, 2], [1, 0], 3),
        ([1, 2, 3], [1, 1, 0], 2),
    ],
)
def test_calculate_attempt_score_incomplete(
    scenario_ids,
    correct_flags,
    total_questions,
):
    """Verifies rejection of incorrect response counts."""
    responses = make_responses(
        scenario_ids,
        correct_flags,
    )

    with pytest.raises(
        ValueError,
        match="All training questions must be answered",
    ):
        SERVICE.calculate_attempt_score(
            responses,
            total_questions,
        )


@pytest.mark.parametrize(
    "scenario_ids,correct_flags",
    [
        ([1, 1], [1, 0]),
        ([1, 2, 2], [1, 0, 1]),
        ([1, 1, 1], [1, 1, 1]),
    ],
)
def test_calculate_attempt_score_duplicate_responses(
    scenario_ids,
    correct_flags,
):
    """Verifies rejection of duplicate scenario responses."""
    responses = make_responses(
        scenario_ids,
        correct_flags,
    )

    with pytest.raises(
        ValueError,
        match="Duplicate scenario responses are not allowed",
    ):
        SERVICE.calculate_attempt_score(
            responses,
            len(responses),
        )


# Training progress tests.


@pytest.mark.parametrize(
    "answered_questions,total_questions,expected",
    [
        (0, 5, 0.0),
        (1, 5, 20.0),
        (2, 5, 40.0),
        (3, 5, 60.0),
        (4, 5, 80.0),
        (5, 5, 100.0),
        (1, 3, 33.33),
        (2, 3, 66.67),
        (3, 3, 100.0),
    ],
)
def test_calculate_progress(
    answered_questions,
    total_questions,
    expected,
):
    """Verifies training completion percentage calculations."""
    result = SERVICE.calculate_progress(
        answered_questions,
        total_questions,
    )

    assert result == expected


@pytest.mark.parametrize(
    "answered_questions,total_questions",
    [
        (0, 0),
        (1, -1),
        (-1, 5),
        (6, 5),
    ],
)
def test_calculate_progress_invalid_counts(
    answered_questions,
    total_questions,
):
    """Verifies rejection of invalid progress counts."""
    with pytest.raises(ValueError):
        SERVICE.calculate_progress(
            answered_questions,
            total_questions,
        )


# Training completion tests.


@pytest.mark.parametrize(
    "scenario_ids,required_scenario_ids,expected",
    [
        ([1], [1], True),
        ([1, 2, 3], [1, 2, 3], True),
        ([3, 1, 2], [1, 2, 3], True),
        ([10, 20, 30], [10, 20, 30], True),
        ([], [], False),
        ([], [1, 2, 3], False),
        ([1], [], False),
        ([1, 2], [1, 2, 3], False),
        ([1, 2, 3, 4], [1, 2, 3], False),
        ([1, 2, 4], [1, 2, 3], False),
        ([1, 1, 2], [1, 2], False),
        ([1, 2], [1, 1, 2], False),
        ([1, 1], [1, 1], False),
        ([4, 5, 6], [1, 2, 3], False),
    ],
)
def test_is_training_complete(
    scenario_ids,
    required_scenario_ids,
    expected,
):
    """Verifies training completion and scenario uniqueness."""
    responses = make_responses(
        scenario_ids,
        [1] * len(scenario_ids),
    )

    result = SERVICE.is_training_complete(
        responses,
        required_scenario_ids,
    )

    assert result is expected


def test_training_complete_with_incorrect_answers():
    """Verifies that completion does not require correct answers."""
    responses = make_responses(
        [1, 2, 3],
        [0, 0, 0],
    )

    assert SERVICE.is_training_complete(
        responses,
        [1, 2, 3],
    ) is True

    assert SERVICE.calculate_attempt_score(
        responses,
        3,
    ) == 0.0


def test_training_complete_with_mixed_answers():
    """Verifies that completion and scoring remain independent."""
    responses = make_responses(
        [1, 2, 3, 4],
        [1, 0, 1, 0],
    )

    assert SERVICE.is_training_complete(
        responses,
        [1, 2, 3, 4],
    ) is True

    assert SERVICE.calculate_attempt_score(
        responses,
        4,
    ) == 50.0

    assert SERVICE.calculate_progress(4, 4) == 100.0