import { useState } from 'react'
import { type Api, ApiError, type ParserList, replaceUpload } from '../../api'
import { ruleJobHref } from '../../route'
import {
  currentEstimate,
  estimateKey,
  estimateProblems,
  estimateRequest,
  isPicked,
  MAX_ITERATIONS,
  MIN_PAGES,
  money,
  NO_UPLOAD,
  parseTolerance,
  setFilePages,
  startProblems,
  togglePage,
  UPLOAD_WARNING,
} from '../../rule'
import { DeleteButton } from './DeleteButton'
import type { DraftProps } from './RuleApp'
import { StepHeader } from './StepHeader'
import { messageOf, useLoad } from './useLoad'

/** ① 입력: 샘플 올리기 → 쪽 고르기 → 조건 → 비용 확인 → 시작 */
export function RuleStart({ api, list, draft, setDraft }: { api: Api; list: ParserList } & DraftProps) {
  const [busy, setBusy] = useState<'upload' | 'estimate' | 'start' | null>(null)
  const [error, setError] = useState<{ at: 'upload' | 'cost'; message: string } | null>(null)
  const [meRound, setMeRound] = useState(0) // 시작에 실패하면 남은 금액을 다시 읽는다
  const me = useLoad(`me:${meRound}`, (signal) => api.me(signal))
  const remaining = me.data?.remaining_usd ?? null
  const patch = (p: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...p }))

  const upload = async (files: File[]) => {
    if (!files.length) return
    setBusy('upload')
    setError(null)
    try {
      // 입력의 올린 문서는 아직 어느 작업도 쓰지 않는다(시작하면 입력에서 비운다). 그래서 다시 고르면 이전 것을 지운다.
      patch({ upload: await replaceUpload(api, files, draft.upload?.upload_id ?? null), picked: [], estimated: null })
    } catch (e) {
      setError({ at: 'upload', message: messageOf(e) })
    }
    setBusy(null)
  }

  const estimate = async () => {
    setBusy('estimate')
    setError(null)
    try {
      const key = estimateKey(draft)
      patch({ estimated: { key, estimate: await api.estimate(estimateRequest(draft)) } })
    } catch (e) {
      setError({ at: 'cost', message: messageOf(e) })
    }
    setBusy(null)
  }

  const cost = currentEstimate(draft)
  const start = async () => {
    const tolerance = parseTolerance(draft.tolerance)
    if (!cost || tolerance == null) return
    setBusy('start')
    setError(null)
    try {
      const { job_id } = await api.startJob({
        ...estimateRequest(draft),
        tolerance,
        max_iterations: draft.iterations,
        accepted_estimate_usd: cost.total_usd_approx,
      })
      // 올린 문서는 이제 이 작업이 쓴다. 다음 + 추가에서 실수로 지우지 않게 입력에서 뺀다.
      setDraft((d) => ({ ...d, ...NO_UPLOAD }))
      window.location.hash = ruleJobHref(job_id)
    } catch (e) {
      // 확인한 금액보다 커졌으면 옛 추정을 버려 다시 확인하게 한다.
      if (e instanceof ApiError && e.code === 'estimate_changed') patch({ estimated: null })
      setError({ at: 'cost', message: messageOf(e) })
      setMeRound((n) => n + 1)
      setBusy(null)
    }
  }

  const toEstimate = estimateProblems(draft, list)
  const toStart = cost ? startProblems(draft, cost, remaining) : []

  return (
    <>
      <StepHeader step={1} />
      <h1>새 문서</h1>
      <p className="lead">
        샘플 쪽을 저렴한 파서와 비싼 파서로 모두 읽어 보고, 어떤 쪽만 비싼 파서로 보내면 되는지 알려 줍니다.
      </p>
      <p className="rule-notice">
        <strong>올린 문서는 외부 서비스로 보내집니다.</strong> 고른 쪽의 PDF는 고른 두 파서로, 파서가 만든 글은 Jev로, 규칙이 놓친 쪽의 글은
        Claude로 갑니다. 보내면 안 되는 문서는 올리지 마세요.
      </p>

      <section className="rule-step">
        <h2>1. 샘플 올리기</h2>
        <input
          type="file"
          aria-label="샘플 PDF"
          accept="application/pdf,.pdf"
          multiple
          disabled={busy != null}
          onChange={(e) => {
            void upload([...(e.target.files ?? [])])
            e.target.value = '' // 같은 파일을 다시 골라도 동작하게 한다
          }}
        />
        {busy === 'upload' && <p className="muted">올리는 중…</p>}
        {error?.at === 'upload' && <p className="error" role="alert">{error.message}</p>}
        {draft.upload && (
          <>
            <p className="note">
              파일 {draft.upload.files.length}개를 올렸습니다. 다시 고르면 새 파일로 바뀌고 이전 파일은 지웁니다.
            </p>
            <DeleteButton
              key={draft.upload.upload_id}
              label="올린 문서 지우기"
              confirmText={UPLOAD_WARNING}
              disabled={busy != null}
              onDelete={async () => {
                await api.deleteUpload(draft.upload!.upload_id)
                patch(NO_UPLOAD)
              }}
            />
          </>
        )}
      </section>

      {draft.upload && (
        <section className="rule-step">
          <h2>
            2. 쪽 고르기 (고른 쪽 {draft.picked.length}개, 최소 {MIN_PAGES}쪽)
          </h2>
          {draft.upload.files.map((f) => (
            <fieldset key={f.name} className="rule-pages">
              <legend>
                {f.name} · {f.pages}쪽{' '}
                <button type="button" className="chip" onClick={() => setDraft((d) => ({ ...d, picked: setFilePages(d.picked, f, true) }))}>
                  모두 고르기
                </button>{' '}
                <button type="button" className="chip" onClick={() => setDraft((d) => ({ ...d, picked: setFilePages(d.picked, f, false) }))}>
                  모두 빼기
                </button>
              </legend>
              {Array.from({ length: f.pages }, (_, i) => ({ file: f.name, page: i + 1 })).map((ref) => (
                <label key={ref.page}>
                  <input
                    type="checkbox"
                    checked={isPicked(draft.picked, ref)}
                    onChange={() => setDraft((d) => ({ ...d, picked: togglePage(d.picked, ref) }))}
                  />
                  {ref.page}
                </label>
              ))}
            </fieldset>
          ))}
        </section>
      )}

      <section className="rule-step">
        <h2>3. 조건</h2>
        <div className="rule-fields">
          {(
            [
              ['cheap', '저렴한 파서'],
              ['expensive', '비싼 파서'],
            ] as const
          ).map(([side, label]) => (
            <label key={side}>
              <span>{label}</span>
              <select value={draft[side]} onChange={(e) => patch({ [side]: e.target.value })}>
                <option value="">고르세요</option>
                {list.parsers.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name} (쪽당 {money(p.cost_per_page)})
                  </option>
                ))}
              </select>
            </label>
          ))}
          <label>
            <span>허용 오차 (%)</span>
            <input type="text" inputMode="decimal" value={draft.tolerance} onChange={(e) => patch({ tolerance: e.target.value })} />
          </label>
          <label>
            <span>반복 횟수 (최대)</span>
            <select value={draft.iterations} onChange={(e) => patch({ iterations: Number(e.target.value) })}>
              {Array.from({ length: MAX_ITERATIONS }, (_, i) => (
                <option key={i} value={i + 1}>
                  {i + 1}
                </option>
              ))}
            </select>
          </label>
          <p className="note">
            허용 오차는 저렴한 파서 결과가 비싼 파서와 쪽 평균으로 이만큼 달라도 괜찮다는 뜻입니다. 쪽의 낱말, 표, 읽은 영역이 얼마나 다른지로 잽니다. 규칙이
            놓친 쪽이 있으면 질문을 더해 다시 찾고, 그 횟수가 반복 횟수를 넘지 않습니다.
          </p>
        </div>
      </section>

      <section className="rule-step">
        <h2>4. 비용 확인</h2>
        {me.data && (
          <p>
            남은 금액 <strong>{money(me.data.remaining_usd)}</strong> <span className="note">(한도 {money(me.data.limit_usd)})</span>
          </p>
        )}
        {me.error && <p className="error">남은 금액을 읽지 못했습니다. {me.error}</p>}
        {cost ? (
          <>
            <table className="rule-table">
              <tbody>
                <tr>
                  <th>{draft.cheap} {cost.pages}쪽</th>
                  <td className="num">{money(cost.cheap_usd)}</td>
                </tr>
                <tr>
                  <th>{draft.expensive} {cost.pages}쪽</th>
                  <td className="num">{money(cost.expensive_usd)}</td>
                </tr>
                <tr>
                  <th>Jev (대략)</th>
                  <td className="num">{money(cost.jev_usd_approx)}</td>
                </tr>
                <tr>
                  <th>합계 (첫 반복만)</th>
                  <td className="num">
                    <strong>{money(cost.total_usd_approx)}</strong>
                  </td>
                </tr>
              </tbody>
            </table>
            <p className="note">
              {cost.note} 반복은 최대 {draft.iterations}번이라 실제 비용은 이보다 많을 수 있고, 쓴 만큼 남은 금액에서 빠집니다.
            </p>
            {toStart.map((t) => (
              <p key={t} className="muted">{t}</p>
            ))}
            <button type="button" className="primary" disabled={busy != null || toStart.length > 0} onClick={() => void start()}>
              {busy === 'start' ? '시작하는 중…' : `약 ${money(cost.total_usd_approx)}부터 드는 것을 확인했고, 시작합니다`}
            </button>
          </>
        ) : (
          <>
            {toEstimate.map((t) => (
              <p key={t} className="muted">{t}</p>
            ))}
            <button type="button" className="primary" disabled={busy != null || toEstimate.length > 0} onClick={() => void estimate()}>
              {busy === 'estimate' ? '계산하는 중…' : '비용 추정 보기'}
            </button>
          </>
        )}
        {error?.at === 'cost' && <p className="error" role="alert">{error.message}</p>}
      </section>
    </>
  )
}
