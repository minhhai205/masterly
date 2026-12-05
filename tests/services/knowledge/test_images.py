"""Reading a document's images with the chat model: once each, and not at all when it cannot."""

from __future__ import annotations

import asyncio

from masterly.services.knowledge.images import read_images
from masterly.utils.document_images import DocumentImage


def image(n: int, kind: str = "figure") -> DocumentImage:
    return DocumentImage(kind, n, b"x" * n, "image/jpeg", f"hash{n}")


class Model:
    def __init__(self, fail: set[str] = frozenset(), reads_images: bool = True) -> None:
        self.sent: list[str] = []
        self.fail = fail
        self.reads_images = reads_images

    async def read(self, picture: DocumentImage) -> str:
        self.sent.append(picture.sha256)
        if not self.reads_images or picture.sha256 in self.fail:
            raise RuntimeError("no")
        return f"about {picture.sha256}"


def run(images, known, reader):
    steps: list[tuple[int, int]] = []

    async def progress(done, total):
        steps.append((done, total))

    result = asyncio.run(read_images(images, known, reader, progress))
    return result, steps


def test_images_read_before_are_not_sent_again():
    model = Model()

    result, steps = run([image(1), image(2), image(3)], {"hash2": "kept"}, (model.read, True))

    assert sorted(model.sent) == ["hash1", "hash3"]
    assert result.texts == {"hash1": "about hash1", "hash2": "kept", "hash3": "about hash3"}
    assert (result.read, result.reused, result.failed) == (2, 1, 0)
    assert steps[-1] == (2, 2)


def test_an_image_the_model_fails_on_is_counted_and_the_rest_go_on():
    model = Model(fail={"hash2"})

    result, _ = run([image(1), image(2), image(3)], {}, (model.read, True))

    assert set(result.texts) == {"hash1", "hash3"}
    assert (result.read, result.failed, result.unavailable) == (2, 1, False)


def test_a_model_not_known_to_read_images_is_tried_once():
    model = Model(reads_images=False)

    result, _ = run([image(1), image(2), image(3)], {}, (model.read, False))

    assert model.sent == ["hash1"]
    assert result.unavailable and result.texts == {} and result.failed == 0


def test_a_model_not_known_to_read_images_that_can_reads_them_all():
    model = Model()

    result, _ = run([image(1), image(2)], {}, (model.read, False))

    assert result.read == 2 and not result.unavailable


def test_without_a_chat_model_nothing_is_read():
    result, _ = run([image(1)], {}, None)

    assert result.unavailable and result.texts == {}
