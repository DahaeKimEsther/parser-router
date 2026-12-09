"""평가 데이터셋 목록.

데이터셋마다 정답 폴더(`<doc>.pdf`, `<doc>.test.json`)와 출처를 적는다.
실행(run)은 데이터셋 하나의 페이지 목록 파일 하나이고, 실행 이름은 그 파일 이름(확장자 없음)이다.
"""

from dataclasses import dataclass, field
from pathlib import Path

from parser_router.errors import RouterError


@dataclass(frozen=True)
class Dataset:
    id: str
    label: str
    data_dir: Path
    source: dict[str, str | None]
    gt_note: str
    default_samples: Path | None = None
    # 외부 유료 API(Reducto)로 페이지를 보내도 되는지. 사용자가 확인한 데이터셋만 True.
    external_api_ok: bool = False
    extra: dict[str, str] = field(default_factory=dict)


PARSEBENCH = Dataset(
    id="parsebench-layout",
    label="ParseBench-2 layout",
    data_dir=Path("../parser-assess/data/parsebench-2/data_parsebench-2/layout"),
    source={"name": "llamaindex/ParseBench-2 (layout)", "revision": None, "split": None},
    gt_note="ParseBench-2 정답(test.json) 그대로",
    default_samples=Path("samples/parsebench-layout-514.txt"),
    external_api_ok=True,
)

DOCLAYNET_REVISION = "0daf93102e2efce76c3e11a274a5e0d0969391d3"

DOCLAYNET = Dataset(
    id="doclaynet-test",
    label="DocLayNet test",
    data_dir=Path("data/datasets/doclaynet-test/layout"),
    source={"name": "docling-project/DocLayNet-v1.2", "revision": DOCLAYNET_REVISION, "split": "test"},
    gt_note="DocLayNet 영역 상자 + PDF 글자 조각(pdf_cells)으로 만든 정답. 단어·줄 규칙 없음. ParseBench-2와 겹치는 47쪽 제외",
    external_api_ok=True,
    extra={"raw_dir": "data/raw/doclaynet-v1.2"},
)

DATASETS = {dataset.id: dataset for dataset in (PARSEBENCH, DOCLAYNET)}


def get_dataset(name: str) -> Dataset:
    try:
        return DATASETS[name]
    except KeyError as error:
        raise RouterError(f"모르는 데이터셋입니다: {name} (가능: {', '.join(DATASETS)})") from error


def run_id(samples: Path) -> str:
    """실행 이름은 페이지 목록 파일 이름이다(예: doclaynet-test-100)."""
    return samples.stem
