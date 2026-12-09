import { pageTitle, scoreDelta, score, seconds, shortDoc, usd } from '../format'
import { filterPages, GROUPS, type GroupId, isMissed, reasonLabel, scoreGap } from '../groups'
import { pageHref, pagesHref } from '../route'
import { MODELS, type PageRecord } from '../types'

function ModelCell({ page, model }: { page: PageRecord; model: string }) {
  const r = page.results[model]
  if (!r) return <td className="num muted">결과 없음</td>
  return (
    <td className="num">
      <div>{score(r.score)}</div>
      <div className="note">
        {seconds(r.seconds)} · {usd(r.cost_usd)}
      </div>
    </td>
  )
}

export function PageListView({ pages, group }: { pages: PageRecord[]; group: GroupId }) {
  const shown = filterPages(pages, group)

  return (
    <section>
      <h1>페이지 목록</h1>
      <nav className="tabs">
        {GROUPS.map((g) => (
          <a key={g.id} href={pagesHref(g.id)} className={g.id === group ? 'active' : undefined}>
            {g.label} <span className="count">{filterPages(pages, g.id).length}</span>
          </a>
        ))}
      </nav>

      <table className="pages">
        <thead>
          <tr>
            <th>페이지</th>
            <th>라우터 판정</th>
            <th>oracle</th>
            {MODELS.map((m) => (
              <th key={m} className="num">
                {m} 정답률
              </th>
            ))}
            <th className="num">점수 차 (r-1 − mini)</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((p) => (
            <tr key={p.id} className={isMissed(p) ? 'missed' : undefined}>
              <td>
                <a href={pageHref(p.id)}>{pageTitle(p)}</a>
                <div className="note">
                  {/* title에는 원본 쪽 번호가 들어 있어 page 대신 doc을 줄여 보여 준다. */}
                  {p.title ? <span title={p.doc}>{shortDoc(p.doc)}</span> : `${p.page}쪽`}
                  {p.tags.length > 0 && ` · ${p.tags.join(', ')}`}
                </div>
              </td>
              <td>
                <span className={`model model-${p.routed.model}`}>{p.routed.model}</span>
                <div className="note">{reasonLabel(p.routed.reasons)}</div>
              </td>
              <td>{p.oracle.model ?? '-'}</td>
              {MODELS.map((m) => (
                <ModelCell key={m} page={p} model={m} />
              ))}
              <td className="num">{scoreDelta(scoreGap(p))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {shown.length === 0 && <p className="muted">이 그룹에 해당하는 페이지가 없습니다.</p>}
    </section>
  )
}
