import { score, seconds, usd } from '../format'
import { compareModel, isMissed, reasonLabel } from '../groups'
import { pageHref, pagesHref } from '../route'
import { MODELS, type PageRecord } from '../types'
import { ModelCompare } from './ModelCompare'

const ORIGIN_LABELS: Record<string, string> = {
  public: 'ParseBench-2 공개 결과',
  api: '직접 호출',
}

/** base: 고른 실행 폴더의 주소. pages.json 안의 이미지 경로는 이 폴더 기준이다. */
export function PageDetailView({ pages, id, base }: { pages: PageRecord[]; id: string; base: string }) {
  const index = pages.findIndex((p) => p.id === id)
  const current = pages[index]
  if (!current) {
    return (
      <section>
        <h1>페이지를 찾지 못했습니다</h1>
        <p>
          {id}는 이 실행의 결과 파일에 없습니다. <a href={pagesHref('all')}>페이지 목록</a>으로 돌아가세요.
        </p>
      </section>
    )
  }
  const prev = pages[index - 1]
  const next = pages[index + 1]
  const { routed, oracle } = current
  // 기본 두 모델에 더해, 라우터가 다른 파서(LlamaParse)를 골랐으면 그 결과도 보인다.
  const models = [...new Set<string>([...MODELS, compareModel(current)])]

  return (
    <section>
      <div className="detail-head">
        <div>
          <h1>
            {current.title ?? `${current.doc} · ${current.page}쪽`}
          </h1>
          <p className="note">
            {current.title && `${current.doc} · ${current.page}쪽 · `}
            {current.tags.length > 0 && `${current.tags.join(', ')} · `}
            {current.source}
          </p>
        </div>
        <nav className="pager">
          {prev ? <a href={pageHref(prev.id)}>← 이전</a> : <span className="muted">← 이전</span>}
          <a href={pagesHref('all')}>목록</a>
          {next ? <a href={pageHref(next.id)}>다음 →</a> : <span className="muted">다음 →</span>}
        </nav>
      </div>

      <dl className="facts">
        <div>
          <dt>라우터</dt>
          <dd>
            <span className={`model model-${routed.model}`}>{routed.model}</span> ({reasonLabel(routed.reasons)}) · 정답률{' '}
            {score(routed.score)} · {routed.cost_usd == null ? '-' : usd(routed.cost_usd)}
          </dd>
        </div>
        <div>
          <dt>oracle (비교용 상한)</dt>
          <dd>
            {oracle.model ?? '-'} · 정답률 {score(oracle.score)} · {oracle.cost_usd == null ? '-' : usd(oracle.cost_usd)}
            {isMissed(current) && <span className="flag">라우터와 다름</span>}
          </dd>
        </div>
        {models.map((m) => {
          const r = current.results[m]
          return (
            <div key={m}>
              <dt>{m}</dt>
              <dd>
                {r
                  ? `정답률 ${score(r.score)} · ${seconds(r.seconds)} · ${usd(r.cost_usd)} · ${ORIGIN_LABELS[r.origin] ?? r.origin}`
                  : '결과 없음'}
              </dd>
            </div>
          )
        })}
      </dl>

      <ModelCompare key={current.id} page={current} base={base} />
    </section>
  )
}
