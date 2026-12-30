"""서버(`src/parser_router/server/app.py`)의 요청 명세를 단일 HTML로 만든다. 명세 원본은 이 파일이다(.md 명세는 없다)."""

import html

from pathlib import Path

# 사용: uv run python scripts/make_api_spec.py  → docs/web/2026-12-19-backend-api-spec.html 을 다시 만든다
OUT = str(Path(__file__).resolve().parent.parent / "docs" / "web" / "2026-12-19-backend-api-spec.html")


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def code(text: str, lang: str = "json") -> str:
    return (
        '<div class="code"><button class="copy" onclick="copyCode(this)" aria-label="복사">복사</button>'
        f'<pre><code>{esc(text.strip())}</code></pre></div>'
    )


def badge(kind: str) -> str:
    return {"confirmed": '<span class="tag tag-ok">확정</span>', "proposed": '<span class="tag tag-prop">제안</span>',
            "missing": '<span class="tag tag-warn">엔진에 없음</span>'}[kind]


def table(head: list[str], rows: list[list[str]], cls: str = "") -> str:
    out = [f'<div class="table-wrap"><table class="{cls}"><thead><tr>' + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"]
    for row in rows:
        out.append('<tr class="searchable">' + "".join(f"<td>{c}</td>" for c in row) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def endpoint(num: int, method: str, path: str, title: str, body: str, anchor: str) -> str:
    return (
        f'<details class="endpoint card searchable" data-method="{method}" id="{anchor}" open>'
        f'<summary><span class="num">{num}</span><span class="method m-{method}">{method}</span>'
        f'<code class="path">{esc(path)}</code><span class="etitle">{title}</span></summary>'
        f'<div class="ebody">{body}</div></details>'
    )


def callout(kind: str, title: str, text: str) -> str:
    return f'<div class="callout c-{kind}"><strong>{title}</strong><div>{text}</div></div>'


# ---------------------------------------------------------------- 내용

hero = """
<header class="hero animate" id="top">
  <div class="hero-tags"><span class="tag tag-ok">구현됨</span><span class="tag">2026-12-19 · 2026-12-26 갱신</span><span class="tag">FastAPI</span></div>
  <h1>백엔드 API 명세</h1>
  <p class="lead">샘플 쪽을 올리고, 파서 2개와 허용 오차를 정하면 Jev 규칙을 찾아 주는 서버의 요청 목록입니다.
  지금 서버 코드(<code>src/parser_router/server/app.py</code>)와 맞춰 두었고, 요청마다 부르는 엔진 함수를 함께 적었습니다.
  접속 코드마다 계정이 있고, 자기 문서와 작업만 보이며, 진짜 엔진의 유료 비용은 계정 한도 안에서만 씁니다.</p>
  <div class="stats">
    <div class="stat"><div class="stat-v" data-count="13">13</div><div class="stat-l">요청 항목(주소 15개)</div></div>
    <div class="stat"><div class="stat-v" data-count="9">9</div><div class="stat-l">오류 코드</div></div>
    <div class="stat"><div class="stat-v" data-count="6">6</div><div class="stat-l">작업 상태</div></div>
    <div class="stat"><div class="stat-v" data-count="5">5</div><div class="stat-l">기본 한도(USD, 코드마다 누적)</div></div>
  </div>
  """ + callout(
    "info",
    "진짜 서버와 모의 서버",
    "기본 서버(<code>python -m parser_router.server</code>)는 <strong>항상 진짜 엔진</strong>이고 설정으로 바꿀 수 없습니다. 화면 개발용 <strong>모의 서버</strong>는 별도 진입점(<code>python -m parser_router.server.mock_server</code>, 포트 8001, 저장 폴더 <code>data/server-mock</code>)이며 API 키가 필요 없고 결과가 가짜입니다. "
    "화면은 <code>GET /api/parsers</code>의 <code>engine</code>(<code>real</code> 또는 <code>mock</code>)으로 압니다. <strong>한도 검사와 비용 차감은 <code>real</code>일 때만</strong> 합니다. 모의 서버에는 요금도 한도도 없습니다.",
) + """
  <div class="legend"><span class="tag tag-ok">확정</span> 이미 정한 값 <span class="tag tag-prop">제안</span> 이 명세에서 정한 값, 바뀔 수 있음</div>
</header>
"""

premise = """
<section id="premise" class="sec">
  <h2>전제</h2>
  <div class="grid3">
    <div class="card searchable"><h3>누가 쓰나</h3><p>시연용입니다. 초대받은 소수만 씁니다. <strong>접속 코드마다 계정 하나</strong>이고(로그인 화면은 없음), 자기 업로드와 작업만 보입니다. 코드는 <code>python -m parser_router.server.codes</code>로 만듭니다.</p></div>
    <div class="card searchable"><h3>어디서 도나</h3><p>서버는 시연할 때만 내 컴퓨터에서 켭니다. 작업은 서버 안 백그라운드 스레드로 돌리고, 작업 큐 프레임워크는 쓰지 않습니다.</p></div>
    <div class="card searchable"><h3>비용과 키</h3><p><strong>API 키는 서버가</strong> 환경 변수나 <code>.env</code>에서 읽습니다. 사용자는 키를 보내지 않습니다. 비용은 계정마다 <strong>누적 한도(기본 $5)</strong> 안에서만 씁니다.</p></div>
  </div>
  <ul class="plain">
    <li class="searchable">엔진은 이미 있습니다(<code>src/parser_router/</code>). 이 서버는 엔진 함수를 부르는 얇은 입구입니다.</li>
    <li class="searchable">아직 정하지 않은 것(접속 방식, 문서 보관과 안내, 한도의 단위와 갱신)은 이 명세에서 정하지 않습니다. 맨 아래 “미정”에 따로 적었습니다.</li>
  </ul>
</section>
"""

mapping = (
    '<section id="mapping" class="sec"><h2>엔진과 요청의 대응</h2>'
    + table(
        ["요청", "부르는 엔진 함수"],
        [
            ["파서 목록", "<code>parsers.PARSERS</code>"],
            ["업로드", "<code>pages.extract_page</code> (쪽 수 확인)"],
            ["비용 추정", "<code>sampling.estimate_cost</code>"],
            ["규칙 찾기", "<code>question_loop.search_rule</code> — 안에서 <code>sampling.collect_samples</code>, <code>rule_search.find_rule</code>, <code>question_loop.generate_questions</code>를 부름"],
            ["결과", "<code>question_loop.save_result</code>가 쓴 <code>result.json</code>"],
            ["쪽 목록·상세", "<code>rule_search.load_samples</code>가 읽는 샘플 저장본"],
        ],
    )
    + callout(
        "info",
        "엔진의 두 콜백",
        "<code>on_progress(이벤트)</code>: 엔진이 진행을 밖으로 알리는 통로. <code>should_stop()</code>: 쪽 하나를 끝낼 때와 반복이 끝난 뒤(질문 만들기 전)에 멈춰야 하는지 묻는 통로. "
        "둘 다 선택 인자이고 기본값은 “아무것도 안 함”입니다. 이벤트에 API 키를 넣지 않고, 콜백이 오류를 내도 엔진은 죽지 않고 계속합니다. "
        "그래서 서버의 <code>should_stop</code>은 한도를 확인하지 못하면 멈추는 쪽으로 답합니다.",
    )
    + "</section>"
)

errors = table(
    ["HTTP", "code", "언제"],
    [
        ["400", "<code>bad_request</code>", "값이 틀림(모르는 파서 이름, 허용 오차 범위 밖 등). 엔진의 <code>RouterError</code> 중 입력 문제"],
        ["401", "<code>unauthorized</code>", "접속 코드 없음·틀림"],
        ["404", "<code>not_found</code>", "모르는 <code>upload_id</code>, <code>job_id</code>, 쪽. <strong>남의 업로드·작업도 같은 404</strong>(있는지 알려 주지 않음)"],
        ["409", "<code>conflict</code>", "지금 상태에서 할 수 없는 일(이미 끝난 작업을 중단, 도는 작업 지우기, 작업이 쓰는 업로드 지우기 등)"],
        ["413", "<code>too_large</code>", "업로드 크기나 쪽 수 상한 초과"],
        ["422", "<code>estimate_changed</code>", "사용자가 확인한 추정 비용보다 지금 추정이 큼"],
        ["422", "<code>limit_exceeded</code>", "남은 한도가 필요한 금액보다 적음(<code>real</code> 엔진만). 메시지에 남은 금액과 필요한 금액"],
        ["500", "<code>internal</code>", "그 밖. 원인은 서버 로그에만 남김"],
        ["503", "<code>server_keys_missing</code>", "서버에 필요한 API 키가 없음(<code>real</code> 엔진만). 키 이름은 응답에 없고 서버 로그에만 남음"],
    ],
    "errors",
)

common = (
    '<section id="common" class="sec"><h2>공통 규칙</h2><div class="grid2">'
    '<div class="card searchable"><h3>주소와 형식</h3><p>주소 앞머리는 <code>/api</code>. 요청과 응답은 JSON이고, 업로드만 <code>multipart/form-data</code>입니다.</p></div>'
    '<div class="card searchable"><h3>접속 코드와 계정</h3><p>모든 요청의 헤더 <code>X-Access-Code</code>. 틀리거나 없으면 <code>401</code>. 코드마다 계정 하나이고, 서버에는 코드의 해시(SHA-256)만 저장합니다. 환경 변수 <code>PARSER_ROUTER_ACCESS_CODE</code>의 코드는 <code>default</code> 계정입니다.</p></div>'
    '<div class="card searchable"><h3>비용과 한도</h3><p>계정마다 누적 한도(기본 <code>$5</code>)와 쓴 금액이 있습니다. <code>real</code> 엔진의 작업만 한도를 검사하고 쓴 만큼 차감합니다. 작업을 지워도 쓴 금액은 줄지 않습니다. 한도는 <code>codes limit</code>으로 바꿉니다.</p></div>'
    '<div class="card searchable"><h3>작업 번호와 업로드 번호</h3><p><code>job_id</code>, <code>upload_id</code>는 추측할 수 없는 긴 무작위 값(128비트 이상)입니다. 번호를 로그에 길게 남기지 않습니다. 번호는 <strong>그 계정의 소유로만</strong> 쓸 수 있어, 남의 번호를 알아도 모든 요청이 <code>404</code>입니다(없는 번호와 같은 응답).</p></div>'
    '<div class="card searchable"><h3>키</h3><p>서버가 환경 변수나 <code>.env</code>에서 읽어, 작업 실행 함수에만 넘깁니다. 요청 본문에 <code>keys</code> 같은 필드를 보내도 무시합니다. DB, 파일, 로그, 오류 메시지, 응답, 이벤트에 쓰지 않습니다.</p></div>'
    "</div>"
    "<h3>오류 형식</h3>"
    + code('{"error": {"code": "<영문 코드>", "message": "<한국어 설명>"}}')
    + "<p class='note'>메시지에 키나 서버 경로를 넣지 않습니다.</p>"
    + errors
    + "</section>"
)

# ---------------------------------------------------------------- 요청

e1 = endpoint(
    1, "GET", "/api/parsers", "파서 목록",
    "<p>화면의 파서 고르기 목록을 만듭니다. <code>key_name</code>은 서버가 쓰는 키의 이름이며 참고용입니다(사용자가 키를 넣지 않습니다).</p><h4>응답</h4>"
    + code(
        """{
  "parsers": [
    {"name": "r-1-mini", "key_name": "REDUCTO_API_KEY", "cost_per_page": 0.001},
    {"name": "r-1", "key_name": "REDUCTO_API_KEY", "cost_per_page": 0.01},
    {"name": "llamaparse-agentic-plus", "key_name": "LLAMA_CLOUD_API_KEY", "cost_per_page": 0.0375}
  ],
  "engine": "real"
}"""
    )
    + "<ul class='plain'><li><code>engine</code>은 서버가 쓰는 엔진입니다: <code>real</code>(기본 서버) 또는 <code>mock</code>(모의 서버, 결과가 가짜). <code>mock</code>이면 화면이 가짜 결과임을 알릴 수 있습니다.</li></ul>",
    "api-parsers",
)

e2 = endpoint(
    2, "POST", "/api/uploads", "샘플 올리기",
    "<p><code>multipart/form-data</code>, 파일 여러 개(<code>files</code>). PDF를 받아 서버에 저장하고 쪽 수를 알려 줍니다. "
    "쪽 이미지와 쪽별 PDF는 이 단계에서 만들지 않고 규칙 찾기를 시작할 때 만듭니다.</p><h4>응답</h4>"
    + code('{\n  "upload_id": "u_...",\n  "files": [{"name": "report.pdf", "pages": 12}]\n}')
    + "<ul class='plain'><li>PDF가 아니거나 깨졌으면 <code>400</code>. 크기·쪽 수 상한을 넘으면 <code>413</code>.</li>"
    "<li>어느 쪽을 샘플로 쓸지는 이어지는 요청의 <code>pages</code>로 고릅니다.</li>"
    "<li>올린 사람(계정)이 소유자입니다. 남의 업로드는 이어지는 요청에서 <code>404</code>입니다.</li>"
    "<li>올린 파일을 지우려면 <code>DELETE /api/uploads/{upload_id}</code> → <code>204</code>. <strong>그 업로드를 쓰는 작업이 있으면(끝난 것 포함) <code>409</code></strong>이므로 작업을 먼저 지웁니다. 끝난 작업도 쪽 그림과 이어하기에 이 PDF를 씁니다.</li></ul>",
    "api-uploads",
)

e3 = endpoint(
    3, "POST", "/api/estimate", "비용 추정",
    "<h4>요청</h4>"
    + code(
        """{
  "upload_id": "u_...",
  "pages": [{"file": "report.pdf", "page": 1}, {"file": "report.pdf", "page": 5}],
  "cheap": "r-1-mini",
  "expensive": "r-1"
}"""
    )
    + "<h4>응답 (엔진의 <code>Estimate</code>)</h4>"
    + code(
        """{
  "pages": 2,
  "cheap_usd": 0.002,
  "expensive_usd": 0.02,
  "jev_usd_approx": 0.0003,
  "total_usd_approx": 0.0223,
  "note": "파서 비용은 목록 가격으로 계산한 값이고, Jev는 대략값입니다. 반복마다 새 질문을 Jev에 다시 묻는 비용과 질문 만들기 비용은 들어 있지 않습니다."
}"""
    )
    + "<ul class='plain'>"
    "<li>샘플은 <strong>최소 2쪽</strong> " + badge("confirmed") + ". 2쪽 미만이면 <code>400</code>.</li>"
    "<li>싼 파서와 비싼 파서가 같으면 <code>400</code>. 남의 업로드는 <code>404</code>.</li>"
    "<li>이 추정은 <strong>첫 반복만</strong> 셉니다. 반복이 늘면 비용이 더 든다는 안내를 화면이 보여야 합니다(최대 3번).</li></ul>",
    "api-estimate",
)

e4 = endpoint(
    4, "POST", "/api/jobs", "규칙 찾기 시작",
    "<p>사용자가 비용 추정을 보고 “실행”을 누르는 것이 엔진의 <code>confirm</code>에 해당합니다. 서버는 <code>confirm</code> 자리에 “확인한 금액 이하이면 True”를 넘깁니다.</p>"
    "<h4>요청</h4>"
    + code(
        """{
  "upload_id": "u_...",
  "pages": [{"file": "report.pdf", "page": 1}, {"file": "report.pdf", "page": 5}],
  "cheap": "r-1-mini",
  "expensive": "r-1",
  "tolerance": 0.02,
  "max_iterations": 3,
  "max_jev_usd": 0.5,
  "accepted_estimate_usd": 0.0223
}"""
    )
    + table(
        ["필드", "뜻"],
        [
            ["<code>tolerance</code>", "허용 오차(쪽 평균 차이, 0~1, 낱말 F1, table_next, 상자 겹침 기준). 0 이상 1 이하"],
            ["<code>max_iterations</code>", "1~3(엔진이 3 초과를 오류로 막음) " + badge("confirmed") + ". 생략하면 3"],
            ["<code>max_jev_usd</code>", "Jev 비용 한도. 생략하면 한도 없음(<strong>기본값은 미정</strong>)"],
            ["<code>accepted_estimate_usd</code>", "사용자가 화면에서 확인한 추정 비용. 서버가 다시 추정해 이보다 크면 <code>422</code>"],
        ],
    )
    + "<p class='note'>키는 요청에 담지 않습니다. 담아 보내도 무시합니다.</p>"
    + "<h4>응답 <code>202</code></h4>"
    + code('{"job_id": "j_...", "status": "queued"}')
    + "<h4>거절되는 경우</h4>"
    + table(
        ["HTTP", "code", "언제"],
        [
            ["404", "<code>not_found</code>", "모르거나 남의 <code>upload_id</code>"],
            ["400", "<code>bad_request</code>", "값이 틀림(파서 이름, 쪽 선택, 허용 오차, 반복 횟수 4 이상 등)"],
            ["503", "<code>server_keys_missing</code>", "<code>real</code> 엔진인데 서버에 필요한 키가 없음. 고른 두 파서의 키와 <code>JEV_API_KEY</code>, 그리고 <strong>반복 횟수가 2 이상이면 <code>ANTHROPIC_API_KEY</code></strong>(질문 만들기). 파서 비용을 쓰기 전에 거절하고 작업은 만들어지지 않음"],
            ["422", "<code>estimate_changed</code>", "확인한 금액보다 지금 추정이 큼"],
            ["422", "<code>limit_exceeded</code>", "<code>real</code> 엔진에서 (남은 한도 − 도는 작업이 잡아 둔 금액)이 이 작업의 추정보다 적음. 작업은 만들어지지 않음"],
        ],
    )
    + "<ul class='plain'><li>서버는 작업 하나를 백그라운드 스레드로 시작합니다. 동시에 도는 작업은 2개까지이고, 넘치면 <code>429</code>가 아니라 <code>queued</code>로 기다립니다. 대기 중에 중단하면 엔진을 부르지 않고 <code>stopped</code>가 됩니다.</li>"
    "<li>서버가 쪽마다 PDF 한 쪽을 잘라(<code>extract_page</code>) 엔진에 <code>SamplePage</code>로 넘깁니다.</li>"
    "<li>접수한 작업은 추정 금액만큼을 한도에서 <strong>잡아 둡니다</strong>(실제로 쓴 만큼 차감하며 줄어듭니다). 다른 시작이나 이어하기는 잡아 둔 금액을 뺀 나머지로 검사합니다.</li></ul>",
    "api-jobs-create",
)

e5 = endpoint(
    5, "GET", "/api/jobs/{job_id}?after=<번호>", "진행 상황 보기",
    "<p>화면이 몇 초마다 부릅니다. <code>after</code>보다 새 이벤트만 돌려줍니다(처음에는 0).</p><h4>응답</h4>"
    + code(
        """{
  "job_id": "j_...",
  "status": "running",
  "upload_id": "u_...", "cheap": "r-1-mini", "expensive": "r-1",
  "tolerance": 0.02, "max_iterations": 3,
  "progress": {
    "page": 3, "pages": 20,
    "iteration": 2, "max_iterations": 3,
    "spent_usd": 0.41,
    "question_gen_usd": 0.002
  },
  "events": [
    {"n": 7, "type": "page_done", "page": 3, "pages": 20, "cost_usd": 0.011083,
     "parser_usd": {"r-1-mini": 0.001, "r-1": 0.01}, "jev_usd": 0.000083}
  ],
  "next_after": 7
}"""
    )
    + "<ul class='plain'><li>이벤트와 진행 값에 키를 넣지 않습니다.</li><li><code>upload_id</code>, <code>cheap</code>, <code>expensive</code>, <code>tolerance</code>, <code>max_iterations</code>는 화면이 이어하기·지우기를 부르는 데 쓰는 작업 설정입니다. 키·접속 코드·파일 이름은 없습니다.</li>"
    "<li><code>spent_usd</code>는 쪽마다 쓴 비용의 합(<code>page_done.cost_usd</code>)이고, <code>question_gen_usd</code>(질문 만들기 비용)는 <code>real</code> 엔진에서만 생깁니다. 계정 사용액은 <code>GET /api/me</code>를 보세요.</li>"
    "<li>작업 상태와 이벤트는 DB(<code>app.db</code>)에 있어 <strong>서버를 다시 켜도 남습니다</strong>. 켤 때 끝나지 않은 작업(<code>queued</code>·<code>running</code>·<code>stopping</code>)은 <code>stopped</code>가 되고 <code>error</code>에 “서버가 다시 시작되어 멈췄습니다…”가 담깁니다. 이어하기로 재개합니다.</li>"
    "<li>한도가 모자라 멈춘 작업도 <code>stopped</code>이고 <code>error</code>와 마지막 <code>stopped</code> 이벤트의 <code>stop_reason</code>에 “남은 한도가 부족해 멈췄습니다”가 담깁니다. 남의 작업은 <code>404</code>.</li></ul>",
    "api-jobs-get",
)

e6 = endpoint(
    6, "POST", "/api/jobs/{job_id}/stop", "중단",
    "<p>서버가 멈춤 표시를 켜고 <code>status</code>를 <code>stopping</code>으로 바꿉니다. 엔진이 쪽 하나를 끝낼 때마다 <code>should_stop</code>으로 확인해 거기서 멈춥니다. 쓴 만큼의 비용은 차감합니다.</p>"
    + callout(
        "info",
        "이미 보낸 요청은 취소하지 못합니다",
        "지금 쪽의 파싱과 Jev 호출이 끝나고 저장된 뒤 멈춥니다. 그 비용은 나갑니다. LlamaParse는 쪽 하나에 몇십 초가 걸릴 수 있습니다.",
    )
    + "<ul class='plain'><li>이미 끝났거나 멈춘 작업이면 <code>409</code>. 응답: <code>{\"status\": \"stopping\"}</code></li>"
    "<li><strong>안 보면 자동 멈춤</strong> " + badge("proposed") + ": 화면이 일정 시간(예: 5분) 동안 진행 상황을 한 번도 묻지 않으면 서버가 같은 방식으로 멈춥니다. 시간은 정하지 않았습니다.</li></ul>",
    "api-jobs-stop",
)

e7 = endpoint(
    7, "POST", "/api/jobs/{job_id}/resume", "이어하기",
    "<p><code>stopped</code>나 <code>failed</code>인 작업(한도로 멈춘 것, 서버를 다시 켜서 멈춘 것 포함)을 같은 설정으로 다시 시작합니다. 저장된 쪽은 건너뛰고 나머지만 합니다(LlamaParse는 저장된 작업 번호를 조회해 두 번 과금하지 않습니다). "
    "키는 서버에 있으므로 받지 않습니다.</p><h4>요청</h4>"
    + code('{"accepted_estimate_usd": 0.0223}')
    + "<p>응답 <code>202</code>: <code>{\"job_id\": \"j_...\", \"status\": \"queued\"}</code>.</p>"
    + table(
        ["HTTP", "언제"],
        [
            ["404", "모르거나 남의 작업"],
            ["409", "<code>stopped</code>·<code>failed</code>가 아님(<code>finished</code>, <code>running</code> 등), 또는 올린 PDF가 이미 지워짐"],
            ["503 <code>server_keys_missing</code>", "<code>real</code> 엔진인데 서버에 필요한 키가 없음(반복 횟수가 2 이상이면 <code>ANTHROPIC_API_KEY</code> 포함). 상태는 그대로"],
            ["422 <code>estimate_changed</code>", "확인한 금액보다 지금 추정이 큼"],
            ["422 <code>limit_exceeded</code>", "<code>real</code> 엔진에서 남은 한도가 <strong>한 쪽 분</strong>보다 적음. 이어하기는 한 쪽 분만 잡아 두고 시작하며, 이후는 쪽 사이마다 검사함"],
        ],
    ),
    "api-jobs-resume",
)

e8 = endpoint(
    8, "GET", "/api/jobs/{job_id}/result", "결과",
    "<p><code>status</code>가 <code>finished</code>일 때, 엔진이 쓴 <code>result.json</code>을 그대로 돌려줍니다(형식은 <code>docs/output-format.md</code>의 “규칙 찾기 결과”). 끝나지 않았으면 <code>409</code>.</p>"
    "<ul class='plain'><li>화면은 <code>note</code>(“샘플에서 잰 값이라 다른 문서에서는 다를 수 있습니다.”)를 결과와 함께 보여야 합니다.</li>"
    "<li>규칙을 못 찾은 경우도 정상 응답입니다(<code>found: false</code>와 <code>reason</code>).</li></ul>",
    "api-jobs-result",
)

e9 = endpoint(
    9, "GET", "/api/jobs/{job_id}/pages", "쪽 목록",
    "<h4>응답</h4>"
    + code(
        """{
  "pages": [
    {
      "page_id": "report-1a2b3c4d-p1",
      "file": "report.pdf", "page": 1,
      "difference": 0.031,
      "probabilities": {"has_table": 0.92, "has_merged_cells": 0.15},
      "sent": false,
      "missed": true,
      "has_boxes": true
    }
  ]
}"""
    )
    + table(
        ["필드", "뜻"],
        [
            ["<code>difference</code>", "비싼 파서 출력을 기준으로 한 쪽 차이(0~1, 낱말 F1, table_next, 상자 겹침 기준). <strong>읽는 순서 등이 다를 수 있어 0은 “싼 파서로 충분”이 아닙니다.</strong>"],
            ["<code>sent</code>", "찾은 규칙이 이 쪽을 비싼 파서로 보냈는가. 규칙이 없으면 모두 <code>false</code>"],
            ["<code>missed</code>", "차이가 허용 오차보다 큰데 보내지 않은 쪽(확인해 볼 만한 쪽)"],
            ["<code>has_boxes</code>", "두 파서의 영역 상자가 저장되어 있는가(이 기능 전에 저장한 쪽은 <code>false</code>)"],
        ],
    )
    + "<p class='note'>필터는 화면이 이 값으로 합니다(쪽 수가 적습니다).</p>",
    "api-pages-list",
)

e10 = endpoint(
    10, "GET", "/api/jobs/{job_id}/pages/{page_id}", "쪽 상세와 이미지",
    "<h4>응답</h4>"
    + code(
        """{
  "page_id": "report-1a2b3c4d-p1",
  "difference": 0.031,
  "probabilities": {"has_table": 0.92},
  "cheap": {"parser": "r-1-mini", "markdown": "...", "boxes": []},
  "expensive": {"parser": "r-1", "markdown": "...", "boxes": []},
  "image_url": "/api/jobs/j_.../pages/report-1a2b3c4d-p1/image"
}"""
    )
    + "<ul class='plain'>"
    "<li><code>boxes</code>는 <code>{label, x, y, w, h, confidence}</code>. 쪽 크기 대비 0~1, 왼쪽 위가 원점입니다. 두 파서의 <code>label</code> 이름은 서로 달라 맞추지 않았습니다(맞추는 일은 화면이 정함). 이 기능 전에 저장한 쪽은 빈 목록입니다.</li>"
    "<li><strong>쪽 이미지:</strong> <code>GET /api/jobs/{job_id}/pages/{page_id}/image</code> → <code>image/png</code> 또는 <code>image/jpeg</code>. 서버가 작업을 시작할 때 업로드 PDF에서 샘플 쪽을 그려 두며, 긴 변은 1200px(<code>config.py</code>의 <code>IMAGE_MAX_EDGE_PX</code>)입니다. 그려지지 않는 쪽(암호화·손상)은 <code>404</code>입니다.</li></ul>",
    "api-pages-detail",
)

e11 = endpoint(
    11, "DELETE", "/api/jobs/{job_id}", "지우기",
    "<p>작업과 저장본(결과, 쪽 이미지, 올린 PDF에서 잘라낸 쪽)을 서버에서 지웁니다. 도는 중이면 <code>409</code>(먼저 중단). 남의 작업은 <code>404</code>. 응답 <code>204</code>. <strong>쓴 금액은 줄지 않습니다.</strong> 올린 PDF는 따로 <code>DELETE /api/uploads/{upload_id}</code>로 지웁니다(그 업로드를 쓰는 작업이 남아 있으면 <code>409</code>).</p>",
    "api-jobs-delete",
)

e12 = endpoint(
    12, "GET", "/api/me", "내 정보와 한도",
    "<p>화면이 남은 금액을 보여 줄 때 씁니다.</p><h4>응답</h4>"
    + code('{"name": "default", "limit_usd": 5.0, "spent_usd": 0.0359, "remaining_usd": 4.9641}')
    + "<ul class='plain'><li><code>spent_usd</code>는 이 계정이 지금까지 쓴 누적 금액입니다. 작업을 지워도 줄지 않습니다. <code>remaining_usd</code>는 한도에서 쓴 금액을 뺀 값(0 아래로 내려가지 않음)이고, 도는 작업이 잡아 둔 금액은 빼지 않습니다.</li>"
    "<li>모의 서버(<code>engine: mock</code>)에서는 차감하지 않아 <code>spent_usd</code>가 늘지 않습니다.</li>"
    "<li>한도와 코드는 서버 운영자가 <code>python -m parser_router.server.codes</code>(<code>add</code>, <code>list</code>, <code>limit</code>)로 바꾸며 서버가 켜져 있어도 바로 반영됩니다.</li></ul>",
    "api-me",
)

e13 = endpoint(
    13, "GET", "/api/jobs", "내 작업 목록",
    "<p>‘내 문서’ 화면의 목록입니다. 이 계정의 작업만 최근 것부터 돌려줍니다. 이벤트와 결과는 담지 않습니다.</p><h4>응답</h4>"
    + code(
        """{
  "jobs": [
    {
      "job_id": "j_...", "upload_id": "u_...", "status": "finished",
      "files": ["report.pdf"], "pages": 3,
      "cheap": "r-1-mini", "expensive": "r-1",
      "created_at": "2026-12-26T14:10:00+09:00"
    }
  ]
}"""
    )
    + "<ul class='plain'><li><code>files</code>는 이 작업이 고른 쪽이 있는 파일 이름입니다. 올린 PDF만 지운 작업은 빈 목록입니다. <code>pages</code>는 고른 샘플 쪽 수입니다.</li>"
    "<li><code>created_at</code>은 KST입니다. 서버를 다시 켜도 목록이 남습니다.</li></ul>",
    "api-jobs-list",
)

requests_sec = (
    '<section id="requests" class="sec"><h2>요청</h2>'
    '<p class="lead2">카드를 눌러 접고 펼칠 수 있습니다. 위의 검색창과 메서드 버튼으로 걸러 볼 수 있습니다.</p>'
    + "".join([e1, e2, e3, e4, e5, e6, e7, e8, e9, e10, e11, e12, e13])
    + "</section>"
)

status_sec = (
    '<section id="status" class="sec"><h2>진행 상태와 이벤트</h2>'
    "<h3>작업 상태 (<code>status</code>)</h3>"
    + table(
        ["값", "뜻"],
        [
            ["<code>queued</code>", "시작 대기"],
            ["<code>running</code>", "도는 중"],
            ["<code>stopping</code>", "중단 요청을 받고 지금 쪽을 끝내는 중"],
            ["<code>stopped</code>", "멈춤. 사용자가 중단했거나, 한도가 모자라 멈췄거나, 서버를 다시 켜서 멈춘 것. 저장된 것은 남고 이어하기로 재개. 이유는 <code>error</code>"],
            ["<code>finished</code>", "끝남(규칙을 찾았거나 못 찾음. <code>result</code>로 확인)"],
            ["<code>failed</code>", "오류로 멈춤. <code>error</code> 필드에 메시지"],
        ],
    )
    + "<h3>이벤트 종류</h3>"
    "<p class='note'>엔진 <code>on_progress</code>가 보내는 것입니다(<code>src/parser_router/progress.py</code>).</p>"
    + table(
        ["<code>type</code>", "값"],
        [
            ["<code>page_start</code> / <code>page_done</code>", "쪽 번호, 전체 쪽 수. <code>page_done</code>은 이번에 쓴 비용: 합계 <code>cost_usd</code>, 실제로 부른 파서별 <code>parser_usd</code>(저장본을 쓰면 <code>{}</code>), Jev <code>jev_usd</code>(안 물었으면 0)"],
            ["<code>iteration_start</code> / <code>iteration_done</code>", "반복 번호, 질문 수. <code>iteration_done</code>은 지금까지 찾은 절감률"],
            ["<code>questions_generating</code> / <code>questions_added</code>", "질문 만드는 중, 더한 질문 수(<code>count</code>)와 질문 만들기 비용(<code>cost_usd</code>)"],
            ["<code>stopped</code>", "멈춘 이유(<code>stop_reason</code>). 한도 때문이면 “남은 한도가 부족해 멈췄습니다”"],
        ],
    )
    + "</section>"
)

limits_sec = (
    '<section id="limits" class="sec"><h2>상한</h2>'
    "<p class='note'>값은 서버 한 대에서 도는 시연 규모를 기준으로 한 제안입니다. “확정”만 이미 정한 값입니다.</p>"
    + table(
        ["항목", "값", "구분", "이유"],
        [
            ["샘플 최소 쪽 수", "2", badge("confirmed"), "2쪽 미만이면 규칙을 내놓지 않음"],
            ["반복", "1~3", badge("confirmed"), "최대 3번"],
            ["샘플 최대 쪽 수", "50", badge("proposed"), "비용과 시간"],
            ["업로드 파일 크기", "파일당 50MB", badge("proposed"), "서버 메모리"],
            ["동시에 도는 작업 수", "2 (넘치면 queued 대기)", badge("proposed"), "한 컴퓨터에서 같이 돎. 오류 429는 쓰지 않음"],
            ["계정 한도(기본)", "$5, 코드마다 누적", badge("proposed"), "<code>real</code> 엔진의 비용만. <code>codes limit</code>으로 코드별 조정. 갱신 없음"],
            ["한도 초과 오차", "한 쪽 분쯤", badge("proposed"), "다음 쪽을 시작하기 전에 검사하고, 쪽 하나를 처리하는 동안은 막지 못함. 같은 계정의 작업 2개가 동시에 검사하면 약 한 쪽 분을 넘길 수 있음(r-1 기준 약 $0.011)"],
            ["진행 상황 묻는 간격", "2~3초", badge("proposed"), "화면"],
        ],
    )
    + "</section>"
)

security_sec = (
    '<section id="security" class="sec"><h2>보안과 개인정보에서 지킬 것</h2><ul class="plain big">'
    "<li class='searchable'><strong>키</strong>는 서버 환경 변수나 <code>.env</code>에만 두고, 로그, 오류, 이벤트, 응답, DB, 저장 파일에 쓰지 않습니다. 요청 본문은 로그에 남기지 않습니다.</li>"
    "<li class='searchable'><strong>외부 서비스의 오류 본문</strong>은 길이를 제한해 메시지에 넣고, 서버 경로와 내부 예외는 응답에 넣지 않습니다.</li>"
    "<li class='searchable'><strong>접속 코드</strong>는 환경 변수(<code>default</code> 계정)나 <code>codes add</code>로 만들며, DB에는 해시만 저장하고 만든 때 한 번만 보여 줍니다. 코드에 쓰지 않습니다. 코드를 해시로 찾으므로 시간차를 막는 비교(<code>compare_digest</code>)는 쓰지 않습니다.</li>"
    "<li class='searchable'><strong>남의 문서</strong>는 업로드·작업 번호를 알아도 <code>404</code>입니다. 계정은 자기 것만 봅니다.</li>"
    "<li class='searchable'><strong>CORS:</strong> 같은 출처(<code>web/</code>를 서버가 내주는 방식)로 쓰면 열 필요가 없습니다. 개발 중에만 개발 서버 주소를 허용합니다.</li>"
    "<li class='searchable'><strong>사용자 문서는 외부 API로 보내집니다.</strong> 쪽 PDF는 선택한 파서로, 파서가 만든 글은 Jev로, 놓친 쪽의 글은 Claude Haiku 5.5로 갑니다. 이 사실을 시작 화면에 안내해야 합니다.</li>"
    "</ul></section>"
)

open_sec = (
    '<section id="open" class="sec"><h2>미정</h2>'
    "<p class='note'>이 명세는 아래를 정하지 않았습니다.</p><ul class='plain big'>"
    + "".join(
        f"<li class='searchable'>{t}</li>"
        for t in [
            "접속 방식(초대받은 사람이 어떻게 서버에 닿는가)",
            "한도의 단위와 갱신 방식(지금은 코드마다 누적 $5이고 갱신 없음)",
            "문서 보관 기간과 사용자 안내 문구",
            "Jev 비용 한도 기본값(<code>max_jev_usd</code>를 생략했을 때)",
            "안 보면 자동 멈춤의 시간과 켤지 여부",
            "이벤트 이름과 값의 최종 형태(엔진에 <code>on_progress</code>를 넣으며 확정)",
            "쪽 이미지 크기 상한과 형식",
            "위 “상한” 표의 제안값",
        ]
    )
    + "</ul></section>"
)

ops_sec = (
    '<section id="ops" class="sec"><h2>서버 운영 결정</h2>'
    "<p class='note'>구현(<code>src/parser_router/server/</code>, 설명은 <code>docs/server.md</code>)에서 정한 것입니다.</p><ul class='plain big'>"
    + "".join(
        f"<li class='searchable'>{t}</li>"
        for t in [
            "<strong>실행:</strong> FastAPI를 Docker로 띄웁니다(<code>docker/docker-compose.yml</code>). 작업은 서버 안 스레드로 돌립니다.",
            "<strong>저장소:</strong> 작업 상태·이벤트·계정(한도, 사용액)·업로드 주인은 SQLite(<code>&lt;데이터&gt;/app.db</code>)에 있습니다. 서버를 다시 켜면 끝나지 않은 작업은 <code>stopped</code>가 되어 이어할 수 있습니다. 올린 PDF와 작업 폴더는 <code>&lt;데이터&gt;</code> 아래 파일입니다.",
            "<strong>프로세스는 1개:</strong> 작업 스레드, 동시 작업 상한, 한도 검사와 업로드 삭제를 맞추는 잠금이 프로세스 안에 있고, DB 연결도 프로세스마다 하나입니다. <code>uvicorn --workers</code>를 쓰지 않습니다.",
            "<strong>한도:</strong> 시작 때 추정 금액이 남은 한도 안인지 보고 그만큼 잡아 둡니다. 도는 동안 쪽 사이마다 “쓴 금액 + 한 쪽 분 ≤ 한도”를 보고, 모자라면 멈춥니다. 질문 만들기(유료) 호출 전에도 봅니다. 실패하거나 멈춰도 받은 결과의 비용은 차감하고, 두 번 차감하지 않습니다. 한도를 확인하지 못하면 멈춥니다.",
            "<strong>대기열:</strong> 동시 작업 2개, 넘치면 <code>queued</code>. 쪽은 한 작업 안에서 차례로 처리합니다.",
            "<strong>저장 폴더:</strong> 작업마다 따로 둡니다. 같은 업로드로 두 작업을 돌려도 저장본이 섞이지 않습니다(대가: 같은 쪽을 다시 고르면 다시 파싱).",
            "<strong>중단:</strong> 서버는 스레드를 강제로 끊지 않습니다. 엔진이 한 쪽을 끝내고 저장한 뒤 <code>should_stop()</code>으로 묻습니다. 중단은 최대 한 쪽 처리 시간 안에 반영되고, 그동안 상태는 <code>stopping</code>입니다.",
            "<strong>로그:</strong> 표준 출력만 씁니다. 시각은 항상 KST, 작업 번호는 앞 8자만 남깁니다. 키, 접속 코드, 요청 본문, 문서 내용, 파일 이름은 쓰지 않습니다. Docker가 <code>json-file</code> 10m×10개(합계 100MB)로 보관하고, 기간(약 30일)은 목표일 뿐 보장하지 않습니다.",
            "<strong>작업 큐(Celery 등)로 바꿀 때:</strong> 작업 시작 함수와 작업 저장소 클래스만 갈아 끼우도록 나눠 두었습니다. 바꿀 신호는 서버 재시작 뒤에도 작업이 살아야 할 때, 프로세스·서버가 둘 이상일 때, 동시 작업이 수십 개일 때, 며칠짜리·예약 작업이 생길 때입니다.",
            "<strong>🔴 큐로 바꾸면 키가 중개 서버(broker)를 지나갑니다.</strong> 그때 키 처리 방식을 다시 설계해야 합니다.",
            "<strong>업로드 번호 검사:</strong> <code>u_</code> + 16진수 32자만 받습니다. 경합(업로드 삭제 vs 작업 생성·이어하기)은 서비스 전체 잠금 하나로 막습니다.",
        ]
    )
    + "</ul></section>"
)

toc = [
    ("premise", "전제"), ("mapping", "엔진과 요청의 대응"), ("common", "공통 규칙"), ("requests", "요청"),
    ("status", "진행 상태와 이벤트"), ("limits", "상한"), ("ops", "서버 운영 결정"), ("security", "보안과 개인정보"), ("open", "미정"),
]
req_toc = [
    ("api-parsers", "1", "GET", "파서 목록"), ("api-uploads", "2", "POST", "샘플 올리기"), ("api-estimate", "3", "POST", "비용 추정"),
    ("api-jobs-create", "4", "POST", "규칙 찾기 시작"), ("api-jobs-get", "5", "GET", "진행 상황"), ("api-jobs-stop", "6", "POST", "중단"),
    ("api-jobs-resume", "7", "POST", "이어하기"), ("api-jobs-result", "8", "GET", "결과"), ("api-pages-list", "9", "GET", "쪽 목록"),
    ("api-pages-detail", "10", "GET", "쪽 상세·이미지"), ("api-jobs-delete", "11", "DELETE", "지우기"),
    ("api-me", "12", "GET", "내 정보·한도"), ("api-jobs-list", "13", "GET", "내 작업 목록"),
]

sidebar = (
    '<nav class="toc" aria-label="목차"><div class="toc-title">목차</div>'
    + "".join(f'<a href="#{i}" data-spy="{i}">{t}</a>' for i, t in toc[:3])
    + '<a href="#requests" data-spy="requests" class="toc-parent">요청</a><div class="toc-sub">'
    + "".join(f'<a href="#{i}" data-spy="{i}"><span class="m m-{m}">{m}</span>{t}</a>' for i, n, m, t in req_toc)
    + "</div>"
    + "".join(f'<a href="#{i}" data-spy="{i}">{t}</a>' for i, t in toc[4:])
    + "</nav>"
)

toolbar = """
<div class="toolbar" role="search">
  <input id="q" type="search" placeholder="검색: 경로, 필드, 오류 코드… (예: stop, 422, keys)" aria-label="명세 검색">
  <div class="filters" role="group" aria-label="메서드 필터">
    <button class="f active" data-f="ALL">전체 11</button>
    <button class="f" data-f="GET">GET</button>
    <button class="f" data-f="POST">POST</button>
    <button class="f" data-f="DELETE">DELETE</button>
  </div>
  <div id="count" class="count" aria-live="polite"></div>
</div>
"""

CSS = r"""
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
:root { interpolate-size: allow-keywords; --mono: 'JetBrains Mono', ui-monospace, 'SF Mono', Menlo, Consolas, monospace; }
html { scroll-behavior: smooth; scroll-padding-top: 24px; }
html.theme-dark {
  --bg: #0A0A0A; --surface: #141414; --surface-hover: #1C1C1C; --border: rgba(255,255,255,0.08);
  --text: #EDEDED; --text-secondary: #9a9a9a; --accent: #3b82f6; --accent-secondary: #8b5cf6;
  --positive: #10b981; --negative: #f43f5e; --warning: #f59e0b; --code-bg: #0f0f10;
}
html.theme-light {
  --bg: #FAFAF9; --surface: #FFFFFF; --surface-hover: #F5F5F4; --border: rgba(0,0,0,0.09);
  --text: #0f172a; --text-secondary: #64748b; --accent: #2563eb; --accent-secondary: #7c3aed;
  --positive: #059669; --negative: #e11d48; --warning: #b45309; --code-bg: #f4f4f5;
}
body {
  font-family: 'Noto Sans KR', 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.7; -webkit-font-smoothing: antialiased;
  transition: background .3s, color .3s; scrollbar-gutter: stable; word-break: keep-all; overflow-wrap: break-word;
}
h1,h2,h3,h4 { color: var(--text); letter-spacing: -0.03em; line-height: 1.15; text-wrap: balance; }
h1 { font-weight: 700; font-size: 3rem; }
h2 { font-weight: 600; font-size: 2rem; margin-bottom: 20px; }
h3 { font-weight: 500; font-size: 1.5rem; margin: 28px 0 12px; }
h4 { font-weight: 600; font-size: 1rem; margin: 18px 0 8px; color: var(--text-secondary); text-transform: none; }
body, p, li, td, th, span, label { font-weight: 400; }
p, li, td, th, span, label { color: var(--text); }
code { font-family: var(--mono); font-size: .88em; background: var(--code-bg); border: 1px solid var(--border); border-radius: 5px; padding: 1px 6px; color: var(--text); word-break: break-word; }
a { color: var(--accent); }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 24px; transition: box-shadow .2s; }
.card:hover { box-shadow: 0 0 0 1px var(--border), 0 8px 16px rgba(0,0,0,.08); }
.card h3 { font-size: 1.5rem; margin: 0 0 8px; }

@keyframes fadeInUp { from { opacity: 0; transform: translateY(24px); } to { opacity: 1; transform: translateY(0); } }
.animate { animation: fadeInUp .6s ease-out both; }
.animate.delay-1 { animation-delay: .1s; } .animate.delay-2 { animation-delay: .2s; }
.reveal { opacity: 0; transform: translateY(24px); transition: opacity .6s ease, transform .6s ease; }
.reveal.visible { opacity: 1; transform: translateY(0); }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } .reveal { opacity: 1; transform: none; } }

/* layout */
.layout { display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: 48px; max-width: 1280px; margin: 0 auto; padding: 32px 24px 96px; }
.toc { position: sticky; top: 24px; align-self: start; max-height: calc(100vh - 48px); overflow: auto; display: flex; flex-direction: column; gap: 2px; padding-right: 8px; }
.toc-title { font-size: .8rem; letter-spacing: .08em; color: var(--text-secondary); text-transform: uppercase; margin-bottom: 8px; }
.toc a { color: var(--text-secondary); text-decoration: none; font-size: .95rem; padding: 6px 10px; border-radius: 6px; border-left: 2px solid transparent; display: flex; gap: 8px; align-items: center; }
.toc a:hover { background: var(--surface-hover); color: var(--text); }
.toc a.on { color: var(--text); border-left-color: var(--accent); background: var(--surface); }
.toc-sub { display: flex; flex-direction: column; gap: 2px; margin: 2px 0 6px 10px; }
.toc-sub a { font-size: .88rem; }
.m { font-family: var(--mono); font-size: .62rem; font-weight: 600; padding: 1px 5px; border-radius: 4px; min-width: 44px; text-align: center; }
.m-GET, .method.m-GET { background: color-mix(in srgb, var(--positive) 18%, transparent); color: var(--positive); }
.m-POST, .method.m-POST { background: color-mix(in srgb, var(--accent) 18%, transparent); color: var(--accent); }
.m-DELETE, .method.m-DELETE { background: color-mix(in srgb, var(--negative) 18%, transparent); color: var(--negative); }
.sec { margin-bottom: 64px; }
.hero { margin-bottom: 64px; }
.hero h1 { margin: 14px 0 16px; }
.lead { font-size: 1.15rem; color: var(--text-secondary); max-width: 760px; }
.lead2 { color: var(--text-secondary); margin-bottom: 16px; }
.hero-tags { display: flex; gap: 8px; flex-wrap: wrap; }
.tag { display: inline-block; font-size: .75rem; font-weight: 500; padding: 2px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface); color: var(--text-secondary); }
.tag-ok { background: color-mix(in srgb, var(--positive) 16%, transparent); color: var(--positive); border-color: transparent; }
.tag-prop { background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent); border-color: transparent; }
.tag-warn { background: color-mix(in srgb, var(--warning) 20%, transparent); color: var(--warning); border-color: transparent; }
.legend { margin-top: 16px; font-size: .88rem; color: var(--text-secondary); display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 16px; margin: 28px 0; }
.stat { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 18px 20px; }
.stat-v { font-size: 2.25rem; font-weight: 700; letter-spacing: -0.03em; line-height: 1.1; }
.stat-l { color: var(--text-secondary); font-size: .88rem; margin-top: 4px; }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 24px; }
.grid3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 24px; margin-bottom: 20px; }
.plain { padding-left: 20px; margin: 12px 0; display: flex; flex-direction: column; gap: 8px; }
.plain.big li { font-size: 1rem; }
.note { color: var(--text-secondary); font-size: .92rem; margin: 8px 0 12px; }

/* callout */
.callout { border-left: 4px solid var(--warning); background: color-mix(in srgb, var(--warning) 10%, var(--surface)); border-radius: 8px; padding: 14px 18px; margin: 16px 0; display: flex; flex-direction: column; gap: 4px; }
.callout strong { font-weight: 600; }
.c-info { border-left-color: var(--accent); background: color-mix(in srgb, var(--accent) 9%, var(--surface)); }

/* toolbar */
.toolbar { position: sticky; top: 0; z-index: 50; display: flex; gap: 12px; flex-wrap: wrap; align-items: center; background: color-mix(in srgb, var(--bg) 88%, transparent); backdrop-filter: blur(10px); padding: 12px 0; margin-bottom: 24px; border-bottom: 1px solid var(--border); }
.toolbar input { flex: 1 1 280px; min-width: 200px; padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--text); font: inherit; }
.toolbar input:focus-visible, .f:focus-visible, .copy:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.filters { display: flex; gap: 6px; }
.f { padding: 8px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--text); font: inherit; font-size: .9rem; cursor: pointer; }
.f:hover { background: var(--surface-hover); }
.f.active { background: var(--accent); color: #fff; border-color: transparent; }
.count { color: var(--text-secondary); font-size: .88rem; }

/* tables */
.table-wrap { overflow-x: auto; margin: 12px 0 8px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }
table { border-collapse: collapse; width: 100%; font-size: .95rem; }
th { text-align: left; font-weight: 600; font-size: .85rem; color: var(--text-secondary); padding: 10px 14px; border-bottom: 1px solid var(--border); white-space: nowrap; }
td { padding: 10px 14px; border-bottom: 1px solid var(--border); vertical-align: top; }
tr:last-child td { border-bottom: none; }
tbody tr:hover { background: var(--surface-hover); }

/* endpoints */
.endpoint { margin-bottom: 16px; padding: 0; overflow: hidden; }
.endpoint summary { display: flex; align-items: center; gap: 12px; padding: 16px 20px; flex-wrap: wrap; }
.endpoint summary:hover { background: var(--surface-hover); }
.num { font-family: var(--mono); font-size: .8rem; color: var(--text-secondary); min-width: 22px; }
.method { font-family: var(--mono); font-size: .78rem; font-weight: 700; padding: 3px 9px; border-radius: 6px; }
.path { font-size: .95rem; background: transparent; border: none; padding: 0; font-weight: 500; }
.etitle { color: var(--text-secondary); margin-left: auto; font-size: .95rem; }
.ebody { padding: 4px 24px 24px; border-top: 1px solid var(--border); }
.endpoint[hidden], .searchable[hidden] { display: none; }
.hit { background: color-mix(in srgb, var(--warning) 35%, transparent); border-radius: 3px; }

/* code */
.code { position: relative; margin: 8px 0 12px; }
.code pre { background: var(--code-bg); border: 1px solid var(--border); border-radius: 8px; padding: 16px 18px; overflow-x: auto; font-size: .86rem; line-height: 1.6; }
.code code { background: transparent; border: none; padding: 0; font-size: inherit; word-break: normal; white-space: pre; }
.copy { position: absolute; top: 8px; right: 8px; font: inherit; font-size: .75rem; padding: 3px 10px; border-radius: 6px; border: 1px solid var(--border); background: var(--surface); color: var(--text-secondary); cursor: pointer; }
.copy:hover { color: var(--text); }

/* menu */
.viz-menu { position: fixed; top: 16px; right: 16px; z-index: 9999; }
.viz-menu-toggle { width: 44px; height: 44px; border-radius: 12px; background: var(--surface); border: 1px solid var(--border); color: var(--text); cursor: pointer; display: flex; align-items: center; justify-content: center; backdrop-filter: blur(12px); }
.viz-menu-toggle:hover { background: var(--surface-hover); }
.viz-menu-dropdown { position: absolute; top: 52px; right: 0; min-width: 200px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 8px; opacity: 0; visibility: hidden; transform: translateY(-8px); transition: all .2s; }
.viz-menu-dropdown.open { opacity: 1; visibility: visible; transform: translateY(0); }
.viz-menu-dropdown button { width: 100%; padding: 10px 14px; border: none; border-radius: 8px; background: transparent; color: var(--text); font-size: 14px; font-family: inherit; cursor: pointer; text-align: left; display: flex; align-items: center; gap: 10px; }
.viz-menu-dropdown button:hover { background: var(--surface-hover); }
.skip-to-content { position: absolute; top: -40px; left: 6px; background: var(--accent); color: white; padding: 8px 12px; text-decoration: none; border-radius: 4px; opacity: 0; pointer-events: none; z-index: 10000; }
.skip-to-content:focus { top: 6px; opacity: 1; pointer-events: auto; }
details { overflow: hidden; }
details summary { cursor: pointer; list-style: none; }
details summary::-webkit-details-marker { display: none; }

@media (max-width: 960px) {
  .layout { grid-template-columns: 1fr; gap: 24px; padding: 24px 16px 64px; }
  .toc { position: static; max-height: none; flex-direction: row; flex-wrap: wrap; gap: 6px; }
  .toc-title, .toc-sub { display: none; }
  .toc a { border: 1px solid var(--border); background: var(--surface); }
  h1 { font-size: 2.5rem; }
  .etitle { margin-left: 0; width: 100%; }
}
@media (max-width: 375px) { body { overflow-x: hidden; } .card { padding: 16px; } .ebody { padding: 4px 16px 20px; } }
@media print {
  body { background: white !important; color: black !important; }
  .viz-menu, .toolbar, .toc, .copy { display: none !important; }
  .layout { display: block; }
  .card, .endpoint { break-inside: avoid; box-shadow: none; }
  * { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
}
"""

JS = r"""
// === Menu ===
function toggleMenu() { var d = document.getElementById('vizMenuDropdown'); if (d) d.classList.toggle('open'); }
document.addEventListener('click', function (e) { if (!e.target.closest('.viz-menu')) { var d = document.getElementById('vizMenuDropdown'); if (d) d.classList.remove('open'); } });
document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { var d = document.getElementById('vizMenuDropdown'); if (d) d.classList.remove('open'); } });

// === Theme ===
var savedTheme = localStorage.getItem('viz-theme');
var currentTheme = savedTheme || (window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
function applyTheme(t) {
  document.documentElement.className = 'theme-' + t;
  document.getElementById('themeIcon').textContent = t === 'dark' ? '🌙' : '☀️';
  document.getElementById('themeLabel').textContent = t === 'dark' ? 'Dark' : 'Light';
  localStorage.setItem('viz-theme', t); currentTheme = t;
  if (typeof onThemeChange === 'function') onThemeChange();
}
function cycleTheme() { applyTheme(currentTheme === 'dark' ? 'light' : 'dark'); }
applyTheme(currentTheme);
function onThemeChange() {}

// === Scroll reveal ===
document.querySelectorAll('[data-reveal]').forEach(function (el) { el.classList.add('reveal'); });
var revealObserver = new IntersectionObserver(function (entries) {
  entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('visible'); revealObserver.unobserve(e.target); } });
}, { threshold: 0.15 });
document.querySelectorAll('.reveal').forEach(function (el) { revealObserver.observe(el); });

// === Counters ===
function animateCounters() {
  document.querySelectorAll('[data-count]').forEach(function (el) {
    if (el.dataset.counted) return; el.dataset.counted = '1';
    var target = parseFloat(el.dataset.count), start = performance.now(), duration = 900;
    (function tick(now) {
      var p = Math.min((now - start) / duration, 1), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(target * eased).toLocaleString();
      if (p < 1) requestAnimationFrame(tick);
    })(start);
  });
}
var counterEl = document.querySelector('[data-count]');
if (counterEl) {
  var cObs = new IntersectionObserver(function (entries) { entries.forEach(function (e) { if (e.isIntersecting) { animateCounters(); cObs.disconnect(); } }); }, { threshold: 0.3 });
  cObs.observe(counterEl);
}

// === PNG ===
async function downloadImage() {
  var menu = document.querySelector('.viz-menu'); menu.style.display = 'none';
  try {
    var url = await htmlToImage.toPng(document.body, { quality: 1, pixelRatio: 2 });
    var a = document.createElement('a'); a.href = url; a.download = 'backend-api-spec.png'; a.click();
  } catch (e) { console.error('Download failed:', e); }
  menu.style.display = '';
}

// === Copy code ===
function copyCode(btn) {
  var text = btn.parentNode.querySelector('code').textContent;
  var done = function () { var old = btn.textContent; btn.textContent = '복사됨'; setTimeout(function () { btn.textContent = old; }, 1200); };
  if (navigator.clipboard) { navigator.clipboard.writeText(text).then(done); }
  else { var ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); done(); }
}

// === Search + method filter ===
var activeMethod = 'ALL';
function applyFilter() {
  var q = document.getElementById('q').value.trim().toLowerCase();
  var shownEndpoints = 0;
  document.querySelectorAll('.searchable').forEach(function (el) {
    var isEndpoint = el.classList.contains('endpoint');
    var methodOk = !isEndpoint || activeMethod === 'ALL' || el.dataset.method === activeMethod;
    var textOk = !q || el.textContent.toLowerCase().indexOf(q) !== -1;
    // 메서드 필터가 켜져 있으면 요청 밖의 항목은 그대로 둔다
    var visible = methodOk && textOk;
    el.hidden = !visible;
    if (isEndpoint && visible) shownEndpoints++;
    if (isEndpoint && visible && q) el.open = true;
  });
  document.getElementById('count').textContent = (q || activeMethod !== 'ALL') ? ('요청 ' + shownEndpoints + '개 표시') : '';
}
document.getElementById('q').addEventListener('input', applyFilter);
document.querySelectorAll('.f').forEach(function (b) {
  b.addEventListener('click', function () {
    document.querySelectorAll('.f').forEach(function (x) { x.classList.remove('active'); });
    b.classList.add('active'); activeMethod = b.dataset.f; applyFilter();
  });
});

// === Scroll spy ===
var spyLinks = {};
document.querySelectorAll('[data-spy]').forEach(function (a) { spyLinks[a.dataset.spy] = a; });
var spyObserver = new IntersectionObserver(function (entries) {
  entries.forEach(function (e) {
    if (e.isIntersecting && spyLinks[e.target.id]) {
      Object.keys(spyLinks).forEach(function (k) { spyLinks[k].classList.remove('on'); });
      spyLinks[e.target.id].classList.add('on');
    }
  });
}, { rootMargin: '-20% 0px -70% 0px' });
Object.keys(spyLinks).forEach(function (id) { var el = document.getElementById(id); if (el) spyObserver.observe(el); });
"""

PAGE = f"""<!DOCTYPE html>
<html lang="ko" class="theme-dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>백엔드 API 명세 · parser-router · 2026-12-19</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&amp;display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;600;700&amp;display=swap" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/html-to-image@1.11.11/dist/html-to-image.js"></script>
<style>{CSS}</style>
</head>
<body>
<a href="#main-content" class="skip-to-content">본문으로 건너뛰기</a>
<div class="viz-menu">
  <button class="viz-menu-toggle" onclick="toggleMenu()" aria-label="메뉴">
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="3" y1="5" x2="17" y2="5"/><line x1="3" y1="10" x2="17" y2="10"/><line x1="3" y1="15" x2="17" y2="15"/></svg>
  </button>
  <div class="viz-menu-dropdown" id="vizMenuDropdown">
    <button onclick="cycleTheme()"><span id="themeIcon">🌙</span><span id="themeLabel">Dark</span></button>
    <button onclick="downloadImage()"><span>📥</span><span>PNG로 저장</span></button>
    <button onclick="window.print()"><span>🖨️</span><span>인쇄 / PDF</span></button>
  </div>
</div>
<div class="layout">
{sidebar}
<main id="main-content">
{hero}
{toolbar}
{premise}
{mapping}
{common}
{requests_sec}
{status_sec}
{limits_sec}
{ops_sec}
{security_sec}
{open_sec}
</main>
</div>
<script>{JS}</script>
</body>
</html>
"""

with open(OUT, "w", encoding="utf-8") as f:
    f.write(PAGE)
print("written", OUT, len(PAGE))
