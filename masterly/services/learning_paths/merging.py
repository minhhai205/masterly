"""Put together the concepts that several sections or documents teach alike.

Embeddings find, for each concept, the few others closest in meaning; the model
says which of those pairs are the same concept. Closeness alone does not decide:
opposites such as a stack and a queue are close too. Nothing is lost on the way:
an idea the model leaves out when it joins the lists is put back.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import json
import logging
from typing import Any

from sqlalchemy import text

from masterly.db import get_session_factory
from masterly.services.knowledge.concepts import MAX_IDEAS
from masterly.services.knowledge.store import SectionRecord
from masterly.services.llm.structured import NoAnswer, ask_list
from masterly.services.model_selection.tasks import TaskKind

from .found import Found, listed, number

logger = logging.getLogger(__name__)

# How many of its closest concepts each one is compared with.
NEIGHBOURS = 3
PAIRS_PER_CALL = 60
GROUPS_PER_CALL = 15

Embed = Callable[[list[str]], Awaitable[list[list[float]]]]

_SAME_SYSTEM = """You compare concepts taken from study documents. For each pair, decide whether \
the two are the same concept: the same piece of knowledge, under the same or another name, so that \
a learner taught one has been taught the other. A broader and a narrower concept, a concept and its \
application, two related or opposite concepts are not the same.
Answer with JSON only, listing only the pairs that are the same: {"same": [{"pair": 1}]}"""

_JOIN_SYSTEM = """Each group below is one concept found in several places, or one concept with too \
many ideas. Write each group as one concept with 2 to 4 ideas:
- Ideas that say the same become one; keep every idea that says something else.
- When more than 4 remain, split the group into two or more concepts that can each be taught and \
tested alone, each with a clear name of its own.
- "name" is the clearest of the names given, or a short noun phrase when a group is split.
- "from" lists the numbers of the ideas each idea stands for. Every number must appear once.
Keep the language of the ideas.
Answer with JSON only: {"concepts": [{"group": 1, "name": "", "ideas": [{"text": "", "from": [1, 2]}]}]}"""


def from_documents(documents: list[tuple[str, list[SectionRecord]]]) -> list[Found]:
    """Every concept the documents' sections teach, one per place, in reading order."""
    found = []
    for document_id, sections in documents:
        for section in sections:
            for index, concept in enumerate(section.concepts):
                if concept.role != "definition":
                    continue
                found.append(
                    Found(
                        name=concept.name,
                        ideas=[{**idea, "source": concept.id} for idea in concept.ideas],
                        sources=[concept.id],
                        names=[concept.name],
                        places={document_id: (section.ordinal, index)},
                        sections=[section.id],
                    )
                )
    return found


async def _neighbours(vectors: list[list[float]]) -> set[tuple[int, int]]:
    """Each concept paired with those closest to it in meaning."""
    async with get_session_factory()() as db:
        rows = await db.execute(
            text(
                "WITH v AS (SELECT n, CAST(e AS text)::vector AS e "
                "FROM jsonb_array_elements(CAST(:vectors AS jsonb)) WITH ORDINALITY AS t(e, n)) "
                "SELECT a.n - 1, b.n - 1 FROM v a CROSS JOIN LATERAL "
                "(SELECT n FROM v WHERE v.n <> a.n ORDER BY v.e <=> a.e, v.n LIMIT :count) b"
            ),
            {"vectors": json.dumps(vectors), "count": NEIGHBOURS},
        )
        return {(min(a, b), max(a, b)) for a, b in rows.all()}


def _same_name(name: str) -> str:
    return "".join(char for char in name.casefold() if char.isalnum())


async def merge(concepts: list[Found], embed: Embed) -> list[Found]:
    """The concepts with those that are the same made one. Raises :class:`NoAnswer`."""
    if len(concepts) > 1:
        vectors = await embed(
            [f"{c.name}: {'; '.join(idea['text'] for idea in c.ideas)}" for c in concepts]
        )
        pairs = await _neighbours(vectors)
    else:
        pairs = set()
    parent = list(range(len(concepts)))

    def root(index: int) -> int:
        while parent[index] != index:
            index = parent[index]
        return index

    by_name: dict[str, int] = {}
    for index, concept in enumerate(concepts):
        first = by_name.setdefault(_same_name(concept.name), index)
        parent[root(index)] = root(first)
    open_pairs = sorted(pair for pair in pairs if root(pair[0]) != root(pair[1]))
    for start in range(0, len(open_pairs), PAIRS_PER_CALL):
        batch = open_pairs[start : start + PAIRS_PER_CALL]
        shown = "\n".join(
            f"Pair {n}\n  a. {listed([concepts[a]])[3:]}\n  b. {listed([concepts[b]])[3:]}"
            for n, (a, b) in enumerate(batch, 1)
        )
        for answer in await ask_list(TaskKind.PATH_BUILDING, _SAME_SYSTEM, shown, key="same"):
            at = number(answer.get("pair"), len(batch))
            if at is not None:
                a, b = batch[at]
                parent[root(b)] = root(a)

    groups: dict[int, list[Found]] = {}
    for index, concept in enumerate(concepts):
        groups.setdefault(root(index), []).append(concept)
    done: list[Found] = []
    joining: list[Found] = []
    for members in groups.values():
        whole = _together(members)
        (joining if len(members) > 1 or len(whole.ideas) > MAX_IDEAS else done).append(whole)
    for start in range(0, len(joining), GROUPS_PER_CALL):
        done += await _join(joining[start : start + GROUPS_PER_CALL])
    logger.info("Merged %d concepts into %d", len(concepts), len(done))
    return done


def _together(members: list[Found]) -> Found:
    """One concept with everything its members have."""
    places: dict[str, tuple[int, ...]] = {}
    for member in members:
        for document, place in member.places.items():
            places[document] = min(place, places.get(document, place))

    def gathered(field: str) -> list[str]:
        return list(dict.fromkeys(item for member in members for item in getattr(member, field)))

    return Found(
        name=members[0].name,
        ideas=[idea for member in members for idea in member.ideas],
        sources=gathered("sources"),
        names=gathered("names"),
        places=places,
        sections=gathered("sections"),
    )


async def _join(groups: list[Found]) -> list[Found]:
    """Each group's ideas made 2–4, the group split when there are more."""
    lines = []
    for n, group in enumerate(groups, 1):
        lines.append(f"Group {n}. Names: {' | '.join(group.names)}")
        lines += [f"  {i}. {idea['text']}" for i, idea in enumerate(group.ideas, 1)]
    try:
        answers = await ask_list(TaskKind.PATH_BUILDING, _JOIN_SYSTEM, "\n".join(lines), key="concepts")
    except NoAnswer:
        answers = []
    written: dict[int, list[dict[str, Any]]] = {}
    for answer in answers:
        at = number(answer.get("group"), len(groups))
        if at is not None:
            written.setdefault(at, []).append(answer)
    result = []
    for at, group in enumerate(groups):
        result += _written(group, written.get(at, []))
    return result


def _written(group: Found, answers: list[dict[str, Any]]) -> list[Found]:
    """*group* as the model wrote it, with every idea accounted for."""
    used: set[int] = set()
    parts: list[tuple[str, list[dict[str, Any]], list[int]]] = []
    for answer in answers:
        ideas, taken = [], []
        for item in answer.get("ideas") if isinstance(answer.get("ideas"), list) else []:
            if not isinstance(item, dict):
                continue
            stands_for = item.get("from") if isinstance(item.get("from"), list) else [item.get("from")]
            numbers = [n for n in (number(x, len(group.ideas)) for x in stands_for) if n is not None]
            numbers = [n for n in numbers if n not in used]
            if not numbers:
                continue
            used.update(numbers)
            taken += numbers
            said = " ".join(str(item.get("text") or "").split())[:400]
            ideas.append({**group.ideas[numbers[0]], "text": said or group.ideas[numbers[0]]["text"]})
        if ideas:
            name = " ".join(str(answer.get("name") or "").split())[:200] or group.name
            parts.append((name, ideas, taken))
    known = {_same_name(idea["text"]) for _, ideas, _ in parts for idea in ideas}
    left = []
    for index, idea in enumerate(group.ideas):
        if index not in used and _same_name(idea["text"]) not in known:
            known.add(_same_name(idea["text"]))
            left.append((index, idea))
    if left and parts and len(parts[-1][1]) + len(left) <= MAX_IDEAS:
        parts[-1][1].extend(idea for _, idea in left)
        parts[-1][2].extend(index for index, _ in left)
    elif left:
        name = group.name
        for start in range(0, len(left), MAX_IDEAS):
            some = left[start : start + MAX_IDEAS]
            parts.append((name, [idea for _, idea in some], [index for index, _ in some]))
    taken_names: set[str] = set()
    result = []
    for name, ideas, taken in parts:
        base, copy = name, 2
        while _same_name(name) in taken_names:
            name, copy = f"{base} ({copy})", copy + 1
        taken_names.add(_same_name(name))
        for start in range(0, len(ideas), MAX_IDEAS):
            some = ideas[start : start + MAX_IDEAS]
            result.append(
                Found(
                    name=name if not start else f"{name} ({start // MAX_IDEAS + 1})",
                    ideas=some,
                    sources=(
                        group.sources
                        if len(parts) == 1
                        else list(dict.fromkeys(group.ideas[i]["source"] for i in taken if group.ideas[i].get("source")))
                        or group.sources
                    ),
                    names=group.names if len(parts) == 1 else [name],
                    places=group.places,
                    sections=group.sections,
                )
            )
    return result


__all__ = ["from_documents", "merge"]
