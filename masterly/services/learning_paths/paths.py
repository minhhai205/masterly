"""Learning paths with their outline: parts, the concepts to learn in each, where
those come from and what they need first.

Building writes the outline at once when it is done; until the learner agrees to
it, the path is a draft and keeps the concepts left out, so that the learner can
bring them in. Every change locks the path's row and raises its ``revision``, and
every read and write is limited to the account's own workspaces.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.db import get_session_factory
from masterly.db.models import (
    Document,
    DocumentConcept,
    DocumentLibrary,
    DocumentSection,
    LearningPath,
    PathConcept,
    PathConceptPrerequisite,
    PathConceptSource,
    PathDocument,
    PathPart,
    Session,
    Workspace,
)

from .found import path_language


class PathError(ValueError):
    """A refused change; ``code`` is what the page translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class OutlineConcept:
    """A concept found for a path, whether or not it is in the outline."""

    id: str
    name: str
    # [{"text", "quote", "page", "source"}]
    ideas: list[dict[str, Any]]
    # The document concepts it was put together from.
    sources: list[str] = field(default_factory=list)
    # The learner says they know it already; the goal itself asks for it.
    known: bool = False
    needed: bool = False


@dataclass
class OutlineRelation:
    """*concept* needs *requires* first."""

    concept: str
    requires: str
    reason: str = ""
    moved_up: bool = False


@dataclass
class OutlinePart:
    name: str
    objective: str
    concepts: list[str]


@dataclass
class Outline:
    """What building a path comes to."""

    concepts: list[OutlineConcept]
    relations: list[OutlineRelation]
    parts: list[OutlinePart]
    # Every concept in the documents' order, in the outline or not.
    order: list[str]


@dataclass(frozen=True)
class PathDocumentRecord:
    id: str
    library_id: str
    library: str
    name: str
    status: str
    source_url: str
    stage: str = ""
    progress: int = 0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass(frozen=True)
class PathRecord:
    """A path without its outline."""

    id: str
    workspace_id: str
    name: str
    emoji: str
    goal: str
    prior_knowledge: str
    status: str
    stage: str
    progress: int
    error: str
    revision: int
    parts: int
    concepts: int
    session_count: int
    created_at: float
    updated_at: float

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass(frozen=True)
class ArrangedPart:
    """A part as the learner leaves it; a new one has no id."""

    id: str | None
    name: str
    objective: str
    concepts: list[str]


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _epoch(value: datetime | None) -> float:
    return value.timestamp() if value is not None else 0.0


class PathStore:
    """The learning paths of one account."""

    def __init__(self, account_id: str | uuid.UUID) -> None:
        resolved = _uuid(account_id)
        if resolved is None:
            raise ValueError(f"Not an account id: {account_id!r}")
        self.account_id = resolved

    @asynccontextmanager
    async def _db(self) -> AsyncIterator[AsyncSession]:
        async with get_session_factory()() as db, db.begin():
            yield db

    def _mine(self):
        return LearningPath.workspace_id.in_(
            select(Workspace.id).where(Workspace.account_id == self.account_id)
        )

    async def _row(self, db: AsyncSession, path_id: Any, *, lock: bool = False) -> LearningPath | None:
        pid = _uuid(path_id)
        if pid is None:
            return None
        query = select(LearningPath).where(LearningPath.id == pid, self._mine())
        return await db.scalar(query.with_for_update() if lock else query)

    async def _changed(self, db: AsyncSession, row: LearningPath) -> None:
        row.revision += 1
        await db.flush()
        await db.refresh(row)

    # --- paths --------------------------------------------------------------

    @staticmethod
    def _with_counts():
        parts = (
            select(func.count(PathPart.id))
            .where(PathPart.path_id == LearningPath.id)
            .correlate(LearningPath)
            .scalar_subquery()
        )
        concepts = (
            select(func.count(PathConcept.id))
            .join(PathPart, PathPart.id == PathConcept.part_id)
            .where(PathPart.path_id == LearningPath.id)
            .correlate(LearningPath)
            .scalar_subquery()
        )
        sessions = (
            select(func.count(Session.id))
            .where(Session.path_id == LearningPath.id)
            .correlate(LearningPath)
            .scalar_subquery()
        )
        return select(LearningPath, parts, concepts, sessions)

    @staticmethod
    def _record(row: LearningPath, parts: int, concepts: int, sessions: int) -> PathRecord:
        return PathRecord(
            id=str(row.id),
            workspace_id=str(row.workspace_id),
            name=row.name,
            emoji=row.emoji,
            goal=row.goal,
            prior_knowledge=row.prior_knowledge,
            status=row.status,
            stage=row.stage,
            progress=row.progress,
            error=row.error,
            revision=row.revision,
            parts=parts,
            concepts=concepts,
            session_count=sessions,
            created_at=_epoch(row.created_at),
            updated_at=_epoch(row.updated_at),
        )

    async def list_paths(self) -> list[PathRecord]:
        """Most recently changed first."""
        async with self._db() as db:
            rows = await db.execute(
                self._with_counts().where(self._mine()).order_by(LearningPath.updated_at.desc())
            )
            return [self._record(*row) for row in rows.all()]

    async def get(self, path_id: str) -> PathRecord | None:
        pid = _uuid(path_id)
        if pid is None:
            return None
        async with self._db() as db:
            found = (
                await db.execute(self._with_counts().where(LearningPath.id == pid, self._mine()))
            ).first()
            return self._record(*found) if found else None

    async def create(
        self,
        *,
        name: str,
        goal: str,
        prior_knowledge: str = "",
        emoji: str = "",
        stage: str = "",
        workspace_id: str | None = None,
    ) -> str:
        """A draft with no outline yet, in the account's default workspace unless told; its id."""
        async with self._db() as db:
            query = select(Workspace.id).where(Workspace.account_id == self.account_id)
            wanted = _uuid(workspace_id) if workspace_id else None
            query = query.where(Workspace.id == wanted) if wanted else query.where(Workspace.is_default)
            workspace = await db.scalar(query)
            if workspace is None:
                raise LookupError("No workspace of this account to hold the path")
            row = LearningPath(
                id=uuid.uuid4(),
                workspace_id=workspace,
                name=name,
                emoji=emoji,
                goal=goal,
                prior_knowledge=prior_knowledge,
                status="draft",
                stage=stage,
                revision=1,
            )
            db.add(row)
            return str(row.id)

    async def rename(self, path_id: str, name: str) -> bool:
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                return False
            row.name = name
            await self._changed(db, row)
            return True

    async def delete(self, path_id: str) -> bool:
        """Remove the path with its outline and its conversations; the documents stay."""
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                return False
            await db.execute(delete(Session).where(Session.path_id == row.id))
            await db.delete(row)
            return True

    # --- documents ----------------------------------------------------------

    async def add_documents(self, path_id: str, document_ids: list[str]) -> None:
        """Build the path from these documents of the account too."""
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                raise LookupError(path_id)
            have = set(
                await db.scalars(
                    select(PathDocument.document_id).where(PathDocument.path_id == row.id)
                )
            )
            mine = set(
                await db.scalars(
                    select(Document.id)
                    .join(DocumentLibrary, DocumentLibrary.id == Document.library_id)
                    .join(Workspace, Workspace.id == DocumentLibrary.workspace_id)
                    .where(
                        Workspace.account_id == self.account_id,
                        Document.id.in_([_uuid(item) for item in document_ids]),
                    )
                )
            )
            db.add_all(
                PathDocument(path_id=row.id, document_id=document) for document in mine - have
            )

    async def forget_documents(self, path_id: str) -> None:
        """Build the path from none of its documents any more; they stay in their library."""
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is not None:
                await db.execute(delete(PathDocument).where(PathDocument.path_id == row.id))

    async def documents(self, path_id: str) -> list[PathDocumentRecord]:
        """The documents the path is built from, in the order they were added to their library."""
        async with self._db() as db:
            row = await self._row(db, path_id)
            if row is None:
                return []
            rows = await db.execute(
                select(Document, DocumentLibrary.name)
                .join(PathDocument, PathDocument.document_id == Document.id)
                .join(DocumentLibrary, DocumentLibrary.id == Document.library_id)
                .where(PathDocument.path_id == row.id)
                .order_by(Document.created_at, Document.file_name)
            )
            return [
                PathDocumentRecord(
                    id=str(document.id),
                    library_id=str(document.library_id),
                    library=library,
                    name=document.file_name,
                    status=document.status,
                    source_url=document.source_url,
                    stage=document.stage,
                    progress=document.progress,
                    error=document.error,
                )
                for document, library in rows.all()
            ]

    async def paths_using(self, document_ids: list[str]) -> dict[str, list[str]]:
        """The names of the account's paths built from each of these documents."""
        async with self._db() as db:
            rows = await db.execute(
                select(PathDocument.document_id, LearningPath.name)
                .join(LearningPath, LearningPath.id == PathDocument.path_id)
                .where(
                    self._mine(),
                    PathDocument.document_id.in_([_uuid(item) for item in document_ids]),
                )
                .order_by(LearningPath.name)
            )
            found: dict[str, list[str]] = {}
            for document, name in rows.all():
                found.setdefault(str(document), []).append(name)
            return found

    # --- building -----------------------------------------------------------

    async def start_build(
        self, path_id: str, *, goal: str | None = None, prior_knowledge: str | None = None, stage: str
    ) -> bool:
        """Mark the path as being built, with what the learner changed first.
        False when it is not theirs; refused (``building``) when it already is."""
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                return False
            if row.stage:
                raise PathError("building")
            if goal is not None:
                row.goal = goal
            if prior_knowledge is not None:
                row.prior_knowledge = prior_knowledge
            row.stage, row.progress, row.error = stage, 0, ""
            await self._changed(db, row)
            return True

    async def report(self, path_id: str, stage: str, progress: int) -> bool:
        """Note how far building is; False when the path is gone."""
        async with self._db() as db:
            result = await db.execute(
                update(LearningPath)
                .where(LearningPath.id == _uuid(path_id), self._mine())
                .values(
                    stage=stage,
                    progress=max(0, min(100, progress)),
                    # Not a change the learner made: the list keeps its order.
                    updated_at=LearningPath.updated_at,
                )
            )
            return bool(result.rowcount)

    async def fail(self, path_id: str, code: str) -> None:
        async with self._db() as db:
            await db.execute(
                update(LearningPath)
                .where(LearningPath.id == _uuid(path_id), self._mine())
                .values(stage="", progress=0, error=code)
            )

    async def save_outline(self, path_id: str, outline: Outline) -> bool:
        """Make *outline* the path's outline, a draft to agree to; False when the path is gone."""
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                return False
            await db.execute(delete(PathPart).where(PathPart.path_id == row.id))
            concepts = {concept.id: concept for concept in outline.concepts}
            chosen: set[str] = set()
            for index, part in enumerate(outline.parts):
                stored = PathPart(
                    id=uuid.uuid4(),
                    path_id=row.id,
                    position=index,
                    name=part.name,
                    objective=part.objective,
                )
                db.add(stored)
                await db.flush()
                for place, concept_id in enumerate(part.concepts):
                    await self._add_concept(db, concepts[concept_id], stored.id, place)
                    chosen.add(concept_id)
            await db.flush()
            inside = [r for r in outline.relations if r.concept in chosen and r.requires in chosen]
            db.add_all(self._relation_row(relation) for relation in inside)
            row.candidates = _candidates(
                [concept for concept in outline.concepts if concept.id not in chosen],
                [relation for relation in outline.relations if relation not in inside],
                outline.order,
            )
            row.status, row.stage, row.progress, row.error = "draft", "", 100, ""
            await self._changed(db, row)
            return True

    @staticmethod
    async def _add_concept(
        db: AsyncSession,
        concept: OutlineConcept,
        part_id: uuid.UUID,
        position: int,
        status: str = "new",
    ) -> None:
        concept_id = uuid.UUID(concept.id)
        db.add(
            PathConcept(
                id=concept_id,
                part_id=part_id,
                position=position,
                name=concept.name,
                ideas=concept.ideas,
                status=status,
            )
        )
        await db.flush()
        # A document may have been deleted since: its concepts are gone with it.
        there = await db.scalars(
            select(DocumentConcept.id).where(
                DocumentConcept.id.in_([_uuid(source) for source in concept.sources])
            )
        )
        db.add_all(PathConceptSource(concept_id=concept_id, document_concept_id=s) for s in there)

    @staticmethod
    def _relation_row(relation: OutlineRelation) -> PathConceptPrerequisite:
        return PathConceptPrerequisite(
            concept_id=uuid.UUID(relation.concept),
            requires_id=uuid.UUID(relation.requires),
            reason=relation.reason,
            moved_up=relation.moved_up,
        )

    # --- the outline --------------------------------------------------------

    async def _parts(self, db: AsyncSession, path_id: uuid.UUID) -> list[PathPart]:
        return list(
            await db.scalars(
                select(PathPart).where(PathPart.path_id == path_id).order_by(PathPart.position)
            )
        )

    async def _concepts(self, db: AsyncSession, path_id: uuid.UUID) -> list[PathConcept]:
        """In learning order."""
        return list(
            await db.scalars(
                select(PathConcept)
                .join(PathPart, PathPart.id == PathConcept.part_id)
                .where(PathPart.path_id == path_id)
                .order_by(PathPart.position, PathConcept.position)
            )
        )

    async def outline(self, path_id: str) -> dict[str, Any]:
        """The parts with their concepts, each with its sources and what it needs
        first, and the concepts left out; empty for a path not found."""
        async with self._db() as db:
            row = await self._row(db, path_id)
            if row is None:
                return {"parts": [], "candidates": []}
            parts = await self._parts(db, row.id)
            concepts = await self._concepts(db, row.id)
            ids = [concept.id for concept in concepts]
            candidates = _read_candidates(row.candidates)
            sources = await self._sources(db, ids, candidates.concepts)
            names = {str(concept.id): concept.name for concept in concepts}
            needs: dict[str, list[dict[str, Any]]] = {}
            for relation in await db.scalars(
                select(PathConceptPrerequisite).where(PathConceptPrerequisite.concept_id.in_(ids))
            ):
                needs.setdefault(str(relation.concept_id), []).append(
                    {
                        "id": str(relation.requires_id),
                        "name": names.get(str(relation.requires_id), ""),
                        "reason": relation.reason,
                        "moved_up": relation.moved_up,
                    }
                )
            # What the outline needs of the concepts left out of it.
            needed_by: dict[str, list[str]] = {}
            for left in candidates.relations:
                if left.concept in names and left.requires not in names:
                    needed_by.setdefault(left.requires, []).append(names[left.concept])
            by_part: dict[uuid.UUID, list[dict[str, Any]]] = {}
            for concept in concepts:
                by_part.setdefault(concept.part_id, []).append(
                    {
                        "id": str(concept.id),
                        "name": concept.name,
                        "status": concept.status,
                        "ideas": concept.ideas,
                        "sources": sources.get(str(concept.id), []),
                        "requires": needs.get(str(concept.id), []),
                    }
                )
            return {
                "parts": [
                    {
                        "id": str(part.id),
                        "name": part.name,
                        "objective": part.objective,
                        "status": part.status,
                        "concepts": by_part.get(part.id, []),
                    }
                    for part in parts
                ],
                "candidates": [
                    {
                        "id": concept.id,
                        "name": concept.name,
                        "ideas": concept.ideas,
                        "known": concept.known,
                        "needed_by": needed_by.get(concept.id, []),
                        "sources": sources.get(concept.id, []),
                    }
                    for concept in candidates.concepts
                ],
            }

    async def _sources(
        self, db: AsyncSession, ids: list[uuid.UUID], candidates: list[OutlineConcept]
    ) -> dict[str, list[dict[str, Any]]]:
        """Where in the documents each concept is, by its id."""
        owners: dict[uuid.UUID, list[str]] = {}
        for concept_id, source in (
            await db.execute(
                select(PathConceptSource.concept_id, PathConceptSource.document_concept_id).where(
                    PathConceptSource.concept_id.in_(ids)
                )
            )
        ).all():
            owners.setdefault(source, []).append(str(concept_id))
        for candidate in candidates:
            for source in candidate.sources:
                if (found := _uuid(source)) is not None:
                    owners.setdefault(found, []).append(candidate.id)
        rows = await db.execute(
            select(DocumentConcept, DocumentSection.title, Document)
            .join(DocumentSection, DocumentSection.id == DocumentConcept.section_id)
            .join(Document, Document.id == DocumentSection.document_id)
            .where(DocumentConcept.id.in_(list(owners)))
            .order_by(Document.created_at, DocumentSection.ordinal, DocumentConcept.ordinal)
        )
        result: dict[str, list[dict[str, Any]]] = {}
        for concept, section, document in rows.all():
            for owner in owners[concept.id]:
                result.setdefault(owner, []).append(
                    {
                        "document_id": str(document.id),
                        "library_id": str(document.library_id),
                        "document": document.file_name,
                        "source_url": document.source_url,
                        "section": section,
                        "page": concept.page,
                        "quote": concept.quote,
                    }
                )
        return result

    async def _draft(self, db: AsyncSession, path_id: str, revision: int | None) -> LearningPath | None:
        """The path, locked, when its outline may be changed; None when it is not theirs."""
        row = await self._row(db, path_id, lock=True)
        if row is None:
            return None
        if row.stage:
            raise PathError("building")
        if row.status != "draft":
            raise PathError("approved")
        if revision is not None and row.revision != revision:
            raise PathError("changed")
        return row

    async def arrange(self, path_id: str, revision: int, parts: list[ArrangedPart]) -> bool:
        """Make the outline these parts with these concepts, in this order.

        A concept left out of every part goes back among the candidates; a part
        left without concepts goes. False when the path is not the account's.
        """
        async with self._db() as db:
            row = await self._draft(db, path_id, revision)
            if row is None:
                return False
            concepts = {str(concept.id): concept for concept in await self._concepts(db, row.id)}
            stored = {str(part.id): part for part in await self._parts(db, row.id)}
            wanted = [concept for part in parts for concept in part.concepts]
            if (
                len(set(wanted)) != len(wanted)
                or not set(wanted) <= set(concepts)
                or any(part.id is not None and part.id not in stored for part in parts)
            ):
                raise PathError("bad_outline")
            await self._leave_out(db, row, [c for key, c in concepts.items() if key not in set(wanted)])
            kept: set[uuid.UUID] = set()
            for index, part in enumerate(part for part in parts if part.concepts):
                target = stored.get(part.id or "")
                if target is None or target.id in kept:
                    target = PathPart(id=uuid.uuid4(), path_id=row.id, position=index, name="")
                    db.add(target)
                target.position, target.name, target.objective = index, part.name, part.objective
                await db.flush()
                kept.add(target.id)
                for place, concept_id in enumerate(part.concepts):
                    concepts[concept_id].part_id = target.id
                    concepts[concept_id].position = place
            await db.flush()
            await db.execute(
                delete(PathPart).where(PathPart.path_id == row.id, PathPart.id.not_in(kept))
            )
            await self._changed(db, row)
            return True

    async def _leave_out(
        self, db: AsyncSession, row: LearningPath, concepts: list[PathConcept]
    ) -> None:
        """Move concepts of the outline, with their relations, to the candidates."""
        if not concepts:
            return
        ids = [concept.id for concept in concepts]
        candidates = _read_candidates(row.candidates)
        sources: dict[uuid.UUID, list[str]] = {}
        for concept_id, source in (
            await db.execute(
                select(PathConceptSource.concept_id, PathConceptSource.document_concept_id).where(
                    PathConceptSource.concept_id.in_(ids)
                )
            )
        ).all():
            sources.setdefault(concept_id, []).append(str(source))
        touching = await db.scalars(
            select(PathConceptPrerequisite).where(
                PathConceptPrerequisite.concept_id.in_(ids)
                | PathConceptPrerequisite.requires_id.in_(ids)
            )
        )
        relations = [
            OutlineRelation(str(item.concept_id), str(item.requires_id), item.reason)
            for item in touching
        ]
        for concept in concepts:
            candidates.concepts.append(
                OutlineConcept(
                    str(concept.id), concept.name, list(concept.ideas), sources.get(concept.id, [])
                )
            )
        row.candidates = _candidates(
            candidates.concepts, [*candidates.relations, *relations], candidates.order
        )
        await db.execute(delete(PathConcept).where(PathConcept.id.in_(ids)))
        for concept in concepts:
            db.expunge(concept)

    async def bring_in(self, path_id: str, revision: int, wanted: list[str]) -> bool:
        """Put candidates into the outline, with what they need of the other candidates.

        Each goes where the documents have it, but before what needs it. False
        when the path is not the account's.
        """
        async with self._db() as db:
            row = await self._draft(db, path_id, revision)
            if row is None:
                return False
            candidates = _read_candidates(row.candidates)
            waiting = {concept.id: concept for concept in candidates.concepts}
            if not wanted or not set(wanted) <= set(waiting):
                raise PathError("bad_outline")
            reasons = {(r.concept, r.requires): r.reason for r in candidates.relations}
            stored = await db.scalars(
                select(PathConceptPrerequisite)
                .join(PathConcept, PathConcept.id == PathConceptPrerequisite.concept_id)
                .join(PathPart, PathPart.id == PathConcept.part_id)
                .where(PathPart.path_id == row.id)
            )
            needs: dict[str, set[str]] = {}
            for concept, other in [*reasons, *((str(r.concept_id), str(r.requires_id)) for r in stored)]:
                needs.setdefault(concept, set()).add(other)

            coming = list(wanted)
            for concept in coming:  # grows while it is read
                coming += [
                    other
                    for other in sorted(needs.get(concept, ()))
                    if other in waiting and other not in coming and not waiting[other].known
                ]
            place = {concept: index for index, concept in enumerate(candidates.order)}
            coming.sort(key=lambda concept: place.get(concept, len(place)))

            parts = await self._parts(db, row.id)
            lists: dict[uuid.UUID, list[str]] = {part.id: [] for part in parts}
            for concept in await self._concepts(db, row.id):
                lists[concept.part_id].append(str(concept.id))
            if not parts:
                parts = [PathPart(id=uuid.uuid4(), path_id=row.id, position=0, name=row.name)]
                db.add(parts[0])
                await db.flush()
                lists = {parts[0].id: []}
            added: set[str] = set()
            moved: set[tuple[str, str]] = set()

            def put(concept: str) -> None:
                """After its neighbour in the documents, before what needs it."""
                if concept in added or concept not in coming:
                    return
                added.add(concept)
                for other in sorted(needs.get(concept, ()), key=lambda item: place.get(item, 0)):
                    put(other)
                flat = [(part.id, item) for part in parts for item in lists[part.id]]
                rank = place.get(concept, len(place))
                after = max(
                    (i for i, (_, item) in enumerate(flat) if place.get(item, -1) < rank), default=-1
                )
                first = next(
                    (i for i, (_, item) in enumerate(flat) if concept in needs.get(item, ())), None
                )
                if first is not None and first <= after:
                    moved.add((flat[first][1], concept))
                    part, neighbour = flat[first]
                    lists[part].insert(lists[part].index(neighbour), concept)
                elif after >= 0:
                    part, neighbour = flat[after]
                    lists[part].insert(lists[part].index(neighbour) + 1, concept)
                else:
                    lists[parts[0].id].insert(0, concept)

            for concept in coming:
                put(concept)
            for concept in coming:
                part = next(part for part, items in lists.items() if concept in items)
                await self._add_concept(db, waiting[concept], part, lists[part].index(concept))
            await db.flush()
            for concept in await self._concepts(db, row.id):
                concept.position = lists[concept.part_id].index(str(concept.id))
            inside = {item for items in lists.values() for item in items}
            brought = [r for r in candidates.relations if r.concept in inside and r.requires in inside]
            db.add_all(
                self._relation_row(
                    OutlineRelation(r.concept, r.requires, r.reason, (r.concept, r.requires) in moved)
                )
                for r in brought
            )
            row.candidates = _candidates(
                [concept for key, concept in waiting.items() if key not in added],
                [relation for relation in candidates.relations if relation not in brought],
                candidates.order,
            )
            await self._changed(db, row)
            return True

    async def approve(self, path_id: str, revision: int, *, account_language: str = "vi") -> bool:
        """The learner agrees to the outline: the path can be learned.

        What they said they know, as far as the goal or the outline needs it, becomes
        a first part, to be asked about; the rest left out is let go. False when the
        path is not theirs.
        """
        async with self._db() as db:
            row = await self._draft(db, path_id, revision)
            if row is None:
                return False
            concepts = await self._concepts(db, row.id)
            if not concepts:
                raise PathError("empty")
            await self._claim(db, row, {str(concept.id) for concept in concepts}, account_language)
            row.status, row.candidates, row.error = "active", {}, ""
            await self._changed(db, row)
            return True


    async def _claim(
        self, db: AsyncSession, row: LearningPath, outline: set[str], account_language: str
    ) -> None:
        """Put what the learner says they know in front, as concepts to be asked about."""
        candidates = _read_candidates(row.candidates)
        known = {concept.id: concept for concept in candidates.concepts if concept.known}
        needs: dict[str, list[str]] = {}
        for relation in candidates.relations:
            needs.setdefault(relation.concept, []).append(relation.requires)
        reached = [concept.id for concept in known.values() if concept.needed]
        reached += [other for concept in outline for other in needs.get(concept, ())]
        claimed: set[str] = set()
        while reached:
            concept_id = reached.pop()
            if concept_id in known and concept_id not in claimed:
                claimed.add(concept_id)
                reached += needs.get(concept_id, ())
        if not claimed:
            return
        for part in await self._parts(db, row.id):
            part.position += 1
        language = path_language(
            row.goal, row.prior_knowledge, list(known.values()), account_language
        )
        first = PathPart(
            id=uuid.uuid4(),
            path_id=row.id,
            position=0,
            name="Điều bạn đã biết" if language == "vi" else "What you already know",
            objective=(
                "Mỗi khái niệm một câu hỏi; trả lời đúng thì không phải học lại."
                if language == "vi"
                else "One question on each concept; a right answer means it need not be taught."
            ),
        )
        db.add(first)
        await db.flush()
        place = {concept: index for index, concept in enumerate(candidates.order)}
        for index, concept_id in enumerate(
            sorted(claimed, key=lambda item: place.get(item, len(place)))
        ):
            await self._add_concept(db, known[concept_id], first.id, index, status="claimed")
        await db.flush()
        inside = outline | claimed
        db.add_all(
            self._relation_row(OutlineRelation(r.concept, r.requires, r.reason))
            for r in candidates.relations
            if r.concept in inside and r.requires in claimed
        )


@dataclass
class _Candidates:
    concepts: list[OutlineConcept]
    relations: list[OutlineRelation]
    order: list[str]


def _candidates(
    concepts: list[OutlineConcept], relations: list[OutlineRelation], order: list[str]
) -> dict[str, Any]:
    """The JSON kept in ``learning_paths.candidates``, in the documents' order."""
    place = {concept: index for index, concept in enumerate(order)}
    seen: dict[tuple[str, str], OutlineRelation] = {}
    for relation in relations:
        seen.setdefault((relation.concept, relation.requires), relation)
    return {
        "concepts": [
            {
                "id": concept.id,
                "name": concept.name,
                "ideas": concept.ideas,
                "sources": concept.sources,
                "known": concept.known,
                "needed": concept.needed,
            }
            for concept in sorted(concepts, key=lambda item: place.get(item.id, len(place)))
        ],
        "relations": [
            {"concept": r.concept, "requires": r.requires, "reason": r.reason} for r in seen.values()
        ],
        "order": order,
    }


def _read_candidates(value: Any) -> _Candidates:
    data = value if isinstance(value, dict) else {}
    return _Candidates(
        [OutlineConcept(**item) for item in data.get("concepts", [])],
        [OutlineRelation(**item) for item in data.get("relations", [])],
        list(data.get("order", [])),
    )


def building_paths_query():
    """Every path being built, with the account it belongs to."""
    return (
        select(LearningPath.id, Workspace.account_id)
        .join(Workspace, Workspace.id == LearningPath.workspace_id)
        .where(LearningPath.stage != "")
        .order_by(LearningPath.created_at)
    )


__all__ = [
    "ArrangedPart",
    "Outline",
    "OutlineConcept",
    "OutlinePart",
    "OutlineRelation",
    "PathDocumentRecord",
    "PathError",
    "PathRecord",
    "PathStore",
    "building_paths_query",
]
