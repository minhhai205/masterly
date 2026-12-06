"""What is mastered, what comes next, and the whole map."""

from __future__ import annotations

import time

from masterly.learning.models import (
    ActiveQuestion,
    DeferredObjective,
    KnowledgeType,
    LearnerProfile,
    PathState,
    PendingOption,
    PendingQuestion,
    RepetitionState,
    ReviewTask,
)
from masterly.learning.policy import (
    due_reviews,
    is_mastered,
    map_summary,
    upcoming_review,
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
    assert (step.knowledge_point_id, step.action, step.gate) == ("c1", "teach", "qualitative")
    state.qualitative_mastery["c1"] = False
    assert next_objective(state).action == "assess"
    state.qualitative_mastery["c1"] = True
    state.mastery_levels["p1"] = 0.3
    assert next_objective(state).action == "practice"
    state.mastery_levels["p1"] = 0.92
    assert next_objective(state).action == "complete"


def test_a_new_point_is_taught_whatever_an_older_profile_chose():
    profile = LearnerProfile.model_validate({"prior_knowledge": "x", "teaching_strategy": "probe_first"})
    state = _state(learner_profile=profile)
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


def _task(kp_id: str, *, due_at: float, priority: int = 2, risk: float = 0.0, reason: str = ""):
    return ReviewTask(
        id=f"review_{kp_id}",
        knowledge_point_id=kp_id,
        knowledge_type=KnowledgeType.MEMORY,
        due_at=due_at,
        priority=priority,
        state=RepetitionState(next_review_at=due_at),
        forgetting_risk=risk,
        reason=reason,
    )


def test_a_pending_question_comes_first_without_its_answer():
    state = _state(
        active_question=ActiveQuestion(
            question=PendingQuestion(
                question_id="q1",
                knowledge_point_id="p1",
                prompt="Pick the blue option",
                question_type="choice",
                expected_answer="B",
                options=[
                    PendingOption(label="A", body="red"),
                    PendingOption(label="B", body="blue"),
                ],
            ),
            session_id="s1",
        ),
        review_queue=[_task("m1", due_at=time.time() - 10)],
    )
    step = next_objective(state).to_dict()
    assert step["action"] == "answer_pending"
    assert step["knowledge_point_id"] == "p1" and step["session_id"] == "s1"
    assert step["pending_question"]["options"][1] == {"id": "B", "label": "B", "body": "blue"}
    assert "expected_answer" not in step["pending_question"]


def test_a_due_review_beats_new_ground_but_a_future_one_does_not():
    now = time.time()
    state = _state(mastery_levels={"m1": 0.95}, review_queue=[_task("m1", due_at=now - 10)])
    step = next_objective(state, now=now)
    assert (step.action, step.knowledge_point_id, step.forgetting_risk) == ("review", "m1", 0.0)

    state.review_queue = [_task("m1", due_at=now + 3600)]
    assert next_objective(state, now=now).knowledge_point_id == "c1"


def test_due_reviews_go_by_forgetting_risk_before_priority():
    now = time.time()
    state = _state(
        review_queue=[
            _task("m1", due_at=now - 10, priority=1, risk=0.2),
            _task("p1", due_at=now - 10, priority=5, risk=0.85, reason="retrievability 40%."),
        ]
    )
    assert [t.knowledge_point_id for t in due_reviews(state, now=now)] == ["p1", "m1"]
    step = next_objective(state, now=now)
    assert step.knowledge_point_id == "p1" and step.forgetting_risk == 0.85
    assert "retrievability" in step.reason
    assert map_summary(state, now=now)["due_reviews"] == 2


def test_the_map_says_when_each_point_and_the_next_review_come_back():
    now = time.time()
    state = _state(
        review_queue=[
            _task("m1", due_at=now - 10),
            _task("p1", due_at=now + 3 * 86400),
            _task("c1", due_at=now + 86400),
        ]
    )
    summary = map_summary(state, now=now)
    points = {p["id"]: p for m in summary["modules"] for p in m["knowledge_points"]}
    assert points["p1"]["next_review_at"] == now + 3 * 86400
    assert points["m1"]["next_review_at"] == now - 10
    assert summary["next_review"]["knowledge_point_id"] == "c1"
    assert summary["next_review"]["in_days"] == 1.0
    assert upcoming_review(_state(), now=now) is None
    assert map_summary(_state(), now=now)["next_review"] is None


def test_a_deferred_point_waits_until_nothing_else_is_open():
    now = time.time()
    state = _state(
        deferred_objectives={"m1": DeferredObjective(knowledge_point_id="m1", note="later")},
        review_queue=[_task("m1", due_at=now - 10)],
    )
    assert next_objective(state, now=now).knowledge_point_id == "c1"
    assert not is_mastered(state, state.modules[0].knowledge_points[0])
    point = map_summary(state)["modules"][0]["knowledge_points"][0]
    assert point["deferred"] is True and point["status"] == "new"

    state.qualitative_mastery["c1"] = True
    state.mastery_levels["p1"] = 0.95
    step = next_objective(state, now=now)
    assert (step.action, step.knowledge_point_id) == ("teach", "m1")
