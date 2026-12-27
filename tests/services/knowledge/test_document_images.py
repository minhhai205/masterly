"""Finding the images of a document: figures, scanned pages, image files."""

from __future__ import annotations

import asyncio
import io
import zipfile

from PIL import Image, ImageDraw
import pypdfium2 as pdfium

from masterly.utils.document_images import MIN_SIDE, extract_images, read_images


def picture(width: int, height: int, color: str = "yellow", fmt: str = "JPEG") -> bytes:
    image = Image.new("RGB", (width, height), color)
    ImageDraw.Draw(image).rectangle((5, 5, width - 5, height - 5), outline="black", width=4)
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def pdf_with(pictures: list[bytes | None]) -> bytes:
    """One page per entry: a JPEG drawn on it, or nothing."""
    document = pdfium.PdfDocument.new()
    for data in pictures:
        page = document.new_page(612, 792)
        if data is not None:
            width, height = Image.open(io.BytesIO(data)).size
            image = pdfium.PdfImage.new(document)
            image.load_jpeg(io.BytesIO(data))
            image.set_matrix(pdfium.PdfMatrix().scale(width, height).translate(50, 300))
            page.insert_obj(image)
            page.gen_content()
        page.close()
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def test_a_pdf_gives_its_figures_once_each_and_skips_icons():
    figure = picture(400, 300)
    data = pdf_with([figure, picture(MIN_SIDE - 20, MIN_SIDE - 20, "red"), figure, None])

    found = extract_images(data, "pdf", [])

    assert [(image.kind, image.page, image.mime) for image in found.images] == [
        ("figure", 1, "image/jpeg")
    ]


def test_a_page_with_no_text_is_drawn_whole_as_a_scan():
    data = pdf_with([picture(400, 300), picture(500, 700, "white"), None])

    found = extract_images(data, "pdf", [2, 3])

    # Page 3 has no image: a blank page, not a scan.
    assert [(image.kind, image.page) for image in found.images] == [("figure", 1), ("scan", 2)]
    scan = Image.open(io.BytesIO(found.images[1].data))
    assert max(scan.size) > 1000


def test_scanned_pages_past_the_limit_are_counted(monkeypatch):
    from masterly.utils import document_images

    monkeypatch.setattr(document_images, "MAX_SCAN_PAGES", 2)
    data = pdf_with([picture(300, 400, "white")] * 4)

    found = extract_images(data, "pdf", [1, 2, 3, 4])

    assert [image.page for image in found.images] == [1, 2]
    assert found.scans_left == 2


def _package(files: dict[str, bytes | str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as package:
        for name, content in files.items():
            package.writestr(name, content)
    return out.getvalue()


def _rels(targets: dict[str, str]) -> str:
    items = "".join(
        f'<Relationship Id="{rid}" Type="http://x/image" Target="{target}"/>'
        for rid, target in targets.items()
    )
    return f'<?xml version="1.0"?><Relationships xmlns="r">{items}</Relationships>'


def test_word_figures_come_in_reading_order():
    body = '<w:document><a:blip r:embed="rId9"/><a:blip r:embed="rId2"/></w:document>'
    data = _package(
        {
            "word/document.xml": body,
            "word/_rels/document.xml.rels": _rels({"rId2": "media/b.png", "rId9": "media/a.jpeg"}),
            "word/media/a.jpeg": picture(300, 200, "blue"),
            "word/media/b.png": picture(300, 200, "green", "PNG"),
            "word/media/unused.png": picture(300, 200, "red", "PNG"),
        }
    )

    found = extract_images(data, "docx", [])

    colors = [Image.open(io.BytesIO(image.data)).getpixel((150, 100)) for image in found.images]
    assert [image.page for image in found.images] == [None, None]
    assert colors[0][2] > 200 and colors[1][1] > 100  # blue, then green


def test_a_word_figure_knows_the_paragraph_before_it():
    body = (
        "<w:document><w:p><w:r><w:t>Cây nhị </w:t></w:r><w:r><w:t>phân &amp; đống</w:t></w:r></w:p>"
        '<w:p><a:blip r:embed="rId1"/></w:p></w:document>'
    )
    data = _package(
        {
            "word/document.xml": body,
            "word/_rels/document.xml.rels": _rels({"rId1": "media/a.png"}),
            "word/media/a.png": picture(300, 200, "blue", "PNG"),
        }
    )

    assert [image.after for image in extract_images(data, "docx", []).images] == ["Cây nhị phân & đống"]


def test_powerpoint_figures_keep_their_slide():
    slide = '<p:sld><a:blip r:embed="rId1"/></p:sld>'
    data = _package(
        {
            "ppt/slides/slide1.xml": "<p:sld/>",
            "ppt/slides/slide2.xml": slide,
            "ppt/slides/_rels/slide2.xml.rels": _rels({"rId1": "../media/image1.png"}),
            "ppt/media/image1.png": picture(400, 300, "orange", "PNG"),
        }
    )

    found = extract_images(data, "pptx", [])

    assert [(image.kind, image.page) for image in found.images] == [("figure", 2)]


def test_an_image_file_is_shrunk_and_kept_even_when_small():
    big = extract_images(picture(4000, 3000), "jpg", [])
    small = extract_images(picture(60, 40, fmt="PNG"), "png", [])

    assert Image.open(io.BytesIO(big.images[0].data)).size == (1568, 1176)
    assert [image.kind for image in small.images] == ["file"]


def test_a_damaged_file_gives_no_images():
    assert extract_images(b"%PDF-1.4 broken", "pdf", []).images == []
    assert extract_images(b"not an image", "png", []).images == []
    assert extract_images(b"PK not a zip", "docx", []).images == []


def test_reading_images_runs_in_its_own_process():
    data = pdf_with([picture(400, 300), picture(500, 700, "white")])

    found = asyncio.run(read_images(data, "pdf", scan_pages=[2], seconds=60))

    assert [(image.kind, image.page) for image in found.images] == [("figure", 1), ("scan", 2)]
    assert found.images[0].data == extract_images(data, "pdf", [2]).images[0].data
