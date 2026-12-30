"""`parser-router-eval` 명령줄 인터페이스.

실행(run)은 데이터셋 하나의 페이지 목록 파일 하나다. 실행 이름은 목록 파일 이름(확장자 없음)이고,
결과는 `<out-dir>/runs/<실행 이름>/`에, 실행 목록은 `<out-dir>/runs.json`에 쓴다.
"""

import argparse
import sys
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.eval.collect import (
    collect_charts,
    from_api,
    from_parse_bench,
    from_public,
)
from parser_router.eval.datasets import DOCLAYNET, PARSEBENCH, get_dataset
from parser_router.eval.render import render_pages
from parser_router.eval.report import run_dir, write_report
from parser_router.eval.sampling import next_sample, read_list
from parser_router.eval.score import score_model


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dataset", default=PARSEBENCH.id, help="데이터셋 이름 (기본 parsebench-layout)")
    parser.add_argument("--data-dir", type=Path, help="정답 폴더 (기본은 데이터셋마다 정해진 폴더)")
    parser.add_argument("--samples", type=Path, help="페이지 목록 파일 = 실행 (ParseBench 기본 samples/parsebench-layout-514.txt)")
    parser.add_argument("--cache-dir", type=Path, default=Path("data/cache"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/output/eval"), help="결과 폴더 (runs.json, runs/)")


def _samples(args, dataset) -> Path:
    samples = args.samples or dataset.default_samples
    if samples is None:
        raise RouterError(f"{dataset.id}는 --samples(페이지 목록 파일)가 필요합니다. sample 명령으로 만듭니다.")
    return samples


def _parsebench_overlap() -> set[str]:
    """ParseBench-2 layout에 이미 들어 있는 DocLayNet 쪽(`doclaynet__<page_hash>`)."""
    samples = PARSEBENCH.default_samples
    return {doc for doc in read_list(samples) if doc.startswith("doclaynet__")} if samples and samples.is_file() else set()


def _confirm(assume_yes: bool):
    def ask(message: str) -> bool:
        print(message)
        if assume_yes:
            return True
        try:
            return input("유료 호출을 진행할까요? [y/N] ").strip().lower() == "y"
        except EOFError:
            return False

    return ask


def _run(args) -> int:
    dataset = get_dataset(args.dataset)
    data_dir = args.data_dir or dataset.data_dir
    if args.command == "prepare":
        if dataset.id != DOCLAYNET.id:
            raise RouterError(f"prepare는 {DOCLAYNET.id}만 지원합니다.")
        from parser_router.eval import doclaynet

        raw_dir = Path(dataset.extra["raw_dir"])
        if args.download:
            doclaynet.download(raw_dir)
        overlap = _parsebench_overlap()
        if not overlap:
            raise RouterError("ParseBench 페이지 목록에서 겹치는 DocLayNet 쪽을 찾지 못했습니다(제외 기준이 없음).")
        manifest = doclaynet.prepare(raw_dir, data_dir, overlap)
        print(f"행 {manifest['rows']}, 씀 {manifest['written']}, 제외 {len(manifest['excluded_parsebench_overlap'])}, 글자 정답 없는 쪽 {len(manifest['no_text_pages'])}, 좌표계 어긋난 쪽 {len(manifest['frame_mismatch_pages'])}")
        return 0
    if args.command == "sample":
        exclude = _parsebench_overlap() if dataset.id == DOCLAYNET.id else set()
        print(next_sample(dataset.id, data_dir, args.samples_dir, args.size, exclude))
        return 0
    samples = _samples(args, dataset)
    if args.command == "collect-charts":
        if not dataset.external_api_ok:
            raise RouterError(f"{dataset.id}는 외부 API로 보내도 된다는 확인이 없습니다.")
        from parser_router.cli import load_api_keys

        jev_key, llama_key = load_api_keys("JEV_API_KEY", "LLAMA_CLOUD_API_KEY")
        judged, parsed = collect_charts(data_dir, samples, args.cache_dir, jev_key, llama_key, _confirm(args.yes), args.limit)
        print(f"새로 판정 {judged}쪽, 새로 LlamaParse 파싱 {parsed}쪽")
    elif args.command == "collect":
        if args.from_public:
            count = from_public(args.from_public, args.model, data_dir, samples, args.cache_dir, args.force)
        else:
            if not dataset.external_api_ok:
                raise RouterError(f"{dataset.id}는 외부 API로 보내도 된다는 확인이 없습니다.")
            from parser_router.cli import load_api_key

            if args.direct:
                count = from_api(args.model, data_dir, samples, args.cache_dir, args.limit, api_key=load_api_key())
            else:
                count = from_parse_bench(args.model, data_dir, samples, args.cache_dir, load_api_key(), args.limit, args.parse_bench)
        print(count)
    elif args.command == "score":
        models = [args.model] if args.model else ["r-1-mini", "r-1"]
        for model in models:
            score_model(model, data_dir, samples, args.cache_dir, args.parse_bench)
    elif args.command == "report":
        summary_path, _ = write_report(data_dir, samples, args.cache_dir, args.out_dir, dataset, args.oracle_tolerance)
        print(summary_path)
    else:
        render_pages(data_dir, samples, run_dir(args.out_dir, samples))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parser-router-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="원본을 정답 형식(test.json + PDF)으로 바꾼다. 무료")
    _common(prepare)
    prepare.add_argument("--download", action="store_true", help="원본을 먼저 내려받는다")
    sample = commands.add_parser("sample", help="앞 실험과 겹치지 않는 페이지 목록을 만든다. 무료")
    _common(sample)
    sample.add_argument("--size", type=int, required=True)
    sample.add_argument("--samples-dir", type=Path, default=Path("samples"))
    collect = commands.add_parser("collect", help="결과를 모은다. --from-public 말고는 유료")
    _common(collect)
    collect.add_argument("--model", required=True)
    collect.add_argument("--from-public", type=Path)
    collect.add_argument("--limit", type=int)
    collect.add_argument("--force", action="store_true")
    collect.add_argument("--direct", action="store_true", help="parse-bench 대신 reducto.py로 호출(layout 채점 안 됨)")
    collect.add_argument("--parse-bench", default="parse-bench")
    charts = commands.add_parser("collect-charts", help="그림이 있는 쪽의 차트 판정과 LlamaParse 결과를 모은다. 유료")
    _common(charts)
    charts.add_argument("--limit", type=int, help="그림이 있는 쪽 중 앞에서부터 처리할 쪽 수")
    charts.add_argument("--yes", action="store_true", help="비용 확인 질문 없이 진행")
    score = commands.add_parser("score")
    _common(score)
    score.add_argument("--model")
    score.add_argument("--parse-bench", default="parse-bench")
    report = commands.add_parser("report")
    _common(report)
    report.add_argument("--oracle-tolerance", type=float, default=0)
    render = commands.add_parser("render")
    _common(render)
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except RouterError as error:
        print(error, file=sys.stderr)
        return 2
