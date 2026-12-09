"""`parser-router-eval` 명령줄 인터페이스.

실행(run)은 데이터셋 하나의 페이지 목록 파일 하나다. 실행 이름은 목록 파일 이름(확장자 없음)이고,
결과는 `<out-dir>/runs/<실행 이름>/`에, 실행 목록은 `<out-dir>/runs.json`에 쓴다.
"""

import argparse
import sys
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.eval.collect import from_api, from_public
from parser_router.eval.datasets import PARSEBENCH, get_dataset
from parser_router.eval.render import render_pages
from parser_router.eval.report import run_dir, write_report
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


def _run(args) -> int:
    dataset = get_dataset(args.dataset)
    data_dir = args.data_dir or dataset.data_dir
    samples = _samples(args, dataset)
    if args.command == "collect":
        if args.from_public:
            count = from_public(args.from_public, args.model, data_dir, samples, args.cache_dir, args.force)
        else:
            count = from_api(args.model, data_dir, samples, args.cache_dir, args.limit)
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
    collect = commands.add_parser("collect", help="결과를 모은다. --from-public 말고는 유료")
    _common(collect)
    collect.add_argument("--model", required=True)
    collect.add_argument("--from-public", type=Path)
    collect.add_argument("--limit", type=int)
    collect.add_argument("--force", action="store_true")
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
