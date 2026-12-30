import { useMemo, useRef, useState } from 'react'
import type { Api, ParserBox, SamplePageDetail } from '../../api'
import { diffMd, type Segment } from '../../compare'
import { rulePageHref, rulePagesHref } from '../../route'
import { questionLabel, rate } from '../../rule'
import { DIFFERENCE_NOTE } from './RulePages'
import { useLoad } from './useLoad'

// 색과 선 모양은 평가 결과 화면의 두 모델과 같은 것을 쓴다(index.css). 파서 이름과는 관계없다.
const SIDES = [
  { side: 'cheap', label: '저렴한 파서', box: 'box-mini', mark: 'w-mini' },
  { side: 'expensive', label: '비싼 파서', box: 'box-r1', mark: 'w-r1' },
] as const
type Side = (typeof SIDES)[number]['side']

export function RulePageDetail({ api, jobId, pageId }: { api: Api; jobId: string; pageId: string }) {
  const list = useLoad(jobId, (signal) => api.pages(jobId, signal))
  const detail = useLoad(`${jobId}/${pageId}`, (signal) => api.page(jobId, pageId, signal))
  // 새로 만든 질문의 글은 결과에만 있다. 끝나지 않은 작업이면 결과가 없어 질문 이름만 보인다.
  const result = useLoad(jobId, (signal) => api.result(jobId, signal))
  const error = detail.error ?? list.error
  if (error) {
    return (
      <>
        <p className="error" role="alert">{error}</p>
        <a href={rulePagesHref(jobId)}>쪽 목록</a>
      </>
    )
  }
  if (!list.data || !detail.data) return <p className="muted">쪽을 읽는 중…</p>

  const index = list.data.findIndex((p) => p.page_id === pageId)
  const item = list.data[index]
  const prev = list.data[index - 1]
  const next = list.data[index + 1]
  const page = detail.data
  return (
    <section>
      <div className="detail-head">
        <div className="rule-title">
          <a className="rule-back" href={rulePagesHref(jobId)} aria-label="목록으로" title="목록으로">
            ←
          </a>
          <h1>{item ? `${item.file} · ${item.page}쪽` : pageId}</h1>
        </div>
        <nav className="pager">
          {prev ? <a href={rulePageHref(jobId, prev.page_id)}>← 이전</a> : <span className="muted">← 이전</span>}
          <a href={rulePagesHref(jobId)}>목록</a>
          {next ? <a href={rulePageHref(jobId, next.page_id)}>다음 →</a> : <span className="muted">다음 →</span>}
        </nav>
      </div>
      <dl className="facts">
        <div>
          <dt>두 파서의 차이</dt>
          <dd>{rate(page.difference)}</dd>
        </div>
        {item && (
          <div>
            <dt>규칙의 선택</dt>
            <dd>
              {item.sent ? `비싼 파서(${page.expensive.parser})로 보냄` : `저렴한 파서(${page.cheap.parser})로 끝냄`}
              {item.missed && <span className="flag">차이가 허용 오차보다 큼</span>}
            </dd>
          </div>
        )}
      </dl>
      <p className="note">{DIFFERENCE_NOTE}</p>
      <Compare key={pageId} api={api} jobId={jobId} page={page} />
      <details>
        <summary>질문마다 “그렇다”일 확률</summary>
        <table className="rule-table">
          <tbody>
            {Object.entries(page.probabilities).map(([id, p]) => (
              <tr key={id}>
                <td>{questionLabel(id, result.data?.added_questions)}</td>
                <td className="num">{rate(p)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  )
}

function Compare({ api, jobId, page }: { api: Api; jobId: string; page: SamplePageDetail }) {
  const diff = useMemo(() => diffMd(page.cheap.markdown, page.expensive.markdown), [page])
  const [cur, setCur] = useState(0)
  const panes = useRef<Record<Side, HTMLDivElement | null>>({ cheap: null, expensive: null })
  const views = {
    cheap: { lines: diff.a, hunkOf: diff.hunkOfA, segs: diff.segA },
    expensive: { lines: diff.b, hunkOf: diff.hunkOfB, segs: diff.segB },
  }

  const go = (k: number) => {
    const n = (k + diff.hunks.length) % diff.hunks.length
    setCur(n)
    const first = { cheap: diff.hunks[n].a[0], expensive: diff.hunks[n].b[0] }
    for (const { side } of SIDES) {
      const pane = panes.current[side]
      const line = pane?.querySelector(`[data-line="${first[side]}"]`)
      if (pane && line) pane.scrollTop += line.getBoundingClientRect().top - pane.getBoundingClientRect().top - pane.clientHeight / 3
    }
  }

  return (
    <>
      <div className="diff-toolbar">
        {diff.hunks.length === 0 ? (
          <span>두 파서의 글이 같습니다(줄바꿈, 굵게 같은 형식 차이는 세지 않습니다).</span>
        ) : (
          <>
            <span>
              글이 다른 곳 {cur + 1} / {diff.hunks.length}
            </span>
            <button type="button" className="nav" onClick={() => go(cur - 1)}>
              ◀ 이전
            </button>
            <button type="button" className="nav" onClick={() => go(cur + 1)}>
              다음 ▶
            </button>
            <span className="note">노란 줄 = 다른 낱말이 든 줄. 줄바꿈 위치, 빈 줄, 굵게, 제목 대소문자 차이는 세지 않습니다.</span>
          </>
        )}
      </div>
      <div className="compare">
        <div className="pane">
          <h2>원본 쪽과 영역 상자</h2>
          <BoxOverlay api={api} jobId={jobId} page={page} />
        </div>
        {SIDES.map(({ side, label, mark }) => {
          const { lines, hunkOf, segs } = views[side]
          return (
            <div className="pane" key={side}>
              <h2>
                {label}: {page[side].parser}
              </h2>
              <div
                className="md-lines"
                ref={(el) => {
                  panes.current[side] = el
                }}
              >
                {lines.map((line, i) => {
                  const k = hunkOf.get(i)
                  return (
                    <div key={i} className={`ln${line.trim() ? '' : ' blank'}${k == null ? '' : ' chg'}${k === cur ? ' cur' : ''}`} data-line={i}>
                      <span className="no">{i + 1}</span>
                      <span className="tx">{segs.get(i)?.map((s, n) => <Piece key={n} segment={s} mark={mark} />) ?? line}</span>
                    </div>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
    </>
  )
}

function Piece({ segment, mark }: { segment: Segment; mark: string }) {
  return segment.changed ? <mark className={mark}>{segment.text}</mark> : <>{segment.text}</>
}

function toDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}

/** 쪽 이미지 위에 두 파서의 상자를 겹쳐 그린다. 상자 이름은 파서가 준 그대로 보인다. */
function BoxOverlay({ api, jobId, page }: { api: Api; jobId: string; page: SamplePageDetail }) {
  const { data: src, error } = useLoad(page.page_id, async (signal) => toDataUrl(await api.pageImage(jobId, page.page_id, signal)))
  const [hidden, setHidden] = useState<Partial<Record<Side, boolean>>>({})
  const [hot, setHot] = useState<{ label: string; box: ParserBox } | null>(null)

  const none = !page.cheap.boxes.length && !page.expensive.boxes.length
  return (
    <>
      <div className="box-toggles">
        {SIDES.map(({ side, label, box }) => (
          <label key={side} className="note gt-toggle">
            <input type="checkbox" checked={!hidden[side]} onChange={() => setHidden((h) => ({ ...h, [side]: !h[side] }))} />
            <span className={`line-swatch ${box}`} /> {label} 상자 {page[side].boxes.length}개
          </label>
        ))}
      </div>
      {none && <p className="note">이 쪽에는 저장된 영역 상자가 없어 글만 비교합니다.</p>}
      {error ? (
        <div className="placeholder">쪽 이미지를 읽지 못했습니다. {error}</div>
      ) : (
        <div className="page-image">
          {src && <img src={src} alt="원본 쪽" />}
          {src && (
            <svg viewBox="0 0 1000 1000" preserveAspectRatio="none">
              {SIDES.filter(({ side }) => !hidden[side]).flatMap(({ side, label, box }) =>
                page[side].boxes.map((b, i) => (
                  <rect
                    key={`${side}${i}`}
                    className={`pick ${box}`}
                    x={b.x * 1000}
                    y={b.y * 1000}
                    width={b.w * 1000}
                    height={b.h * 1000}
                    onMouseEnter={() => setHot({ label, box: b })}
                    onMouseLeave={() => setHot(null)}
                  >
                    <title>{`${label} · ${b.label}`}</title>
                  </rect>
                )),
              )}
            </svg>
          )}
        </div>
      )}
      {!none && (
        <p className="note">
          {hot
            ? `${hot.label}가 “${hot.box.label}”로 본 영역${hot.box.confidence == null ? '' : ` (확신 ${rate(hot.box.confidence)})`}`
            : '상자에 마우스를 올리면 파서가 붙인 이름이 보입니다. 이름 체계는 파서마다 다릅니다.'}
        </p>
      )}
    </>
  )
}
