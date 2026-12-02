"""What is mastered, what comes next, and the whole map."""

from __future__ import annotations

from masterly.learning.models import KnowledgeType, LearnerProfile, PathState
from masterly.learning.policy import (
    is_mastered,
    map_summary,
    next_objective,
    objective_status,
    path_display_name,
)
from tests.learning.helpers import kp, module


def _state(**kwargs) -> PathState:
    return PathState(
        modules=[
            module(
                kp("m1", type=KnowledgeType.MEMORY),
                kp("c1", type=KnowledgeType.CONCEPT),
                kp("p1", type=KnowledgeType.PROCEDURE),
            )
        ],
        **kwargs,
    )


def test_questions_gate_at_ninety_percent_and_explanations_by_judgement():
    state = _state(mastery_levels={"m1": 0.89, "p1": 0.9, "c1": 1.0})
    memory, concept, procedure = state.modules[0].knowledge_points
    assert not is_mastered(state, memory) and is_mastered(state, procedure)
    # A high accuracy does not pass a point checked by explanation.
    assert not is_mastered(state, concept)
    state.qualitative_mastery["c1"] = True
    assert is_mastered(state, concept)


def test_status_is_new_then_learning_then_mastered():
    state = _state()
    point = state.modules[0].knowledge_points[0]
    assert objective_status(state, point) == "new"
    state.mastery_levels["m1"] = 0.4
    assert objective_status(state, point) == "learning"
    state.mastery_levels["m1"] = 0.95
    assert objective_status(state, point) == "mastered"


def test_next_skips_what_is_mastered_and_names_the_action():
    state = _state(mastery_levels={"m1": 0.95})
    step = next_objective(state)
    assert (step.knowledge_point_id, step.action, step.gate) == ("c1", "probe", "qualitative")
    state.qualitative_mastery["c1"] = False
    assert next_objective(state).action == "assess"
    state.qualitative_mastery["c1"] = True
    state.mastery_levels["p1"] = 0.3
    assert next_objective(state).action == "practice"
    state.mastery_levels["p1"] = 0.92
    assert next_objective(state).action == "complete"


def test_a_learner_who_wants_teaching_first_gets_teach():
    state = _state(learner_profile=LearnerProfile(teaching_strategy="teach_first"))
    assert next_objective(state).action == "teach"


def test_a_path_without_an_outline_has_nothing_next():
    assert next_objective(PathState()).action == "complete"
    summary = map_summary(PathState())
    assert summary["counts"]["total"] == 0 and summary["complete"] is False


def test_map_counts_and_completion():
    state = _state(mastery_levels={"m1": 0.95, "p1": 0.2})
    summary = map_summary(state)
    assert summary["counts"] == {"mastered": 1, "learning": 1, "new": 1, "total": 3}
    assert summary["modules"][0]["mastered"] == 1 and not summary["complete"]
    state.qualitative_mastery["c1"] = True
    state.mastery_levels["p1"] = 0.9
    assert map_summary(state)["complete"]


def test_the_display_name_prefers_the_paths_own():
    state = _state(name="Calculus")
    assert path_display_name(state) == "Calculus"
    state.name = "   "
    assert path_display_name(state) == "Foundations"
    assert path_display_name(PathState(), "Learn calculus") == "Learn calculus"
    assert map_summary(PathState(name="X"))["name"] == "X"
