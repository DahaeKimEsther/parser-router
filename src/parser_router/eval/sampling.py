"""겹치지 않는 페이지 표본 목록을 만든다.

데이터셋의 쪽을 고정 시드로 한 번 섞어 순서를 정하고, 실험마다 앞 실험에서 쓰지 않은 쪽을
그 순서대로 잘라 쓴다(첫 100쪽은 1~100번째, 다음 300쪽은 101~400번째).
그래서 실험을 늘릴 때 저장본 재사용은 없고 새 쪽은 모두 과금된다.
"""

import random
import re
from pathlib import Path

from parser_router.errors import RouterError

SEED = 20261209


def dataset_docs(data_dir: Path) -> list[str]:
    """정답과 PDF가 모두 있는 쪽 이름(정렬)."""
    return sorted(path.name.removesuffix(".test.json") for path in data_dir.glob("*.test.json") if path.with_name(path.name.removesuffix(".test.json") + ".pdf").is_file())


def shuffled_order(docs: list[str], seed: int = SEED) -> list[str]:
    order = sorted(docs)
    random.Random(seed).shuffle(order)
    return order


def sample_files(samples_dir: Path, dataset_id: str) -> list[Path]:
    """이 데이터셋의 실험 목록 파일(`<dataset_id>-<쪽수>[-<번호>].txt`)."""
    pattern = re.compile(rf"^{re.escape(dataset_id)}-\d+(-\d+)?\.txt$")
    return sorted(path for path in samples_dir.glob(f"{dataset_id}-*.txt") if pattern.match(path.name))


def read_list(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def next_sample(dataset_id: str, data_dir: Path, samples_dir: Path, size: int, exclude: set[str] | None = None, seed: int = SEED) -> Path:
    """앞 실험에서 쓰지 않은 쪽을 섞인 순서대로 `size`개 골라 새 목록 파일로 쓴다."""
    if size <= 0:
        raise RouterError("표본 크기는 1 이상이어야 합니다.")
    used = {doc for path in sample_files(samples_dir, dataset_id) for doc in read_list(path)}
    order = [doc for doc in shuffled_order(dataset_docs(data_dir), seed) if doc not in (exclude or set())]
    remaining = [doc for doc in order if doc not in used]
    if len(remaining) < size:
        raise RouterError(f"남은 쪽이 {len(remaining)}개라 {size}쪽 표본을 만들 수 없습니다.")
    chosen = remaining[:size]
    base = f"{dataset_id}-{size}"
    path = samples_dir / f"{base}.txt"
    number = 2
    while path.exists():
        path = samples_dir / f"{base}-{number}.txt"
        number += 1
    samples_dir.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sorted(chosen)) + "\n", encoding="utf-8")
    return path
