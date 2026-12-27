"""Build a learning path in the background: documents → concepts → graph → parts.

The model reads and judges; the order comes from the documents and the graph
(:mod:`masterly.learning.ordering`). A goal without documents first gets pages
from the web, kept as documents of a library of their own.

Every step's place is written to the path, so the page can follow it, and
nothing is written to its outline until all of it is there: a stopped or failed
build leaves the path as it was, with a code the page translates. Reading the
documents is kept with them, so trying again only does what is missing. Builds
that a stopped server left half done are taken up again at start.
"""

from __future__ import annotations

import asyncio
import logging

from masterly.learning.ordering import (
    base_order,
    learning_order,
    with_foundations,
    without_cycles,
)
from masterly.multi_user.models import CurrentUser
from masterly.services.knowledge.concepts import get_concept_reader
from masterly.services.knowledge.processing import (
    EMBED_STEP,
    current_embedding,
    get_document_queue,
    store_for,
)
from masterly.services.knowledge.store import KnowledgeError, KnowledgeStore, SectionRecord
from masterly.services.llm.structured import NoAnswer

from .choosing import choose, cut_into_parts
from .found import Found, path_language
from .merging import from_documents, merge
from .paths import (
    Outline,
    OutlineConcept,
    OutlineRelation,
    PathDocumentRecord,
    PathRecord,
    PathStore,
    building_paths_query,
)
from .relating import Relation, relate
from .searching import WRITTEN, find_pages, plan_topics, write_concepts

logger = logging.getLogger(__name__)

POLL_SECONDS = 1.0
# Documents of one path read for concepts at a time.
READ_TOGETHER = 2
# Section titles that tell the model what a document is about.
SHOWN_SECTIONS = 40


class BuildError(Exception):
    """Why a path could not be built; ``code`` is what the page translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _Gone(Exception):
    """The path was deleted while it was being built."""


class _Build:
    def __init__(self, path: PathRecord, paths: PathStore, user: CurrentUser, skip_failed: bool):
        self.path = path
        self.paths = paths
        self.user = user
        self.library: KnowledgeStore = store_for(user)
        self.skip_failed = skip_failed

    def language(self, concepts: list[Found] = ()) -> str:
        """The language to write the path in, given what its documents teach."""
        return path_language(
            self.path.goal, self.path.prior_knowledge, list(concepts), self.user.language
        )

    async def step(self, stage: str, progress: int = 0) -> None:
        if not await self.paths.report(self.path.id, stage, progress):
            raise _Gone

    async def run(self) -> None:
        documents = await self.paths.documents(self.path.id)
        if not documents:
            await self.step("searching")
            documents = await self._from_the_web()
        from_web = bool(documents) and all(document.source_url for document in documents)
        read: list[tuple[str, list[SectionRecord]]] = []
        if documents:
            ready = await self._processed(from_web)
            read = await self._read(ready, from_web)
        concepts = from_documents(read)
        sections: dict[str, SectionRecord] | None = None
        if concepts:
            await self.step("merging")
            concepts = await self._merged(concepts)
            sections = {section.id: section for _, own in read for section in own}
            order = [document_id for document_id, _ in read]
        elif documents and not from_web:
            raise BuildError("no_concepts")
        else:
            await self.step("concepts")
            concepts = await write_concepts(
                self.path.goal, self.path.prior_knowledge, self.language()
            )
            if not concepts:
                raise BuildError("no_concepts")
            order = [WRITTEN]
        await self.step("relating")
        relations = await relate(concepts, sections, self.language(concepts))
        await self.step("choosing")
        choice = await choose(
            concepts,
            self.path.goal,
            self.path.prior_knowledge,
            # Pages found on the web were not chosen by the learner.
            [] if from_web else _contents(documents, read),
        )
        await self.step("arranging")
        outline = await self._arranged(
            concepts, relations, choice.needed, choice.known, order, in_turn=from_web
        )
        if not await self.paths.save_outline(self.path.id, outline):
            raise _Gone

    # --- documents ----------------------------------------------------------

    async def _from_the_web(self) -> list[PathDocumentRecord]:
        """Pages found for the goal, now documents of the path; nothing when none could be."""
        if current_embedding() is None:
            return []  # nothing could be kept to look things up in
        topics = await plan_topics(self.path.goal, self.path.prior_knowledge, self.language())
        await self.step("searching", 20)
        pages = await find_pages(topics)
        await self.step("searching", 90)
        if not pages:
            logger.info("Path %s: no page found on the web", self.path.id)
            return []
        base = await new_library(self.library, self.path.name, self.path.workspace_id)
        added = []
        # One after another: their order in the library is the order to study them.
        for index, page in enumerate(pages, 1):
            title = " ".join(page.title.split()).replace("/", "-")[:80].strip(". ")
            stored = await self.library.add_document(
                base,
                f"{index:02d} - {title or topics[page.topic].name[:80]}.md",
                f"# {page.title}\n\n{page.text}".encode(),
                source_url=page.url,
            )
            if stored is not None:
                added.append(stored[0].id)
        await self.paths.add_documents(self.path.id, added)
        for document_id in added:
            get_document_queue().schedule(document_id, self.user)
        return await self.paths.documents(self.path.id)

    async def _processed(self, from_web: bool) -> list[PathDocumentRecord]:
        """The path's documents once none is being processed any more."""
        while True:
            documents = await self.paths.documents(self.path.id)
            waiting = [item for item in documents if item.status == "processing"]
            shares = [item.progress if item.status == "processing" else 100 for item in documents]
            await self.step("documents", sum(shares) // max(1, len(shares)))
            if not waiting:
                break
            await asyncio.sleep(POLL_SECONDS)
        ready = [item for item in documents if item.status == "ready"]
        if len(ready) < len(documents) and not from_web and not (self.skip_failed and ready):
            raise BuildError("documents_failed")
        return ready

    async def _read(
        self, documents: list[PathDocumentRecord], from_web: bool
    ) -> list[tuple[str, list[SectionRecord]]]:
        """Every document's sections with the concepts they teach."""
        gate = asyncio.Semaphore(READ_TOGETHER)
        reader = get_concept_reader()

        async def one(document_id: str) -> int:
            async with gate:
                # Shared with whoever else needs the document: stopping this
                # build does not stop the reading.
                return await asyncio.shield(reader.start(document_id, self.user))

        await self.step("concepts")
        tasks = [asyncio.create_task(one(document.id)) for document in documents]
        try:
            pending = set(tasks)
            while pending:
                _, pending = await asyncio.wait(pending, timeout=POLL_SECONDS)
                now = {item.id: item for item in await self.paths.documents(self.path.id)}
                shares = [
                    100 if task.done() else now[document.id].progress if _being_read(now, document.id) else 0
                    for task, document in zip(tasks, documents, strict=True)
                ]
                await self.step("concepts", sum(shares) // max(1, len(shares)))
        finally:
            for task in tasks:
                task.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
        failed = sum(1 if isinstance(result, BaseException) else result for result in results)
        if failed and not from_web and not self.skip_failed:
            raise BuildError("concepts_failed")
        return [(document.id, await self.library.sections(document.id)) for document in documents]

    # --- concepts -----------------------------------------------------------

    async def _merged(self, concepts: list[Found]) -> list[Found]:
        embedding = current_embedding()
        if embedding is None:
            raise BuildError("embedding_not_set")
        _, embed_some = embedding

        async def embed(texts: list[str]) -> list[list[float]]:
            vectors: list[list[float]] = []
            try:
                for start in range(0, len(texts), EMBED_STEP):
                    vectors += await embed_some(texts[start : start + EMBED_STEP])
            except Exception as exc:
                logger.warning("Embedding concepts of path %s failed: %s", self.path.id, exc)
                raise BuildError("embedding_failed") from exc
            return vectors

        return await merge(concepts, embed)

    async def _arranged(
        self,
        concepts: list[Found],
        relations: list[Relation],
        needed: set[str],
        known: set[str],
        documents: list[str],
        *,
        in_turn: bool,
    ) -> Outline:
        wanted = needed - known
        if not wanted:
            raise BuildError("nothing_to_learn")
        by_id = {concept.id: concept for concept in concepts}
        requires: dict[str, list[str]] = {}
        for relation in relations:
            requires.setdefault(relation.concept, []).append(relation.requires)
        order = base_order(
            {concept.id: concept.places for concept in concepts},
            documents,
            wanted,
            requires,
            in_turn=in_turn,
        )
        sound = without_cycles(order, requires)
        chosen = with_foundations(wanted, sound, known)
        sequence, moved = learning_order([item for item in order if item in chosen], sound)
        # A concept that is there only for another one: say for which.
        for concept in chosen - wanted:
            before = next((item for item in sequence if concept in sound[item]), None)
            if before is not None:
                moved.add((before, concept))
        parts = await cut_into_parts(
            [by_id[item] for item in sequence], self.path.goal, self.language(concepts)
        )
        return Outline(
            parts=parts,
            concepts=[
                OutlineConcept(
                    item.id, item.name, item.ideas, item.sources, item.id in known, item.id in needed
                )
                for item in concepts
            ],
            relations=[
                OutlineRelation(
                    r.concept, r.requires, r.reason, (r.concept, r.requires) in moved
                )
                for r in relations
                if r.requires in sound[r.concept]
            ],
            order=order,
        )


def _being_read(documents: dict[str, PathDocumentRecord], document_id: str) -> bool:
    document = documents.get(document_id)
    return document is not None and document.stage == "concepts"


def _contents(
    documents: list[PathDocumentRecord], read: list[tuple[str, list[SectionRecord]]]
) -> list[str]:
    """What each document read is about: its file name and its sections' titles."""
    names = {document.id: document.name for document in documents}
    described = []
    for document_id, own in read:
        titles = list(dict.fromkeys(section.title for section in own if section.title))
        shown = "; ".join(titles[:SHOWN_SECTIONS]) + ("; …" if len(titles) > SHOWN_SECTIONS else "")
        described.append(names.get(document_id, "") + (f" (sections: {shown})" if shown else ""))
    return described


async def new_library(library: KnowledgeStore, name: str, workspace_id: str | None = None) -> str:
    """A new library called *name*, or as near to it as is free; its id."""
    plain = name.strip()[:90] or "Learning path"
    for copy in range(1, 50):
        try:
            base = await library.create_base(plain if copy == 1 else f"{plain} ({copy})", workspace_id)
            return base.id
        except KnowledgeError as exc:
            if exc.code != "name_taken":
                raise
    raise KnowledgeError("name_taken")


async def build(paths: PathStore, path_id: str, user: CurrentUser, *, skip_failed: bool = False) -> str:
    """Build the path; "" when it is done, the code of what stopped it, or "gone"."""
    path = await paths.get(path_id)
    if path is None or not path.stage:
        return "gone"
    try:
        await _Build(path, paths, user, skip_failed).run()
    except _Gone:
        return "gone"
    except BuildError as exc:
        code = exc.code
    except NoAnswer:
        code = "model_failed"
    else:
        logger.info("Path %s is built", path_id)
        return ""
    await paths.fail(path_id, code)
    logger.info("Path %s could not be built: %s", path_id, code)
    return code


class PathBuilder:
    """The paths being built in this server."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task] = {}

    def start(self, path_id: str, user: CurrentUser, *, skip_failed: bool = False) -> None:
        """Build the path, already marked as being built, as *user*."""
        self.cancel(path_id)
        task = asyncio.create_task(self._run(path_id, user, skip_failed))
        self._tasks[path_id] = task
        task.add_done_callback(lambda done: self._forget(path_id, done))

    def cancel(self, path_id: str) -> None:
        task = self._tasks.pop(path_id, None)
        if task is not None:
            task.cancel()

    def _forget(self, path_id: str, task: asyncio.Task) -> None:
        if self._tasks.get(path_id) is task:
            del self._tasks[path_id]

    async def _run(self, path_id: str, user: CurrentUser, skip_failed: bool) -> None:
        from masterly.multi_user.paths import user_context

        with user_context(user):
            paths = PathStore(user.id)
            try:
                await build(paths, path_id, user, skip_failed=skip_failed)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Building path %s stopped", path_id)
                await paths.fail(path_id, "failed")

    async def wait(self) -> None:
        """Until every build started so far is over (for tests)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for path_id in list(self._tasks):
            self.cancel(path_id)
        await asyncio.gather(*tasks, return_exceptions=True)


_builder: PathBuilder | None = None


def get_path_builder() -> PathBuilder:
    global _builder
    if _builder is None:
        _builder = PathBuilder()
    return _builder


async def resume_building() -> int:
    """Take up the builds a stopped server left half done; how many."""
    from sqlalchemy import select

    from masterly.db import get_session_factory
    from masterly.db.models import Account
    from masterly.multi_user.context import current_user_for

    async with get_session_factory()() as db:
        rows = (await db.execute(building_paths_query())).all()
        accounts = {
            account.id: account
            for account in await db.scalars(
                select(Account).where(Account.id.in_({account_id for _, account_id in rows}))
            )
        }
    for path_id, account_id in rows:
        if account_id in accounts:
            get_path_builder().start(str(path_id), current_user_for(accounts[account_id]))
    return len(rows)


__all__ = ["PathBuilder", "build", "get_path_builder", "new_library", "resume_building"]
