"""질문 후보를 Jev에 보내 확률(noul)을 모은다. 유료 호출이라 `--run`을 줄 때만 보낸다.

--run 없이 실행하면 보낼 요청 수와 예상 비용만 보여 준다(무료).
저장본(results/jev/<mode>/<model>/<문서>.json)이 있고 질문 내용이 같으면 다시 보내지 않는다.
요청 형식: docs.typesafe.ai/api/system-one, /images (이미지는 assets에 base64, 헤더 필요).
"""

import argparse
import base64
import io
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime

import common
from questions import QUESTIONS

from parser_router.cli import load_api_keys
from parser_router.jev import MAX_TEXT_CHARS, MODEL, URL
from parser_router.pricing import jev_cost

MODES = ("text", "text+image")
MAX_SIDE = 1568
IMAGE_WIDTH = 1000  # render.py와 같은 가로 픽셀. 문서가 허용하는 280~1568, 총 픽셀 상한 안이다.
# 이미지 한 장의 토큰 수는 문서에 없다. 아래 값은 실측(2026-12-16, 질문 6개·쪽 5곳이 요청당 5,157~6,073 토큰)에
# 맞춘 거친 값이며 dry-run 예상에만 쓴다.
ASSUMED_IMAGE_TOKENS = 4000
CHARS_PER_TOKEN = 3  # 영문·숫자 표 글의 거친 가정. 실제 값은 첫 실행의 usage.input_tokens로 확인한다.


def cache_path(mode: str, model: str, doc: str):
    return common.JEV_DIR / mode.replace("+", "-") / model / f"{doc}.json"


def load_saved(mode: str, model: str, doc: str) -> dict:
    path = cache_path(mode, model, doc)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def missing_questions(saved: dict) -> list:
    """저장본에 없거나 질문 내용이 바뀐 질문."""
    answers = saved.get("answers", {})
    return [q for q in QUESTIONS if answers.get(q.id, {}).get("digest") != q.digest()]


def render_page_png(doc: str) -> bytes:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(common.PDF_DIR / f"{doc}.pdf")
    page = document[0]
    width, height = page.get_size()
    # 가로 1000px로 맞추되, 세로가 1568px(문서의 한도)을 넘는 긴 쪽은 세로에 맞춘다(2026-12-16 HTTP 400으로 확인).
    image = page.render(scale=min(IMAGE_WIDTH / width, MAX_SIDE / height)).to_pil()
    document.close()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def build_payload(markdown: str, questions: list, image_png: bytes | None) -> dict:
    state = {"page_text": markdown[:MAX_TEXT_CHARS]}
    payload = {"model": MODEL, "state": state, "questions": {q.id: q.payload() for q in questions}}
    if image_png is not None:
        state["page_image"] = "page-image"
        payload["assets"] = {
            "page-image": {"type": "image", "format": "png", "data_base64": base64.b64encode(image_png).decode()}
        }
    return payload


def send(payload: dict, api_key: str, with_image: bool) -> dict:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if with_image:
        headers["TypeSafe-Danger-Zone-Images"] = "true"
    request = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Jev 요청 실패(HTTP {error.code}): {error.read().decode('utf-8', 'replace')[:500]}") from error


def estimate_tokens(markdown: str, with_image: bool, question_count: int) -> int:
    """입력 토큰 거친 예상. 실측에서 쪽 글·이미지는 질문 수와 무관하게 요청당 한 번만 세어졌다."""
    state = min(len(markdown), MAX_TEXT_CHARS) // CHARS_PER_TOKEN + (ASSUMED_IMAGE_TOKENS if with_image else 0)
    return state + 150 * question_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pages", type=int, default=20, help="대상 쪽 수 (기본 20)")
    parser.add_argument("--set", choices=("dev", "holdout"), help="쪽 수 대신 목록 전체를 대상으로 한다(dev 260, holdout 254)")
    parser.add_argument("--limit", type=int, help="앞에서 몇 쪽만(--set과 함께)")
    parser.add_argument("--mode", choices=(*MODES, "all"), default="text")
    parser.add_argument("--models", nargs="+", choices=common.MODELS, default=list(common.MODELS))
    parser.add_argument("--run", action="store_true", help="실제로 Jev를 호출한다(유료). 없으면 예상만 보여 준다.")
    args = parser.parse_args()

    modes = MODES if args.mode == "all" else (args.mode,)
    docs = common.read_list(args.set)[: args.limit] if args.set else common.select_docs(args.pages)
    markdown = {model: common.markdown_by_doc(model) for model in args.models}
    jobs = []  # (mode, model, doc, 보낼 질문)
    for mode in modes:
        for model in args.models:
            for doc in docs:
                todo = missing_questions(load_saved(mode, model, doc))
                if todo:
                    jobs.append((mode, model, doc, todo))
    tokens = sum(estimate_tokens(markdown[model][doc], mode == "text+image", len(todo)) for mode, model, doc, todo in jobs)
    print(f"대상 {len(docs)}쪽, 보낼 요청 {len(jobs)}건, 예상 입력 {tokens:,} 토큰 ≈ ${jev_cost(tokens):.4f} (거친 가정)")
    if not args.run:
        print("--run 없이 끝냅니다. 보내지 않았습니다.")
        return
    if not jobs:
        print("보낼 것이 없습니다(저장본이 모두 있음).")
        return

    (api_key,) = load_api_keys("JEV_API_KEY")
    spent = 0.0
    for number, (mode, model, doc, todo) in enumerate(jobs, 1):
        image = render_page_png(doc) if mode == "text+image" else None
        body = send(build_payload(markdown[model][doc], todo, image), api_key, image is not None)
        cost = jev_cost(body["usage"]["input_tokens"])
        spent += cost
        saved = load_saved(mode, model, doc)
        answers = saved.get("answers", {})
        for question in todo:
            answers[question.id] = {"probability": float(body["answers"][question.id]["noul"]), "digest": question.digest()}
        record = {
            "doc": doc, "model": model, "mode": mode, "answers": answers,
            "input_tokens": saved.get("input_tokens", 0) + body["usage"]["input_tokens"],
            "cost_usd": saved.get("cost_usd", 0.0) + cost,
            "saved_at": datetime.now().astimezone().isoformat(),
        }
        path = cache_path(mode, model, doc)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[{number}/{len(jobs)}] {mode} {model} {doc} 입력 {body['usage']['input_tokens']:,} 토큰 ${cost:.6f}", file=sys.stderr)
    print(f"끝. 이번 비용 ${spent:.6f}")


if __name__ == "__main__":
    main()
