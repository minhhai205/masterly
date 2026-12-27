"""The order to learn concepts in: the documents' way, corrected by what each needs."""

from __future__ import annotations

import random

from masterly.learning.ordering import (
    base_order,
    learning_order,
    with_foundations,
    without_cycles,
)


def test_what_is_missing_comes_right_before_the_concept_that_needs_it():
    path, moved = learning_order(["list", "tree", "recursion", "graph"], {"tree": ["list", "recursion"], "graph": ["list"]})

    assert path == ["list", "recursion", "tree", "graph"]
    assert moved == {("tree", "recursion")}


def test_foundations_of_a_foundation_come_too():
    path, moved = learning_order(["tree", "recursion", "function"], {"tree": ["recursion"], "recursion": ["function"]})

    assert path == ["function", "recursion", "tree"]
    assert moved == {("tree", "recursion"), ("recursion", "function")}


def test_what_the_path_leaves_out_is_not_brought_in():
    assert learning_order(["tree"], {"tree": ["recursion"]}) == (["tree"], set())


def test_any_acyclic_relations_are_respected_and_a_sound_order_is_kept():
    rng = random.Random(7)
    for _ in range(2000):
        size = rng.randint(1, 12)
        true_order = list(range(size))
        rng.shuffle(true_order)
        requires = {
            concept: [other for other in true_order[:index] if rng.random() < 0.3]
            for index, concept in enumerate(true_order)
        }
        path, moved = learning_order(range(size), requires)
        assert sorted(path) == list(range(size))
        assert all(path.index(other) < path.index(c) for c in path for other in requires[c])
        assert learning_order(true_order, requires) == (true_order, set())


def test_a_cycle_loses_the_relation_that_goes_against_the_documents():
    requires = {"a": ["c"], "b": ["a"], "c": ["b"]}

    assert without_cycles(["a", "b", "c"], requires) == {"a": [], "b": ["a"], "c": ["b"]}


def test_every_cycle_is_broken_by_dropping_only_relations_against_the_order():
    rng = random.Random(11)
    for _ in range(1000):
        size = rng.randint(2, 9)
        requires = {
            c: [o for o in range(size) if o != c and rng.random() < 0.35] for c in range(size)
        }
        kept = without_cycles(range(size), requires)
        dropped = {(c, o) for c in requires for o in requires[c] if o not in kept[c]}
        assert all(other > concept for concept, other in dropped)
        path, _ = learning_order(range(size), kept)
        assert all(path.index(o) < path.index(c) for c in path for o in kept[c])


def test_foundations_stop_at_what_the_learner_knows():
    requires = {"tree": ["recursion", "list"], "recursion": ["function"], "function": ["variable"]}

    assert with_foundations({"tree"}, requires, known={"function"}) == {"tree", "recursion", "list"}
    assert with_foundations({"tree"}, requires, known=set()) == {
        "tree",
        "recursion",
        "list",
        "function",
        "variable",
    }


def test_one_document_gives_its_own_order():
    places = {"b": {"d": (2, 0)}, "a": {"d": (0, 3)}, "c": {"d": (2, 1)}}

    assert base_order(places, ["d"], places, {}) == ["a", "b", "c"]


def test_other_documents_join_the_main_line_after_what_they_need():
    places = {
        "list": {"book": (0, 0)},
        "tree": {"book": (1, 0), "slides": (0, 0)},
        "graph": {"book": (2, 0)},
        "heap": {"slides": (1, 0)},
        "history": {"slides": (2, 0)},
        "avl": {"slides": (3, 0)},
    }
    order = base_order(
        places, ["slides", "book"], {"list", "tree", "graph"}, {"heap": ["tree", "list"], "avl": ["tree"]}
    )

    assert order == ["list", "tree", "heap", "avl", "graph", "history"]


def test_pages_found_for_a_list_of_topics_follow_one_another():
    places = {"x": {"p2": (0, 0)}, "y": {"p1": (5, 0), "p2": (0, 1)}, "z": {"p1": (0, 0)}}

    assert base_order(places, ["p1", "p2"], places, {}, in_turn=True) == ["z", "y", "x"]
