"""샘플 쪽을 그림(PNG)으로 만들어 작업 저장 폴더에 `<page_id>.png`로 둔다. 화면의 '원본 쪽'이 이 그림을 쓴다.

파일 이름은 엔진이 저장하는 이름 규칙(`<pdf 이름>-<sha256 앞 8자>-p<쪽>`, `sampling.collect_samples`와 같다)을 따른다.
엔진은 그림을 저장하지 않으므로 서버가 엔진을 부르기 전에 쪽마다 한 번 만든다. 이미 있으면 건너뛴다(이어하기).
"""

import hashlib
import io
import threading
from collections.abc import Sequence
from pathlib import Path

from parser_router.sampling import SamplePage
from parser_router.server.config import IMAGE_MAX_EDGE_PX
from parser_router.server.logs import logger

# pdfium은 여러 스레드가 동시에 쓰면 안전하지 않다. 작업이 동시에 둘 돌 수 있어 그리는 구간을 잠근다.
_PDFIUM_LOCK = threading.Lock()


def base_path(store_dir: Path, sample: SamplePage, digests: dict[Path, str] | None = None) -> Path:
    digests = digests if digests is not None else {}
    digest = digests.setdefault(sample.pdf, hashlib.sha256(sample.pdf.read_bytes()).hexdigest()[:8])
    return store_dir / f"{sample.pdf.stem}-{digest}-p{sample.page}"


def _render_png(document, page_number: int) -> bytes:
    page = document[page_number - 1]
    width, height = page.get_size()
    bitmap = page.render(scale=IMAGE_MAX_EDGE_PX / max(width, height))  # 긴 변이 IMAGE_MAX_EDGE_PX가 된다
    buffer = io.BytesIO()
    bitmap.to_pil().save(buffer, format="PNG")
    return buffer.getvalue()


def render_page_images(samples: Sequence[SamplePage], store_dir: Path) -> None:
    """없는 그림만 만든다. 쪽 하나가 안 그려지면(암호화·손상) 그 쪽만 건너뛰고 쪽 번호만 로그에 남긴다."""
    import pypdfium2 as pdfium

    store_dir.mkdir(parents=True, exist_ok=True)
    digests: dict[Path, str] = {}
    documents: dict[Path, object] = {}
    try:
        for sample in samples:
            path = base_path(store_dir, sample, digests).with_suffix(".png")
            if path.is_file():
                continue
            try:
                with _PDFIUM_LOCK:
                    if sample.pdf not in documents:
                        documents[sample.pdf] = pdfium.PdfDocument(sample.pdf)
                    data = _render_png(documents[sample.pdf], sample.page)
                temp = path.with_name(path.name + ".tmp")  # 다 쓴 뒤에 이름을 바꿔, 읽는 쪽이 반쯤 쓴 파일을 보지 않게 한다
                temp.write_bytes(data)
                temp.replace(path)
            except Exception:  # noqa: BLE001 - 손상 PDF에서 pdfium은 여러 종류의 예외를 던진다. 원인 글에 파일 이름이 있을 수 있어 쪽 번호만 남긴다
                logger.warning("쪽 그림 만들기 건너뜀: 쪽 %d", sample.page)
    finally:
        for document in documents.values():
            with _PDFIUM_LOCK:
                document.close()
