"""여러 쪽 동시 처리. 파서·Jev 호출은 모두 가짜다."""

import json
import threading
import time
from unittest.mock import patch

import pytest
from test_sampling import JEV_KEY, KEYS, QUESTIONS, Fakes

from parser_router.errors import RouterError
from parser_router.progress import Stopped
from parser_router.reducto import ParsedPage
from parser_router.sampling import SamplePage, collect_samples
from parser_router.server.store import job_cost


@pytest.fixture(autouse=True)
def fake_extract_page():
    with patch("parser_router.sampling.extract_page", lambda pdf, number: str(number).encode()):
        yield


class Gauge:
    """동시에 몇 개가 파서를 부르는지 잰다. `delay`초 동안 붙잡아 겹치게 한다."""

    def __init__(self, delay=0.05, fail_page=None):
        self.lock, self.now, self.peak, self.pages, self.delay, self.fail_page = threading.Lock(), 0, 0, [], delay, fail_page

    def parse(self, name, page_pdf, key, *, on_job, job_id):
        if name == "r-1":
            return ParsedPage("# r-1")  # 쪽 수를 세려고 싼 파서만 잰다
        with self.lock:
            self.now += 1
            self.peak = max(self.peak, self.now)
            self.pages.append(int(page_pdf))
        time.sleep(self.delay)
        with self.lock:
            self.now -= 1
        if int(page_pdf) == self.fail_page:
            raise RouterError("시간 초과")
        return ParsedPage(f"# {name}")


def pages_of(tmp_path, files, per_file):
    pages = []
    for index in range(files):
        pdf = tmp_path / f"d{index}.pdf"
        pdf.write_bytes(b"%PDF-" + bytes([index]))
        pages += [SamplePage(pdf, number) for number in range(index * per_file + 1, (index + 1) * per_file + 1)]
    return pages


def run(tmp_path, pages, gauge, expensive="r-1", **kwargs):
    keys = {**KEYS}
    return collect_samples(pages, "r-1-mini", expensive, QUESTIONS, keys, JEV_KEY, tmp_path / "store",
                           lambda e: True, parse=gauge.parse, ask=Fakes().ask, **kwargs)


@pytest.mark.parametrize(("files", "peak"), [(1, 8), (2, 8), (3, 8)])
def test_동시_처리는_파일당_8쪽_작업당_8쪽까지다(tmp_path, files, peak):
    gauge = Gauge()
    pages = pages_of(tmp_path, files, 12)
    results = run(tmp_path, pages, gauge)
    assert gauge.peak == peak
    assert [result.sample for result in results] == pages  # 끝난 차례와 상관없이 입력 순서


def test_LlamaParse는_작업이_여럿이어도_동시에_5개까지다(tmp_path):
    gauge = Gauge()

    def parse(name, page_pdf, key, **kwargs):
        if name == "r-1-mini":
            return ParsedPage("# mini")
        return gauge.parse(name, page_pdf, key, **kwargs)

    def job(index):
        folder = tmp_path / str(index)
        folder.mkdir()
        collect_samples(pages_of(folder, 1, 4), "r-1-mini", "llamaparse-agentic-plus", QUESTIONS, KEYS, JEV_KEY, folder / "store",
                        lambda e: True, parse=parse, ask=Fakes().ask)

    threads = [threading.Thread(target=job, args=(index,)) for index in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert gauge.peak == 5 and len(gauge.pages) == 12


def test_중단하면_처리_중인_쪽은_저장하고_남은_쪽은_부르지_않는다(tmp_path):
    gauge, events = Gauge(), []
    asked = iter([False, False, False])  # 2~4번째 쪽은 맡기고, 그다음 물음에 중단
    with pytest.raises(Stopped):
        run(tmp_path, pages_of(tmp_path, 1, 12), gauge, on_progress=events.append, should_stop=lambda: next(asked, True))
    called = set(gauge.pages)
    assert {1} <= called <= {1, 2, 3, 4}  # 맡겼지만 스레드를 받기 전이던 쪽은 취소된다
    assert len(list((tmp_path / "store").glob("*.json"))) == len(called)
    assert [e["type"] for e in events][-1] == "stopped" and sum(e["type"] == "page_done" for e in events) == len(called)


def test_한_쪽이_실패해도_처리_중인_쪽은_저장하고_새_쪽은_맡기지_않는다(tmp_path):
    gauge = Gauge(fail_page=2)
    with pytest.raises(RouterError, match="2쪽: 시간 초과"):
        run(tmp_path, pages_of(tmp_path, 1, 20), gauge)
    assert max(gauge.pages) <= 11  # 처음 8쪽과, 실패를 알기 전에 채운 쪽까지
    assert len(list((tmp_path / "store").glob("*.r-1-mini.md"))) == len(set(gauge.pages)) - 1


def test_결과를_적고_작업_파일을_지우기_전에_세도_두_번_세지_않는다(tmp_path):
    record = {"parses": {"llamaparse-agentic-plus": {"cost_usd": 0.0375}}}
    (tmp_path / "f0-abc-p1.json").write_text(json.dumps(record), encoding="utf-8")
    (tmp_path / "f0-abc-p1.llamaparse-agentic-plus.job.json").write_text("{}", encoding="utf-8")
    assert job_cost(tmp_path) == pytest.approx(0.0375)


def test_한_쪽의_두_파서를_동시에_부른다(tmp_path):
    both = threading.Barrier(2, timeout=5)  # 둘이 함께 도착해야 지나간다

    def parse(name, page_pdf, key, **kwargs):
        both.wait()
        return ParsedPage(f"# {name}")

    (result,) = collect_samples(pages_of(tmp_path, 1, 1), "r-1-mini", "r-1", QUESTIONS, KEYS, JEV_KEY, tmp_path / "store",
                                lambda e: True, parse=parse, ask=Fakes().ask)
    assert set(json.loads(result.path.read_text(encoding="utf-8"))["parses"]) == {"r-1-mini", "r-1"}


@pytest.mark.parametrize("failing", ["r-1-mini", "r-1"])
def test_한_파서가_실패해도_다른_파서의_결과는_저장한다(tmp_path, failing):
    other = "r-1" if failing == "r-1-mini" else "r-1-mini"

    def parse(name, page_pdf, key, **kwargs):
        if name == failing:
            raise RouterError("시간 초과")
        time.sleep(0.05)
        return ParsedPage(f"# {name}")

    with pytest.raises(RouterError, match="시간 초과"):
        collect_samples(pages_of(tmp_path, 1, 1), "r-1-mini", "r-1", QUESTIONS, KEYS, JEV_KEY, tmp_path / "store",
                        lambda e: True, parse=parse, ask=Fakes().ask)
    assert len(list((tmp_path / "store").glob(f"*.{other}.md"))) == 1
