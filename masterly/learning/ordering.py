"""Put the concepts of a path in the order to learn them.

The documents give the way, the relations correct it. The base order is that of
the documents; the path follows it, and before a concept it adds what that
concept needs and the path does not have yet. This is a topological sort by
depth-first search that visits in the base order, so an order that is already
sound comes out unchanged.

Concepts are named by any hashable key. ``requires[a]`` holds what *a* needs.
"""

from __future__ import annotations

from collections.abc import Collection, Hashable, Mapping, Sequence
from typing import TypeVar

K = TypeVar("K", bound=Hashable)

Requires = Mapping[K, Collection[K]]


def base_order(
    places: Mapping[K, Mapping[Hashable, tuple[int, ...]]],
    documents: Sequence[Hashable],
    wanted: Collection[K],
    requires: Requires,
    *,
    in_turn: bool = False,
) -> list[K]:
    """The order the documents teach the concepts in.

    *places* says where each document first teaches a concept. With several
    documents, the one with most of the *wanted* concepts is the main line; a
    concept only others teach goes right after the last one it needs there, or
    at the end. With *in_turn* the documents simply follow one another.
    """
    turn = {document: index for index, document in enumerate(documents)}

    def first_place(concept: K) -> tuple[int, ...]:
        found = [
            (turn[document], *place)
            for document, place in places[concept].items()
            if document in turn
        ]
        return min(found, default=(len(turn),))

    if in_turn or len(documents) < 2:
        return sorted(places, key=first_place)

    main = max(
        documents,
        key=lambda document: (
            sum(1 for concept in wanted if document in places[concept]),
            -turn[document],
        ),
    )
    line = sorted((c for c in places if main in places[c]), key=lambda c: places[c][main])
    at = {concept: index for index, concept in enumerate(line)}
    after: dict[int, list[K]] = {}
    for concept in sorted((c for c in places if c not in at), key=first_place):
        needed = [at[other] for other in requires.get(concept, ()) if other in at]
        after.setdefault(max(needed, default=len(line)), []).append(concept)
    order: list[K] = []
    for index, concept in enumerate(line):
        order += [concept, *after.get(index, [])]
    return order + after.get(len(line), [])


def without_cycles(order: Sequence[K], requires: Requires) -> dict[K, list[K]]:
    """*requires* with one relation dropped from every cycle.

    The dropped one goes against the base order, and is the one that jumps
    furthest. Every cycle has such a relation: those along the order alone
    always lead back and never around.
    """
    position = {concept: index for index, concept in enumerate(order)}
    kept = {
        concept: [other for other in requires.get(concept, ()) if other in position]
        for concept in order
    }
    while cycle := _a_cycle(order, kept):
        concept, other = max(
            (pair for pair in cycle if position[pair[1]] > position[pair[0]]),
            key=lambda pair: position[pair[1]] - position[pair[0]],
        )
        kept[concept].remove(other)
    return kept


def _a_cycle(order: Sequence[K], requires: Mapping[K, list[K]]) -> list[tuple[K, K]]:
    """The relations of one cycle, or nothing."""
    done: set[K] = set()
    for start in order:
        if start in done:
            continue
        trail: list[K] = [start]
        on_trail = {start}
        waiting = [iter(requires[start])]
        while waiting:
            step = next(waiting[-1], None)
            if step is None:
                waiting.pop()
                last = trail.pop()
                on_trail.discard(last)
                done.add(last)
            elif step in on_trail:
                loop = trail[trail.index(step) :]
                return list(zip(loop, [*loop[1:], step], strict=True))
            elif step not in done:
                trail.append(step)
                on_trail.add(step)
                waiting.append(iter(requires[step]))
    return []


def with_foundations(wanted: Collection[K], requires: Requires, known: Collection[K]) -> set[K]:
    """*wanted* and everything it rests on, down to what the learner already knows."""
    chosen = set(wanted)
    waiting = list(wanted)
    while waiting:
        for other in requires.get(waiting.pop(), ()):
            if other not in chosen and other not in known:
                chosen.add(other)
                waiting.append(other)
    return chosen


def learning_order(order: Sequence[K], requires: Requires) -> tuple[list[K], set[tuple[K, K]]]:
    """The path through the concepts of *order*, each after all it needs.

    Also the relations (concept, what it needs) that brought something forward
    from its place in *order*. *requires* must have no cycle.
    """
    position = {concept: index for index, concept in enumerate(order)}
    path: list[K] = []
    moved: set[tuple[K, K]] = set()
    done: set[K] = set()

    def needed(concept: K):
        inside = (other for other in requires.get(concept, ()) if other in position)
        return iter(sorted(inside, key=lambda other: position[other]))

    for start in order:
        if start in done:
            continue
        done.add(start)
        trail = [(start, needed(start))]
        while trail:
            concept, waiting = trail[-1]
            step = next((other for other in waiting if other not in done), None)
            if step is None:
                trail.pop()
                path.append(concept)
                continue
            if position[step] > position[start]:
                moved.add((concept, step))
            done.add(step)
            trail.append((step, needed(step)))
    return path, moved


__all__ = ["base_order", "learning_order", "with_foundations", "without_cycles"]
