import { useEffect, useState } from 'react'
import { type Api, deleteJobAndUnusedUpload, isSettled, type JobSummary, type Me, POLL_MS } from '../../api'
import { NEW_DOC_HREF, ruleJobHref, rulePagesHref } from '../../route'
import { type DocAction, docActions, docTitle, JOB_DELETE_WARNING, money, shortTime, STATUS_LABEL } from '../../rule'
import { DeleteButton } from './DeleteButton'
import { JobTag } from './JobTag'
import { messageOf } from './useLoad'

const LINKS: Record<Exclude<DocAction, 'delete'>, { label: string; href: (jobId: string) => string }> = {
  progress: { label: '진행 보기', href: ruleJobHref },
  resume: { label: '이어하기', href: ruleJobHref },
  result: { label: '결과 보기', href: ruleJobHref },
  pages: { label: '페이지 별 비교', href: (jobId) => rulePagesHref(jobId) },
}

/** 첫 화면. 목록은 서버(GET /api/jobs)에서 받고 브라우저에는 저장하지 않는다. */
export function MyDocs({ api }: { api: Api }) {
  const [jobs, setJobs] = useState<JobSummary[] | null>(null)
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [round, setRound] = useState(0) // 늘리면 다시 읽는다

  useEffect(() => {
    const leave = new AbortController()
    Promise.all([api.jobs(leave.signal), api.me(leave.signal)]).then(
      ([j, m]) => {
        if (leave.signal.aborted) return
        setJobs(j)
        setMe(m)
        setError(null)
      },
      (e: unknown) => leave.signal.aborted || setError(messageOf(e)),
    )
    return () => leave.abort()
  }, [api, round])

  // 도는 작업이 있으면 상태가 바뀌었는지 다시 읽는다. 읽기에 실패하면 jobs가 그대로라 멈춘다.
  useEffect(() => {
    if (!jobs?.some((j) => !isSettled(j.status))) return
    const timer = setTimeout(() => setRound((r) => r + 1), POLL_MS)
    return () => clearTimeout(timer)
  }, [jobs])

  const add = (
    <a className="rule-btn primary" href={NEW_DOC_HREF}>
      + 추가
    </a>
  )
  return (
    <>
      <div className="rule-head">
        <h1>내 문서</h1>
        {add}
      </div>
      {me && (
        <p className="note">
          남은 금액 <strong>{money(me.remaining_usd)}</strong> (한도 {money(me.limit_usd)}, 쓴 금액 {money(me.spent_usd)})
        </p>
      )}
      {error && (
        <div role="alert">
          <p className="error">{error}</p>
          <button type="button" onClick={() => setRound((r) => r + 1)}>
            다시 시도
          </button>
        </div>
      )}
      {!jobs && !error && <p className="muted">목록을 읽는 중…</p>}
      {jobs?.length === 0 && (
        <div className="rule-empty">
          <p>아직 처리한 문서가 없습니다.</p>
          {add}
        </div>
      )}
      {jobs && jobs.length > 0 && (
        <ul className="rule-docs">
          {jobs.map((j) => (
            <li key={j.job_id} className="rule-doc">
              <div className="grow">
                <strong>{docTitle(j)}</strong> · {j.pages}쪽
                <div className="note">
                  {j.cheap} ↔️ {j.expensive} · {shortTime(j.created_at)} · <span className={`status-${j.status}`}>{STATUS_LABEL[j.status]}</span> · <JobTag jobId={j.job_id} />
                </div>
              </div>
              {docActions(j).map((action, i) =>
                action === 'delete' ? (
                  <DeleteButton
                    key={action}
                    label="지우기"
                    confirmText={JOB_DELETE_WARNING}
                    onDelete={async () => {
                      await deleteJobAndUnusedUpload(api, j.job_id, j.upload_id)
                      setRound((r) => r + 1)
                    }}
                  />
                ) : (
                  <a key={action} className={`rule-btn${i === 0 ? ' primary' : ''}`} href={LINKS[action].href(j.job_id)}>
                    {LINKS[action].label}
                  </a>
                ),
              )}
              {!isSettled(j.status) && j.progress && (
                <div className="rule-doc-progress">
                  <progress max={j.pages} value={j.progress.page} aria-label={`${docTitle(j)} 진행률`} />
                  <span className="note">
                    {j.progress.page} / {j.pages}쪽{j.progress.iteration > 1 && ` · ${j.progress.iteration}번째 확인`}
                  </span>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
