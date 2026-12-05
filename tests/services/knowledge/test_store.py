"""Knowledge bases on PostgreSQL, scoped to one account."""

from __future__ import annotations

import asyncio

import pytest

from masterly.db.engine import dispose_engine
from masterly.services.knowledge.store import KnowledgeError, KnowledgeStore
from masterly.storage import get_storage
from tests.conftest import new_learner, new_owner


def run(work):
    async def main():
        try:
            return await work()
        finally:
            await dispose_engine()

    return asyncio.run(main())


@pytest.fixture
def owner(needs_db):
    return new_owner()


def store_of(account, language="vi") -> KnowledgeStore:
    return KnowledgeStore(str(account.group_id), account.id, language=language)


def test_each_workspace_gets_one_default_base(owner):
    store = store_of(owner)

    async def work():
        first, again = await asyncio.gather(store.list_bases(), store.list_bases())
        assert [b.name for b in first] == ["Tài liệu của tôi"] and first[0].is_default
        assert [b.id for b in again] == [first[0].id]
        assert [b.id for b in await store.list_bases()] == [first[0].id]

    run(work)


def test_bases_are_created_made_default_and_deleted(owner):
    store = store_of(owner, "en")

    async def work():
        made = await store.create_base("  Giải   tích ")
        assert made.name == "Giải tích" and not made.is_default
        with pytest.raises(KnowledgeError, match="name_taken"):
            await store.create_base("giải tích")
        with pytest.raises(KnowledgeError, match="bad_name"):
            await store.create_base("   ")
        names = [b.name for b in await store.list_bases()]
        assert names == ["My documents", "Giải tích"]

        default = (await store.list_bases())[0]
        with pytest.raises(KnowledgeError, match="default_base"):
            await store.delete_base(default.id)
        assert (await store.set_default(made.id)).is_default
        listed = await store.list_bases()
        assert [(b.name, b.is_default) for b in listed] == [("Giải tích", True), ("My documents", False)]
        assert await store.delete_base(default.id) == []
        assert await store.get_base(default.id) is None
        assert await store.delete_base(default.id) is None

    run(work)


def test_another_account_sees_nothing(owner):
    mine = store_of(owner)
    other = store_of(new_learner(owner.group_id))

    async def work():
        base = await mine.create_base("Riêng")
        document, _ = await mine.add_document(base.id, "a.txt", b"hello")
        assert await other.get_base(base.id) is None
        assert await other.list_documents(base.id) is None
        assert await other.get_document(document.id) is None
        assert await other.add_document(base.id, "b.txt", b"x") is None
        assert await other.delete_document(document.id) is None
        assert await other.delete_base(base.id) is None
        assert base.id not in {b.id for b in await other.list_bases()}

    run(work)


def test_documents_are_kept_replaced_moved_and_deleted(owner):
    store = store_of(owner)

    async def work():
        base = (await store.list_bases())[0]
        first, replaced = await store.add_document(base.id, "notes.md", b"# One", "Chương 1/Bài 1")
        assert replaced is None and first.status == "processing" and first.folder == "Chương 1/Bài 1"
        assert await store.read_original(first) == b"# One"
        assert (await store.get_base(base.id)).folders == ["Chương 1", "Chương 1/Bài 1"]

        second, replaced = await store.add_document(base.id, "notes.md", b"# Two", "Chương 1/Bài 1")
        assert replaced.id == first.id and await get_storage().get(first.storage_key) is None
        assert [d.id for d in await store.list_documents(base.id)] == [second.id]

        for bad in ("", "a.exe", "noext"):
            with pytest.raises(KnowledgeError):
                await store.add_document(base.id, bad, b"x")
        with pytest.raises(KnowledgeError, match="empty"):
            await store.add_document(base.id, "a.txt", b"")
        with pytest.raises(KnowledgeError, match="bad_folder"):
            await store.add_document(base.id, "a.txt", b"x", "../up")

        other, _ = await store.add_document(base.id, "notes.md", b"# Top")
        with pytest.raises(KnowledgeError, match="name_taken"):
            await store.move_document(other.id, "Chương 1/Bài 1")
        moved = await store.move_document(other.id, "Khác")
        assert moved.folder == "Khác" and "Khác" in (await store.get_base(base.id)).folders

        assert (await store.delete_document(second.id)).id == second.id
        assert await get_storage().get(second.storage_key) is None
        assert await store.get_document(second.id) is None

    run(work)


def test_folders_are_made_and_moved_with_what_they_hold(owner):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Thư mục")
        await store.add_folder(base.id, "A/B")
        await store.add_folder(base.id, "C")
        document, _ = await store.add_document(base.id, "x.txt", b"x", "A/B")

        moved = await store.move_folder(base.id, "A", "C")
        assert moved.folders == ["C", "C/A", "C/A/B"]
        assert (await store.get_document(document.id)).folder == "C/A/B"

        with pytest.raises(KnowledgeError, match="into_itself"):
            await store.move_folder(base.id, "C", "C/A")
        with pytest.raises(KnowledgeError, match="no_folder"):
            await store.move_folder(base.id, "Z", "")
        await store.add_folder(base.id, "A")
        with pytest.raises(KnowledgeError, match="folder_taken"):
            await store.move_folder(base.id, "C/A", "")
        back = await store.move_folder(base.id, "C/A/B", "")
        assert back.folders == ["A", "B", "C", "C/A"]
        assert (await store.get_document(document.id)).folder == "B"

    run(work)


def test_a_failed_document_is_retried_and_progress_is_reported(owner):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Lỗi")
        document, _ = await store.add_document(base.id, "a.txt", b"x")
        with pytest.raises(KnowledgeError, match="not_failed"):
            await store.retry(document.id)
        assert await store.report(document.id, "embedding", 40)
        assert (await store.get_document(document.id)).progress == 40
        await store.fail(document.id, "unreadable")
        failed = await store.get_document(document.id)
        assert (failed.status, failed.error, failed.progress) == ("failed", "unreadable", 0)
        assert not await store.report(document.id, "embedding", 50)
        again = await store.retry(document.id)
        assert (again.status, again.error) == ("processing", "")

    run(work)
