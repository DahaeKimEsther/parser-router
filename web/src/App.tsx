import { useEffect, useState } from 'react'
import { DATA_ROOT, type EvalData, IS_SAMPLE, latestOnly, loadRunData, loadRuns, pickRun, runBase } from './data'
import { DOCS_HREF, EVAL_HREF, type EvalRoute, isRuleRoute, pagesHref, replaceRunParam, useRoute, useRunParam } from './route'
import { EMPTY_DRAFT } from './rule'
import type { RunEntry } from './types'
import { PageDetailView } from './views/PageDetailView'
import { PageListView } from './views/PageListView'
import { RuleApp } from './views/rule/RuleApp'
import { SummaryView } from './views/SummaryView'

type RunsState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'missing' }
  | { status: 'ready'; runs: RunEntry[]; skipped: string[] }

/** 실행 하나의 파일. runId로 지금 고른 실행의 것인지 가린다. 고른 실행과 다르면 읽는 중으로 본다. */
type DataState =
  | { status: 'error'; runId: string; message: string }
  | { status: 'ready'; runId: string; data: EvalData }

// 실행 파일 읽기. 마지막으로 고른 실행의 응답만 받는다.
const loadLatestRun = latestOnly(loadRunData)

const errorMessage = (e: unknown) => (e instanceof Error ? e.message : String(e))

function RunSelect({ runs, selected, onSelect }: { runs: RunEntry[]; selected: RunEntry; onSelect: (id: string) => void }) {
  return (
    <label className="run-select">
      <span className="note">실험</span>
      <select value={selected.id} onChange={(e) => onSelect(e.target.value)}>
        {runs.map((r) => (
          <option key={r.id} value={r.id}>
            {r.label} ({r.id})
          </option>
        ))}
      </select>
    </label>
  )
}

function MissingRuns() {
  return (
    <section>
      <h1>실행 결과가 없습니다</h1>
      <p>
        {DATA_ROOT}/runs.json이 없습니다. pipeline에서 <code>parser-router-eval report</code>를 실행하면{' '}
        <code>data/output/eval/runs.json</code>과 <code>runs/&lt;실행&gt;/</code> 폴더가 생깁니다.
      </p>
      <p className="note">형식은 docs/output-format.md를 보세요.</p>
    </section>
  )
}

export default function App() {
  const route = useRoute()
  // 입력하던 새 문서의 조건. 다른 화면에 다녀와도 남도록 여기에 둔다(메모리에만 있어 새로고침하면 사라진다).
  const [draft, setDraft] = useState(EMPTY_DRAFT)
  return isRuleRoute(route) ? <RuleApp route={route} draft={draft} setDraft={setDraft} /> : <EvalApp route={route} />
}

function EvalApp({ route }: { route: EvalRoute }) {
  const [runParam, selectRun] = useRunParam()
  const [runsState, setRunsState] = useState<RunsState>({ status: 'loading' })
  const [dataState, setDataState] = useState<DataState | null>(null)

  useEffect(() => {
    loadRuns()
      .then((loaded) => setRunsState(loaded ? { status: 'ready', ...loaded } : { status: 'missing' }))
      .catch((e: unknown) => setRunsState({ status: 'error', message: errorMessage(e) }))
  }, [])

  const runs = runsState.status === 'ready' ? runsState.runs : []
  const selected = pickRun(runs, runParam)

  useEffect(() => {
    if (!selected) return
    // 기본 실행을 골랐으면 주소에도 남긴다(새로고침·공유해도 같은 실행).
    replaceRunParam(selected.id)
    loadLatestRun(selected, (r) =>
      setDataState(
        r.ok
          ? { status: 'ready', runId: selected.id, data: r.value }
          : { status: 'error', runId: selected.id, message: errorMessage(r.error) },
      ),
    )
    // selected는 같은 runs 배열의 같은 객체라 실행을 바꿀 때만 달라진다.
  }, [selected])

  // 고른 실행의 파일만 보여 준다. 실행을 바꾼 직후 옛 실행의 데이터가 섞여 보이지 않게 한다.
  const current = selected && dataState?.runId === selected.id ? dataState : null
  const ready = selected && current?.status === 'ready' ? { run: selected, ...current.data } : null
  const base = selected ? runBase(selected) : DATA_ROOT

  return (
    <>
      <header className="topbar">
        <a href={EVAL_HREF} className="brand">
          parser-router 결과
        </a>
        <nav>
          <a href={EVAL_HREF} className={route.view === 'summary' ? 'active' : undefined}>
            요약
          </a>
          <a href={pagesHref('all')} className={route.view !== 'summary' ? 'active' : undefined}>
            페이지
          </a>
          <a href={DOCS_HREF}>내 문서</a>
        </nav>
        {selected && <RunSelect runs={runs} selected={selected} onSelect={(id) => selectRun(id, route)} />}
        {IS_SAMPLE && (
          <span className="sample-badge" title="web/public/sample/의 가짜 데이터입니다">
            가짜 데이터
          </span>
        )}
      </header>

      <main>
        {runsState.status === 'loading' && <p className="muted">{DATA_ROOT}/runs.json을 읽는 중…</p>}
        {runsState.status === 'error' && <p className="error">{runsState.message}</p>}
        {runsState.status === 'missing' && <MissingRuns />}
        {runsState.status === 'ready' && runsState.skipped.length > 0 && (
          <p className="error">
            runs.json에서 path가 runs/&lt;id&gt; 형식이 아닌 실행을 뺐습니다: {runsState.skipped.join(', ')}
          </p>
        )}
        {runsState.status === 'ready' && !selected && <p className="muted">runs.json에 쓸 수 있는 실행이 없습니다.</p>}
        {selected && !current && <p className="muted">{base}에서 결과를 읽는 중…</p>}
        {current?.status === 'error' && <p className="error">{current.message}</p>}
        {ready && route.view === 'summary' && <SummaryView summary={ready.summary} run={ready.run} />}
        {ready && route.view === 'pages' && <PageListView pages={ready.pages} group={route.group} />}
        {ready && route.view === 'page' && <PageDetailView pages={ready.pages} id={route.id} base={base} />}
      </main>
    </>
  )
}
