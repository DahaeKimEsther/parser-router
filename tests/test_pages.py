import io

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link

from parser_router.errors import RouterError
from parser_router.pages import extract_page
from samples import merge, samples


def text_of(source) -> str:
    return PdfReader(source).pages[0].extract_text()


def test_extracts_only_the_requested_page(tmp_path):
    sources = samples(3)
    assert len({text_of(s) for s in sources}) == 3
    merged = merge(tmp_path / "three.pdf", sources)

    reader = PdfReader(io.BytesIO(extract_page(merged, 2)))

    assert len(reader.pages) == 1
    assert reader.pages[0].extract_text() == text_of(sources[1])


def test_link_to_another_page_does_not_carry_it_along(tmp_path):
    sources = samples(2)
    writer = PdfWriter(clone_from=merge(tmp_path / "two.pdf", sources))
    writer.add_annotation(0, Link(rect=(0, 0, 100, 100), target_page_index=1))
    linked = tmp_path / "linked.pdf"
    writer.write(linked)

    reader = PdfReader(io.BytesIO(extract_page(linked, 1)))

    page_objects = 0
    for number in range(1, reader.trailer["/Size"]):
        obj = reader.get_object(number)
        if isinstance(obj, dict) and obj.get("/Type") == "/Page":
            page_objects += 1
    assert page_objects == 1
    annotations = reader.pages[0].get("/Annots") or []
    assert all(a.get_object().get("/Subtype") != "/Link" for a in annotations)


def test_single_page_document_is_sent_unchanged():
    (source,) = samples(1)
    assert extract_page(source, 1) == source.read_bytes()


@pytest.mark.parametrize("page", [0, 2])
def test_page_out_of_range_fails(page):
    (source,) = samples(1)
    with pytest.raises(RouterError, match="전체 1쪽"):
        extract_page(source, page)


def test_broken_pdf_fails(tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.7\nnot a pdf")
    with pytest.raises(RouterError):
        extract_page(broken, 1)


def test_encrypted_pdf_fails(tmp_path):
    (source,) = samples(1)
    writer = PdfWriter(clone_from=source)
    writer.encrypt("secret", algorithm="RC4-128")
    locked = tmp_path / "locked.pdf"
    writer.write(locked)
    with pytest.raises(RouterError, match="암호"):
        extract_page(locked, 1)
