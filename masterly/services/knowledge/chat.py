"""The knowledge bases a conversation searches.

A conversation keeps the bases the learner chose (``sessions.preferences``);
a new one starts with the workspace's default base. A learning path's
conversation searches the bases chosen as the path's sources, some of them for
one document only. For a turn they become a
``ChatKnowledge``: the bases the tools may search, and an inventory of their
documents for the system prompt, since a search can say what the documents
say but not how many there are or whether one is there.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch
from typing import Any

from .store import BaseRecord, DocumentRecord, KnowledgeStore

# Documents the system prompt names per base; the tool lists the rest.
INVENTORY_LIMIT = 20
LIST_LIMIT = 200
MAX_LIST_LIMIT = 1000
# Bases one conversation can search at once.
MAX_BASES = 5
PREFERENCE = "knowledge_bases"


@dataclass
class ChatKnowledge:
    """What one turn may search: the store, the chosen bases and their documents."""

    store: KnowledgeStore
    bases: list[BaseRecord]
    documents: dict[str, list[DocumentRecord]] = field(default_factory=dict)
    # The answering model reads images, and takes them Anthropic's way.
    vision: bool = False
    anthropic: bool = False
    # Chosen for a learning path rather than for the conversation.
    for_path: bool = False
    # Base id -> the only documents the path uses of it (ids); a base absent is used whole.
    only: dict[str, list[str]] = field(default_factory=dict)

    def find(self, name: str) -> BaseRecord | None:
        """A chosen base by the name the model uses (case and spacing ignored)."""
        wanted = " ".join(str(name or "").split()).casefold()
        for base in self.bases:
            if base.name.casefold() == wanted or base.id == str(name or "").strip():
                return base
        return None

    def names(self) -> str:
        return ", ".join(f'"{base.name}"' for base in self.bases)

    def inventory(self) -> str:
        """The system prompt's account of the chosen bases."""
        chosen_for = "this learning path's materials" if self.for_path else "this conversation"
        lines = [
            "[Knowledge bases]",
            f"The learner chose these knowledge bases for {chosen_for}. Search them with "
            "knowledge_search; its knowledge_base argument is one of these names.",
        ]
        for base in self.bases:
            documents = self.documents.get(base.id, [])
            lines.append(f'- "{base.name}": {_counts(documents)}')
            if base.id in self.only:
                wanted = set(self.only[base.id])
                used = [document_path(item) for item in documents if item.id in wanted]
                lines.append(
                    "  This path uses only: "
                    + ("; ".join(used) if used else "a document since deleted")
                    + ". Search the base, and teach from passages of these documents only."
                )
                continue
            shown = documents[:INVENTORY_LIMIT]
            if shown:
                names = "; ".join(document_path(document) for document in shown)
                more = len(documents) - len(shown)
                tail = f" (and {more} more: knowledge_files lists them all)" if more else ""
                lines.append(f"  {names}{tail}")
        lines.append(
            "Answer how many documents a base holds, what they are called and whether one "
            "is there from this list or knowledge_files, never from search results: a search "
            "shows only the passages it matched."
        )
        return "\n".join(lines)


def document_path(document: DocumentRecord) -> str:
    return f"{document.folder}/{document.file_name}" if document.folder else document.file_name


def _counts(documents: list[DocumentRecord]) -> str:
    if not documents:
        return "no documents yet"
    ready = sum(document.status == "ready" for document in documents)
    parts = [f"{len(documents)} document{'s' if len(documents) != 1 else ''}"]
    if ready != len(documents):
        processing = sum(document.status == "processing" for document in documents)
        failed = sum(document.status == "failed" for document in documents)
        detail = [f"{ready} searchable"]
        if processing:
            detail.append(f"{processing} still being processed")
        if failed:
            detail.append(f"{failed} failed to process")
        parts.append(f"({', '.join(detail)})")
    return " ".join(parts)


def list_files(
    documents: list[DocumentRecord], *, pattern: str = "", limit: Any = None
) -> tuple[list[DocumentRecord], int]:
    """The documents whose name matches *pattern* (a glob or a part of the name), and how many."""
    try:
        wanted = int(limit)
    except (TypeError, ValueError):
        wanted = LIST_LIMIT
    wanted = LIST_LIMIT if wanted <= 0 else min(wanted, MAX_LIST_LIMIT)
    pattern = pattern.strip().casefold()
    if pattern:
        glob = any(mark in pattern for mark in "*?[")
        documents = [
            document
            for document in documents
            if (
                fnmatch.fnmatchcase(document_path(document).casefold(), pattern)
                or fnmatch.fnmatchcase(document.file_name.casefold(), pattern)
                if glob
                else pattern in document_path(document).casefold()
            )
        ]
    return documents[:wanted], len(documents)


def report(base: BaseRecord, documents: list[DocumentRecord], *, pattern: str, limit: Any) -> str:
    """The knowledge_files tool's answer for one base."""
    if not documents:
        return f'Knowledge base "{base.name}" holds no documents.'
    shown, matched = list_files(documents, pattern=pattern, limit=limit)
    lines = [f'Knowledge base "{base.name}": {_counts(documents)}.']
    if pattern:
        if not matched:
            lines.append(f'No document name matches "{pattern}".')
            return "\n".join(lines)
        lines.append(f'Matching "{pattern}": {matched}.')
    if matched > len(shown):
        lines.append(
            f"Showing the first {len(shown)}; {matched - len(shown)} more not listed "
            "(narrow with pattern, or raise limit)."
        )
    for index, document in enumerate(shown, 1):
        status = "" if document.status == "ready" else f" [{document.status}]"
        lines.append(f"{index}. {document_path(document)}{status}")
    return "\n".join(lines)


def chosen_ids(preferences: dict[str, Any] | None) -> list[str] | None:
    """The bases a conversation keeps, or None when it never chose."""
    value = (preferences or {}).get(PREFERENCE)
    if not isinstance(value, list):
        return None
    return [str(item) for item in value if isinstance(item, str)][:MAX_BASES]


async def resolve_bases(
    store: KnowledgeStore, workspace_id: str | None, wanted: list[str] | None
) -> list[BaseRecord]:
    """The workspace's bases among *wanted*, in its order; its default base when *wanted* is None."""
    try:
        bases = await store.list_bases(workspace_id)
    except LookupError:
        return []
    if wanted is None:
        return [base for base in bases if base.is_default][:1]
    keep = set(wanted)
    return [base for base in bases if base.id in keep][:MAX_BASES]


def path_bases(sources: list[Any]) -> tuple[list[str], dict[str, list[str]]]:
    """The knowledge bases among a learning path's sources (ids, in order), and
    for those chosen only in part, the documents chosen."""
    ids: list[str] = []
    whole: set[str] = set()
    only: dict[str, list[str]] = {}
    for source in sorted(sources, key=lambda item: item.position):
        if str(getattr(source.kind, "value", source.kind)) != "knowledge_base":
            continue
        if not source.source_id or not source.available:
            continue
        if source.source_id not in ids:
            ids.append(source.source_id)
        document = str((source.metadata or {}).get("document_id") or "")
        if document:
            only.setdefault(source.source_id, []).append(document)
        else:
            whole.add(source.source_id)
    return ids, {base: documents for base, documents in only.items() if base not in whole}


async def load_knowledge(
    store: KnowledgeStore,
    bases: list[BaseRecord],
    *,
    vision: bool,
    anthropic: bool,
    for_path: bool = False,
    only: dict[str, list[str]] | None = None,
) -> ChatKnowledge | None:
    """The turn's ``ChatKnowledge``; None when no base is chosen."""
    if not bases:
        return None
    documents = {}
    for base in bases:
        documents[base.id] = await store.list_documents(base.id) or []
    return ChatKnowledge(
        store,
        bases,
        documents,
        vision=vision,
        anthropic=anthropic,
        for_path=for_path,
        only=dict(only or {}),
    )


__all__ = [
    "ChatKnowledge",
    "MAX_BASES",
    "PREFERENCE",
    "chosen_ids",
    "document_path",
    "list_files",
    "load_knowledge",
    "path_bases",
    "report",
    "resolve_bases",
]
