import { type Dispatch, type ReactNode, type SetStateAction, useMemo, useState } from 'react'
import { type Api, createApi, type ParserList } from '../../api'
import { DOCS_HREF, type RuleRoute } from '../../route'
import type { Draft } from '../../rule'
import { Balance } from './Balance'
import { MockRunNotice } from './MockRunNotice'
import { MyDocs } from './MyDocs'
import { RuleJob } from './RuleJob'
import { RulePageDetail } from './RulePageDetail'
import { RulePages } from './RulePages'
import { RuleStart } from './RuleStart'
import { useLoad } from './useLoad'

// 접속 코드만 탭을 닫을 때까지 둔다. 문서 목록과 입력은 브라우저에 저장하지 않는다.
const CODE_KEY = 'parser-router-access-code'

export interface DraftProps {
  draft: Draft
  setDraft: Dispatch<SetStateAction<Draft>>
}

/** 내 문서와 문서 하나의 화면들. 서버를 쓰므로 접속 코드를 먼저 받는다. 메뉴 탭은 두지 않는다. */
export function RuleApp({ route, ...draftProps }: { route: RuleRoute } & DraftProps) {
  const [code, setCode] = useState(() => sessionStorage.getItem(CODE_KEY))
  const [rejected, setRejected] = useState(false)

  const enter = (value: string) => {
    sessionStorage.setItem(CODE_KEY, value)
    setRejected(false)
    setCode(value)
  }
  const reject = () => {
    sessionStorage.removeItem(CODE_KEY)
    setRejected(true)
    setCode(null)
  }

  if (code) return <Entered key={code} code={code} onReject={reject} route={route} {...draftProps} />
  return (
    <>
      <TopBar />
      <main>
        <CodeForm rejected={rejected} onEnter={enter} />
      </main>
    </>
  )
}

function TopBar({ children }: { children?: ReactNode }) {
  return (
    <header className="topbar">
      <a href={DOCS_HREF} className="brand logo">
        {/* 한 줄로 들어온 페이지가 두 파서로 갈라지는 모양 */}
        <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
          <rect width="32" height="32" rx="8" fill="var(--accent)" />
          <path d="M7 16h6c5 0 5-7 11-7M13 16c5 0 5 7 11 7" fill="none" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
          <circle cx="7.5" cy="16" r="2.5" fill="#fff" />
          <circle cx="24.5" cy="9" r="2.5" fill="#fff" />
          <circle cx="24.5" cy="23" r="3" fill="var(--accent)" stroke="#fff" strokeWidth="2" />
        </svg>
        <span>
          parser<em>router</em>
        </span>
      </a>
      {children}
    </header>
  )
}

function CodeForm({ rejected, onEnter }: { rejected: boolean; onEnter: (code: string) => void }) {
  const [value, setValue] = useState('')
  const [badChars, setBadChars] = useState(false)
  return (
    <form
      className="rule-step"
      onSubmit={(e) => {
        e.preventDefault()
        const code = value.trim()
        // HTTP 헤더로 보내므로 한글 등은 쓸 수 없다.
        const ok = /^[\x21-\x7e]+$/.test(code)
        setBadChars(!ok)
        if (ok) onEnter(code)
      }}
    >
      <h1>접속 코드를 넣어 주세요</h1>
      <p className="note">초대받을 때 받은 코드입니다. 이 탭을 닫으면 지워집니다.</p>
      <div className="rule-row">
        <input type="text" className="secret" aria-label="접속 코드" autoComplete="off" spellCheck={false} value={value} onChange={(e) => setValue(e.target.value)} />
        <button type="submit" className="primary" disabled={!value.trim()}>
          들어가기
        </button>
      </div>
      {rejected && !badChars && <p className="error" role="alert">접속 코드가 맞지 않습니다. 다시 넣어 주세요.</p>}
      {badChars && <p className="error" role="alert">접속 코드는 빈칸 없는 영문, 숫자, 기호만 쓸 수 있습니다.</p>}
    </form>
  )
}

function Entered({ code, onReject, route, draft, setDraft }: { code: string; onReject: () => void; route: RuleRoute } & DraftProps) {
  // onReject는 그릴 때마다 새 함수지만 하는 일이 같아, 코드가 바뀔 때만 새로 만든다.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  const api = useMemo(() => createApi(code, onReject), [code])
  const [attempt, setAttempt] = useState(0)
  const { data: list, error } = useLoad(`parsers:${attempt}`, () => api.parsers())

  return (
    <>
      <TopBar>
        <Balance api={api} screen={JSON.stringify(route)} />
      </TopBar>
      <main>
        {error ? (
          <>
            <p className="error" role="alert">{error}</p>
            <button type="button" onClick={() => setAttempt(attempt + 1)}>
              다시 시도
            </button>
          </>
        ) : !list ? (
          <p className="muted">서버에 연결하는 중…</p>
        ) : (
          <>
            <MockRunNotice engine={list.engine} />
            <RuleView api={api} list={list} route={route} draft={draft} setDraft={setDraft} />
          </>
        )}
      </main>
    </>
  )
}

function RuleView({ api, list, route, draft, setDraft }: { api: Api; list: ParserList; route: RuleRoute } & DraftProps) {
  switch (route.view) {
    case 'rule-docs':
      return <MyDocs api={api} />
    case 'rule-new':
      return <RuleStart api={api} list={list} draft={draft} setDraft={setDraft} />
    case 'rule-job':
      return <RuleJob key={route.jobId} api={api} jobId={route.jobId} />
    case 'rule-pages':
      return <RulePages api={api} jobId={route.jobId} filter={route.filter} />
    case 'rule-page':
      return <RulePageDetail api={api} jobId={route.jobId} pageId={route.pageId} />
  }
}
