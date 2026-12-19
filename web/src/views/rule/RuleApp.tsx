import { type Dispatch, type SetStateAction, useMemo, useState } from 'react'
import { type Api, createApi, type ParserList } from '../../api'
import type { RuleRoute } from '../../route'
import type { Draft } from '../../rule'
import { FakeEngineNotice } from './FakeEngineNotice'
import { RuleJob } from './RuleJob'
import { RulePageDetail } from './RulePageDetail'
import { RulePages } from './RulePages'
import { RuleStart } from './RuleStart'
import { useLoad } from './useLoad'

// 접속 코드만 탭을 닫을 때까지 둔다. API 키는 어떤 저장소에도 두지 않는다.
const CODE_KEY = 'parser-router-access-code'

export interface DraftProps {
  draft: Draft
  setDraft: Dispatch<SetStateAction<Draft>>
}

/** 규칙 찾기 화면 전체. 서버를 쓰므로 접속 코드를 먼저 받는다. */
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

  return (
    <>
      <header className="topbar">
        <a href="#/rule" className="brand">
          parser-router 규칙 찾기
        </a>
        <nav>
          <a href="#/rule" className={route.view === 'rule' ? 'active' : undefined}>
            새로 찾기
          </a>
          <a href="#/">평가 결과</a>
        </nav>
      </header>
      <main>{code ? <Entered key={code} code={code} onReject={reject} route={route} {...draftProps} /> : <CodeForm rejected={rejected} onEnter={enter} />}</main>
    </>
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

  if (error) {
    return (
      <>
        <p className="error" role="alert">{error}</p>
        <button type="button" onClick={() => setAttempt(attempt + 1)}>
          다시 시도
        </button>
      </>
    )
  }
  if (!list) return <p className="muted">서버에 연결하는 중…</p>
  return (
    <>
      <FakeEngineNotice engine={list.engine} />
      <RuleView api={api} list={list} route={route} draft={draft} setDraft={setDraft} />
    </>
  )
}

function RuleView({ api, list, route, draft, setDraft }: { api: Api; list: ParserList; route: RuleRoute } & DraftProps) {
  switch (route.view) {
    case 'rule':
      return <RuleStart api={api} list={list} draft={draft} setDraft={setDraft} />
    case 'rule-job':
      return <RuleJob key={route.jobId} api={api} list={list} jobId={route.jobId} draft={draft} setDraft={setDraft} />
    case 'rule-pages':
      return <RulePages api={api} jobId={route.jobId} filter={route.filter} />
    case 'rule-page':
      return <RulePageDetail api={api} jobId={route.jobId} pageId={route.pageId} />
  }
}
