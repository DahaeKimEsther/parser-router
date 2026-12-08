import { useEffect, useState } from 'react'
import { DATA_BASE, type EvalData, IS_SAMPLE, loadEvalData } from './data'
import { pagesHref, useRoute } from './route'
import { PageDetailView } from './views/PageDetailView'
import { PageListView } from './views/PageListView'
import { SummaryView } from './views/SummaryView'

type LoadState = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; data: EvalData }

export default function App() {
  const route = useRoute()
  const [state, setState] = useState<LoadState>({ status: 'loading' })

  useEffect(() => {
    loadEvalData()
      .then((data) => setState({ status: 'ready', data }))
      .catch((e: unknown) => setState({ status: 'error', message: e instanceof Error ? e.message : String(e) }))
  }, [])

  return (
    <>
      <header className="topbar">
        <a href="#/" className="brand">
          parser-router 결과
        </a>
        <nav>
          <a href="#/" className={route.view === 'summary' ? 'active' : undefined}>
            요약
          </a>
          <a href={pagesHref('all')} className={route.view !== 'summary' ? 'active' : undefined}>
            페이지
          </a>
        </nav>
        {IS_SAMPLE && (
          <span className="sample-badge" title="web/public/sample/의 가짜 데이터입니다">
            가짜 데이터
          </span>
        )}
      </header>

      <main>
        {state.status === 'loading' && <p className="muted">{DATA_BASE}에서 결과를 읽는 중…</p>}
        {state.status === 'error' && <p className="error">{state.message}</p>}
        {state.status === 'ready' && route.view === 'summary' && <SummaryView summary={state.data.summary} />}
        {state.status === 'ready' && route.view === 'pages' && (
          <PageListView pages={state.data.pages} group={route.group} />
        )}
        {state.status === 'ready' && route.view === 'page' && (
          <PageDetailView pages={state.data.pages} id={route.id} />
        )}
      </main>
    </>
  )
}
