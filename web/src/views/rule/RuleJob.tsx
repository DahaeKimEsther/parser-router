import { useEffect, useState } from 'react'
import { type Api, deleteJobAndUnusedUpload, isSettled, type JobEvent, type JobState, pollJob, type PollFailure, resumeJob, type RuleResult } from '../../api'
import { DOCS_HREF, rulePagesHref } from '../../route'
import { groupEvents, JOB_DELETE_WARNING, money, questionLabel, rate, ruleText, savingsText, STATUS_LABEL } from '../../rule'
import { DeleteButton } from './DeleteButton'
import { JobTag } from './JobTag'
import { StepHeader } from './StepHeader'
import { messageOf, useLoad } from './useLoad'

/**
 * ② 진행과 ③ 결과. 작업 번호가 바뀌면 부모가 key로 새로 만든다.
 * 작업은 서버에서 돌고 상태와 기록도 서버에 있어, 다른 화면에 다녀오면 처음부터 다시 읽어 이어 보인다.
 */
export function RuleJob({ api, jobId }: { api: Api; jobId: string }) {
  const [job, setJob] = useState<JobState | null>(null)
  const [error, setError] = useState<{ message: string; failure: PollFailure } | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [round, setRound] = useState(0) // 이어하거나 '다시 시도'를 누르면 다시 묻기 시작한다
  const [deleted, setDeleted] = useState<'with-pdf' | 'job-only' | null>(null)

  useEffect(() => {
    const leave = new AbortController()
    void pollJob(
      api,
      jobId,
      leave.signal,
      (state) => {
        setJob(state)
        setError(null)
      },
      (e, failure) => setError({ message: messageOf(e), failure }),
    )
    return () => leave.abort()
  }, [api, jobId, round])

  if (deleted) {
    return (
      <>
        <h1>지웠습니다</h1>
        <p>{deleted === 'with-pdf' ? '결과와 올린 PDF를 서버에서 지웠습니다.' : '결과를 지웠습니다. 올린 PDF는 다른 작업도 쓰고 있어 남겼습니다.'}</p>
        <a href={DOCS_HREF}>← 내 문서</a>
      </>
    )
  }

  const pollError = error && (
    <div className="rule-step" role="alert">
      <p className="error">{error.failure === 'lost' ? '서버에 연결할 수 없습니다.' : error.message}</p>
      {error.failure === 'retry' && <p className="note">계속 다시 묻고 있습니다.</p>}
      {error.failure === 'lost' && (
        <button
          type="button"
          onClick={() => {
            setError(null)
            setRound((r) => r + 1)
          }}
        >
          다시 시도
        </button>
      )}
    </div>
  )
  if (!job) {
    return (
      <>
        <StepHeader />
        {pollError ?? <p className="muted">진행 상황을 읽는 중…</p>}
      </>
    )
  }

  const { status, progress } = job
  const stop = async () => {
    setActionError(null)
    try {
      await api.stop(jobId)
      setJob((j) => j && !isSettled(j.status) ? { ...j, status: 'stopping' } : j)
    } catch (e) {
      setActionError(messageOf(e))
    }
  }

  return (
    <>
      {/* 끝난 결과를 볼 때는 단계 표시가 필요 없다. */}
      <StepHeader step={status === 'finished' ? undefined : 2} />
      <div className="rule-head">
        <h1>{STATUS_LABEL[status]}</h1>
        <JobTag jobId={jobId} />
      </div>
      {pollError}
      <section className="rule-step">
        <dl className="facts">
          <div>
            <dt>반복</dt>
            <dd>
              {progress.iteration} / 최대 {progress.max_iterations}
            </dd>
          </div>
          <div>
            <dt>이번 반복의 쪽</dt>
            <dd>
              {progress.page} / {progress.pages}
            </dd>
          </div>
          <div>
            <dt>지금까지 쓴 비용 (질문 만들기 제외)</dt>
            <dd>{money(progress.spent_usd)}</dd>
          </div>
        </dl>
        {!isSettled(status) && (
          <>
            <progress max={progress.pages} value={progress.page} aria-label="이번 반복에서 처리한 쪽" />
            <p>
              <button type="button" disabled={status === 'stopping'} onClick={() => void stop()}>
                중단
              </button>{' '}
              <span className="note">지금 처리 중인 쪽은 끝까지 하고 멈춥니다. 그 쪽의 비용은 나갑니다.</span>
            </p>
            <p className="note">다른 화면에 가도 서버에서 계속 진행합니다. 내 문서에서 다시 들어올 수 있습니다.</p>
          </>
        )}
        {job.error && <p className="error" role="alert">{job.error}</p>}
        {status === 'failed' && (
          <p className="note">
            문의 번호 <JobTag jobId={jobId} />
          </p>
        )}
        {actionError && <p className="error" role="alert">{actionError}</p>}
      </section>

      {status === 'finished' && <Result api={api} jobId={jobId} />}
      {(status === 'stopped' || status === 'failed') && (
        <>
          <Resume
            api={api}
            job={job}
            onResumed={() => {
              setJob({ ...job, status: 'queued', error: undefined })
              setRound((r) => r + 1)
            }}
          />
          <p>
            <a href={rulePagesHref(jobId)}>지금까지 처리한 쪽 보기</a>
          </p>
        </>
      )}

      <EventLog events={job.events} active={!isSettled(status)} />

      {isSettled(status) && (
        <section className="rule-step">
          <h2>지우기</h2>
          <DeleteButton
            label="이 문서 지우기"
            confirmText={JOB_DELETE_WARNING}
            onDelete={async () => setDeleted((await deleteJobAndUnusedUpload(api, jobId, job.upload_id)) ? 'with-pdf' : 'job-only')}
          />
        </section>
      )}
    </>
  )
}

/** 진행과정. 오래된 것이 위이고, 반복마다 접는다. 처음에는 지금 반복만 펼치고, 사용자가 열고 닫은 것은 새 이벤트가 와도 그대로 둔다. */
function EventLog({ events, active }: { events: JobEvent[]; active: boolean }) {
  const [toggled, setToggled] = useState<Record<string, boolean>>({})
  const groups = groupEvents(events, active)
  return (
    <section className="rule-step">
      <h2>진행과정</h2>
      {groups.length === 0 && <p className="muted">아직 없습니다.</p>}
      {groups.length > 0 && (
        <div className="rule-events">
          {groups.map((g) => {
            const open = toggled[g.key] ?? g.current
            return (
              <details key={g.key} open={open}>
                {/* 열림은 이 상태로만 정한다. toggle 이벤트는 코드가 open을 바꿔도 나서, 사용자가 누른 것만 summary 클릭으로 받는다. */}
                <summary
                  onClick={(e) => {
                    e.preventDefault()
                    setToggled((t) => ({ ...t, [g.key]: !open }))
                  }}
                >
                  {g.title}
                </summary>
                <ul>
                  {g.lines.map((line) => (
                    <li key={line.key}>
                      <LineText text={line.text} strong={line.strong} />
                    </li>
                  ))}
                </ul>
              </details>
            )
          })}
        </div>
      )}
    </section>
  )
}

/** text에서 strong 부분만 굵게 보인다. */
function LineText({ text, strong }: { text: string; strong?: string }) {
  const at = strong ? text.indexOf(strong) : -1
  if (!strong || at < 0) return text
  return (
    <>
      {text.slice(0, at)}
      <strong>{strong}</strong>
      {text.slice(at + strong.length)}
    </>
  )
}

function Resume({ api, job, onResumed }: { api: Api; job: JobState; onResumed: () => void }) {
  const [amount, setAmount] = useState<number | null>(null) // 서버가 알려 준 지금 추정 비용
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // 금액을 확인하기 전에는 0으로 불러 금액만 받는다. 확인한 뒤에도 그사이 올랐으면 새 금액을 다시 확인받는다.
  const resume = async () => {
    setBusy(true)
    setError(null)
    try {
      const current = await resumeJob(api, job.job_id, amount ?? 0)
      if (current == null) return onResumed()
      setAmount(current)
    } catch (e) {
      setError(messageOf(e))
    }
    setBusy(false)
  }

  return (
    <section className="rule-step">
      <h2>이어하기</h2>
      <p>저장된 쪽은 건너뛰고 나머지만 합니다.</p>
      {amount != null && (
        <p>
          총 비용은 <strong>{money(amount)}</strong>이고, 지금까지 {money(job.progress.spent_usd)}를 소요하였습니다. 지금까지 처리한 쪽에 대해 비용을 다시
          내지 않지만, 규칙을 찾을 때 중단하여 규칙을 찾는 횟수가 늘거나(규칙찾기 최대 {job.max_iterations}번) 질문을 새로 만들면 비용이 더 들 수
          있습니다. 질문을 새로 만드는 비용은 미리 알 수 없어 총 비용에 넣지 않았습니다.
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <button type="button" className="primary" disabled={busy} onClick={() => void resume()}>
        {busy ? '확인하는 중…' : amount == null ? '이어할 비용 보기' : `${money(amount)}를 확인했고, 이어합니다`}
      </button>
    </section>
  )
}

function Result({ api, jobId }: { api: Api; jobId: string }) {
  const { data: r, error } = useLoad(jobId, (signal) => api.result(jobId, signal))
  if (error) return <p className="error" role="alert">{error}</p>
  if (!r) return <p className="muted">결과를 읽는 중…</p>
  return (
    <section className="rule-step">
      <h2>결과</h2>
      <p className="rule-headline">
        {r.found ? `비싼 파서만 쓸 때보다 ${savingsText(r.savings)}` : '허용 오차 안에 드는 규칙을 찾지 못했습니다.'}
      </p>
      {r.found && r.rules.length > 0 && (
        <p>
          ‘{r.cheap}’를 기본적으로 사용하되 Jev로 아래 규칙을 충족하는 페이지에 ‘{r.expensive}’를 사용하시면 비용을 절감할 수 있습니다.
        </p>
      )}
      {r.found ? <Rules r={r} /> : <p>이유: {r.reason}</p>}
      {!r.found && r.closest && <Closest r={r} near={r.closest} />}
      <p className="note">
        {r.note} 더한 질문: {r.questions_added}개. 질문을 많이 더할수록 이 샘플에만 맞는 규칙일 수 있습니다.
      </p>
      <table className="rule-table">
        <thead>
          <tr>
            <th>방법 (샘플 {r.pages}쪽)</th>
            <th className="num">비용</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>비싼 파서({r.expensive})만</td>
            <td className="num">{money(r.cost_expensive_only)}</td>
          </tr>
          <tr>
            <td>저렴한 파서({r.cheap})만</td>
            <td className="num">{money(r.cost_cheap_only)}</td>
          </tr>
          <tr>
            <td>찾은 규칙대로</td>
            <td className="num">{money(r.cost_with_rule)}</td>
          </tr>
        </tbody>
      </table>
      <p className="note">‘찾은 규칙대로’는 규칙을 새로 적용할 때의 비용입니다. 규칙을 찾는 데 든 비용은 넣지 않았습니다.</p>
      <dl className="facts">
        <div>
          <dt>비싼 파서로 보낸 쪽</dt>
          <dd>{r.sent == null ? '-' : `${r.sent} / ${r.pages}`}</dd>
        </div>
        <div>
          <dt>규칙을 쓴 뒤 평균 차이</dt>
          <dd>
            {rate(r.mean_difference)} (허용 오차 {rate(r.tolerance)})
          </dd>
        </div>
        <div>
          <dt>반복</dt>
          <dd>{r.iterations}번</dd>
        </div>
        <div>
          <dt>끝난 이유</dt>
          <dd>{r.stop_reason}</dd>
        </div>
        <div>
          <dt>규칙 찾는 데 든 Jev / 질문 만들기 비용</dt>
          <dd>
            {money(r.jev_usd)} / {money(r.question_gen_usd)}
          </dd>
        </div>
      </dl>
      <p>
        <a className="rule-btn primary" href={rulePagesHref(jobId)}>페이지 별로 두 파서가 어떻게 다른지 보기</a>
      </p>
    </section>
  )
}

function Closest({ r, near }: { r: RuleResult; near: NonNullable<RuleResult['closest']> }) {
  return (
    <div className="rule-found">
      <h3>가장 가까웠던 규칙 (허용 오차 미달)</h3>
      <ul>
        {near.rules.map((rule) => (
          <li key={rule.question}>{ruleText(rule, r.added_questions)}</li>
        ))}
      </ul>
      <p>
        {near.sent} / {r.pages}쪽을 {r.expensive}으로 보내면 평균 차이는 {rate(near.mean_difference)}입니다(허용 오차 {rate(r.tolerance)}). 비용은{' '}
        {money(near.cost_with_rule)}로, {r.expensive}만 쓸 때보다 {savingsText(near.savings)}입니다.
      </p>
      <p className="note">기준을 넘지 못한 후보라 그대로 쓰기 전에 페이지 비교로 확인하세요.</p>
    </div>
  )
}

function Rules({ r }: { r: RuleResult }) {
  return (
    <div className="rule-found">
      <h3>발견한 규칙</h3>
      {r.rules.length ? (
        <>
          <p>
            ‘{r.cheap}’에서 아래 기준 충족 시 ‘{r.expensive}’으로 처리
          </p>
          <ul>
            {r.rules.map((rule) => (
              <li key={rule.question}>{ruleText(rule, r.added_questions)}</li>
            ))}
          </ul>
        </>
      ) : (
        <p>모든 쪽을 저렴한 파서({r.cheap})로 끝내도 허용 오차 안입니다.</p>
      )}
      {r.added_questions.length > 0 && (
        <>
          <h4>새로 더한 질문 {r.added_questions.length}개</h4>
          <ul>
            {r.added_questions.map((q) => (
              <li key={q.id}>{questionLabel(q.id, r.added_questions)}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
