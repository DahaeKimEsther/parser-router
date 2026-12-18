"""dev의 mini 출력 글을 Jev에 보내 표 질문의 확률을 모은다. 유료 호출이라 `--run`을 줄 때만 보낸다.

기본은 글만 보낸다. `--image`를 주면 글에 쪽 이미지를 더해 보낸다(PDF가 data/datasets/parsebench-2-tables/pdf/에 있어야 한다).
질문은 experiment1(`2026-12-16-jev-table-structure/questions.py`)을 그대로 쓰되, 표 부문 쪽은 거의 모두 표라 `has_table`은 뺀다.
저장본(results/jev/ 또는 results/jev-image/<쪽 id의 /를 __로>.json)이 있고 질문 내용(digest)이 같으면 다시 보내지 않는다.
사용: uv run python experiments/2026-12-16-table-score/collect_jev.py --pages 100 [--image] [--run]
"""

import argparse
import base64
import importlib.util
import io
import json
import random
import sys
import urllib.error
import urllib.request
from datetime import datetime

import common

from parser_router.cli import load_api_keys
from parser_router.jev import MAX_TEXT_CHARS, MODEL, URL
from parser_router.pricing import jev_cost

JEV_DIR = common.HERE / "results" / "jev"
IMAGE_DIR = common.HERE / "results" / "jev-image"
PDF_DIR = common.DATA / "pdf"  # 쪽 id의 /를 __로 바꾼 이름
EXPERIMENT1 = (
    common.REPO / "experiments" / "2026-12-16-jev-table-structure" / "questions.py"
)
CHARS_PER_TOKEN = 3  # 거친 가정. 실제 값은 첫 실행의 usage.input_tokens로 확인한다.
IMAGE_TOKENS = 4000  # experiment1의 실측에 맞춘 거친 값(예상에만 쓴다)
IMAGE_WIDTH = 1000  # experiment1과 같다
MAX_SIDE = 1568  # 문서가 허용하는 긴 변의 한도


def load_questions() -> list:
    spec = importlib.util.spec_from_file_location("experiment1_questions", EXPERIMENT1)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass가 모듈을 찾는다
    spec.loader.exec_module(module)
    return [q for q in module.QUESTIONS if q.id != "has_table"]


def cache_path(page: str, image: bool):
    return (IMAGE_DIR if image else JEV_DIR) / f"{page.replace('/', '__')}.json"


def load_saved(page: str, image: bool) -> dict:
    path = cache_path(page, image)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def render_page_png(page: str) -> bytes:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(PDF_DIR / f"{page.replace('/', '__')}.pdf")
    width, height = document[0].get_size()
    image = (
        document[0].render(scale=min(IMAGE_WIDTH / width, MAX_SIDE / height)).to_pil()
    )
    document.close()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def send(payload: dict, api_key: str, image: bool) -> dict:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if image:
        headers["TypeSafe-Danger-Zone-Images"] = "true"
    request = urllib.request.Request(
        URL, data=json.dumps(payload).encode(), headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise SystemExit(
            f"Jev 요청 실패(HTTP {error.code}): {error.read().decode('utf-8', 'replace')[:500]}"
        ) from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=100,
        help="dev에서 무작위(시드 0)로 고른 쪽 수. 앞 N쪽은 항상 같다",
    )
    parser.add_argument(
        "--image", action="store_true", help="글에 쪽 이미지를 더해 보낸다"
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="실제로 Jev를 호출한다(유료). 없으면 예상만 보여 준다.",
    )
    args = parser.parse_args()

    questions = load_questions()
    dev = common.read_list("dev")
    pages = random.Random(0).sample(dev, len(dev))[: args.pages]
    markdown = common.read_outputs("reducto_r1_mini")
    jobs = []
    for page in pages:
        answers = load_saved(page, args.image).get("answers", {})
        todo = [
            q for q in questions if answers.get(q.id, {}).get("digest") != q.digest()
        ]
        if todo:
            jobs.append((page, todo))
    tokens = sum(
        min(len(markdown[p]), MAX_TEXT_CHARS) // CHARS_PER_TOKEN
        + 150 * len(todo)
        + (IMAGE_TOKENS if args.image else 0)
        for p, todo in jobs
    )
    print(
        f"대상 {len(pages)}쪽, 보낼 요청 {len(jobs)}건, 질문 {len(questions)}개, "
        f"예상 입력 {tokens:,} 토큰 ≈ ${jev_cost(tokens):.4f}"
    )
    if not args.run or not jobs:
        print("보내지 않았습니다." if not args.run else "보낼 것이 없습니다.")
        sys.exit(0)

    (api_key,) = load_api_keys("JEV_API_KEY")
    spent = 0.0
    for number, (page, todo) in enumerate(jobs, 1):
        state = {"page_text": markdown[page][:MAX_TEXT_CHARS]}
        payload = {
            "model": MODEL,
            "state": state,
            "questions": {q.id: q.payload() for q in todo},
        }
        if args.image:
            state["page_image"] = "page-image"
            png = base64.b64encode(render_page_png(page)).decode()
            payload["assets"] = {
                "page-image": {"type": "image", "format": "png", "data_base64": png}
            }
        body = send(payload, api_key, args.image)
        cost = jev_cost(body["usage"]["input_tokens"])
        spent += cost
        saved = load_saved(page, args.image)
        answers = saved.get("answers", {})
        for q in todo:
            answers[q.id] = {
                "probability": float(body["answers"][q.id]["noul"]),
                "digest": q.digest(),
            }
        record = {
            "page": page,
            "answers": answers,
            "input_tokens": saved.get("input_tokens", 0)
            + body["usage"]["input_tokens"],
            "cost_usd": saved.get("cost_usd", 0.0) + cost,
            "saved_at": datetime.now().astimezone().isoformat(),
        }
        path = cache_path(page, args.image)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"[{number}/{len(jobs)}] {page} 입력 {body['usage']['input_tokens']:,} 토큰 ${cost:.6f}",
            file=sys.stderr,
        )
    print(f"끝. 이번 비용 ${spent:.6f}")
