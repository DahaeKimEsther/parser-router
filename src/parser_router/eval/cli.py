"""`parser-router-eval` 명령줄 인터페이스."""

import argparse
from pathlib import Path

from parser_router.eval.collect import from_api, from_public
from parser_router.eval.render import render_pages
from parser_router.eval.report import write_report
from parser_router.eval.score import score_model

DEFAULT_DATA = Path("../parser-assess/data/parsebench-2/data_parsebench-2/layout")


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--samples", type=Path, default=Path("samples/parsebench-layout.txt"))
    parser.add_argument("--cache-dir", type=Path, default=Path("data/cache"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/output/eval"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parser-router-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect")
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
    if args.command == "collect":
        if args.from_public:
            count = from_public(args.from_public, args.model, args.data_dir, args.samples, args.cache_dir, args.force)
        else:
            count = from_api(args.model, args.data_dir, args.samples, args.cache_dir, args.limit)
        print(count)
    elif args.command == "score":
        models = [args.model] if args.model else ["r-1-mini", "r-1"]
        for model in models:
            score_model(model, args.data_dir, args.samples, args.cache_dir, args.parse_bench)
    elif args.command == "report":
        write_report(args.data_dir, args.samples, args.cache_dir, args.out_dir, oracle_tolerance=args.oracle_tolerance)
    else:
        render_pages(args.data_dir, args.samples, args.out_dir)
    return 0
