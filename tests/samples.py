"""parser-assess에 받아 둔 ParseBench-2 layout의 실제 1쪽 PDF를 시험 입력으로 쓴다."""

from pathlib import Path

import pytest
from pypdf import PdfWriter

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "parser-assess/data/parsebench-2/data_parsebench-2/layout"


def samples(count: int) -> list[Path]:
    found = sorted(SAMPLE_DIR.glob("*.pdf"))[:count]
    if len(found) < count:
        pytest.skip(f"시험용 PDF가 없습니다: {SAMPLE_DIR}")
    return found


def merge(target: Path, sources: list[Path]) -> Path:
    """실제 1쪽 PDF들을 이어 붙여 여러 쪽 PDF를 만든다."""
    writer = PdfWriter()
    for source in sources:
        writer.append(source)
    writer.write(target)
    return target
