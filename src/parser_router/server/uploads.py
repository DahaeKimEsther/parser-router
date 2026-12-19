"""올린 PDF 보관. 디스크에 `uploads/<upload_id>/`로 두고, 사용자 파일 이름은 `meta.json`에만 적는다.

PDF는 `f0.pdf`, `f1.pdf`처럼 이름 없이 저장한다. 엔진이 저장 파일 이름에 PDF 이름(stem)을 쓰므로, 사용자 파일 이름이
쪽 번호(page_id)와 주소, 로그에 퍼지지 않고 경로 조작도 막는다.
"""

import io
import json
import re
import secrets
import shutil
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from parser_router.server.errors import bad_request, not_found

UPLOAD_ID = re.compile(r"^u_[0-9a-f]{32}$")  # 경로 조작 값(`u_../..` 등)을 막는다


@dataclass(frozen=True)
class StoredFile:
    name: str  # 사용자가 올린 이름
    pages: int
    path: Path


def count_pages(data: bytes) -> int:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError
        count = len(reader.pages)
    except Exception as error:  # 깨진 PDF에서 pypdf는 여러 종류의 예외를 던진다
        raise bad_request("PDF가 아니거나 읽을 수 없는 파일입니다.") from error
    if count < 1:
        raise bad_request("쪽이 없는 PDF입니다.")
    return count


class UploadStore:
    def __init__(self, data_dir: Path):
        self._dir = data_dir / "uploads"

    def save(self, files: list[tuple[str, bytes]]) -> tuple[str, list[StoredFile]]:
        """(이름, 내용) 목록을 저장한다. 같은 이름이 둘이면 400. 쪽 수 검사는 호출 전에 끝나 있어야 한다."""
        names = [name for name, _ in files]
        if len(set(names)) != len(names):
            raise bad_request("같은 이름의 파일이 둘 이상 있습니다.")
        meta = [{"name": name, "pages": count_pages(data)} for name, data in files]  # 검사를 먼저 끝낸다
        upload_id = "u_" + secrets.token_hex(16)  # 128비트
        folder = self._dir / upload_id
        folder.mkdir(parents=True)
        try:
            for index, (_, data) in enumerate(files):
                (folder / f"f{index}.pdf").write_bytes(data)
            (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        except BaseException:  # 쓰다 실패하면 반쯤 쓴 폴더를 남기지 않는다
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return upload_id, self.files(upload_id)

    def files(self, upload_id: str) -> list[StoredFile]:
        if not UPLOAD_ID.fullmatch(upload_id):
            raise not_found("업로드")
        folder = self._dir / upload_id
        meta_path = folder / "meta.json"
        if not meta_path.is_file():
            raise not_found("업로드")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return [StoredFile(item["name"], item["pages"], folder / f"f{index}.pdf") for index, item in enumerate(meta)]

    def delete(self, upload_id: str) -> None:
        self.files(upload_id)  # 없으면 404
        shutil.rmtree(self._dir / upload_id, ignore_errors=True)
