"""PDF에서 한 페이지만 로컬에서 잘라낸다. 필요 없는 페이지는 밖으로 보내지 않는다."""

import io
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, NameObject

from parser_router.errors import RouterError


def _drop_links(page) -> None:
    """링크 주석은 대상 페이지까지 끌고 올 수 있어 뺀다. 양식 등 다른 주석은 남긴다."""
    if "/Annots" not in page:
        return
    kept = [a for a in page["/Annots"] if a.get_object().get("/Subtype") != "/Link"]
    page[NameObject("/Annots")] = ArrayObject(kept)


def extract_page(pdf: Path, page: int) -> bytes:
    """`page`(1부터)만 담은 PDF 바이트를 돌려준다. 1쪽 문서는 원본 그대로 돌려준다."""
    try:
        data = pdf.read_bytes()
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise RouterError(f"암호가 걸린 PDF입니다: {pdf}")
        total = len(reader.pages)
        if not 1 <= page <= total:
            raise RouterError(f"{page}쪽이 없습니다(전체 {total}쪽): {pdf}")
        if total == 1:
            return data
        source = reader.pages[page - 1]
        _drop_links(source)
        writer = PdfWriter()
        writer.add_page(source)
        buffer = io.BytesIO()
        writer.write(buffer)
        return buffer.getvalue()
    except RouterError:
        raise
    except Exception as error:  # 깨진 PDF에서 pypdf는 여러 종류의 예외를 던진다
        raise RouterError(f"PDF를 읽을 수 없습니다: {pdf} ({error})") from error
