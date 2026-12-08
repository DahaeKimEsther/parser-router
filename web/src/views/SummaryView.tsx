import { percent, scoreDelta, score, usd } from '../format'
import { pagesHref } from '../route'
import type { Strategy, Summary } from '../types'

const LABELS: Record<string, string> = {
  'r-1-only': 'r-1만 사용',
  'mini-only': 'r-1-mini만 사용',
  routed: '혼합 사용 (라우터)',
  oracle: 'oracle (비교용 상한)',
}

function note(name: string, summary: Summary): string | null {
  if (name === 'routed') return '모든 쪽을 r-1-mini로 먼저 파싱하고, 표가 있으면 r-1로 다시 파싱 (r-1로 간 쪽은 두 번 과금)'
  if (name === 'oracle') {
    return `정답 점수를 안다고 가정하고 페이지마다 고른 경우. 라우터가 아니다. mini 점수가 r-1 점수 − ${summary.oracle_tolerance} 이상이면 mini`
  }
  return null
}

// 라우터 행의 쪽수를 누르면 페이지 목록의 해당 그룹으로 간다.
const ROUTED_LINKS: Record<string, string> = {
  'r-1-mini': pagesHref('routed-mini'),
  'r-1': pagesHref('routed-r1'),
}

function Counts({ strategy }: { strategy: Strategy }) {
  const entries = Object.entries(strategy.counts ?? {})
  if (entries.length === 0) return null
  return (
    <ul className="counts">
      {entries.map(([model, count]) => {
        const href = strategy.name === 'routed' ? ROUTED_LINKS[model] : undefined
        const text = `${model} ${count}쪽`
        return <li key={model}>{href ? <a href={href}>{text}</a> : text}</li>
      })}
    </ul>
  )
}

function formatTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('ko-KR')
}

export function SummaryView({ summary }: { summary: Summary }) {
  // 합계는 summary.json 값을 그대로 쓴다. "r-1 대비" 열만 두 값의 차를 화면에서 구한다.
  const base = summary.strategies.find((s) => s.name === 'r-1-only')
  const unscored = summary.pages - summary.scored_pages

  return (
    <section>
      <h1>전략별 비용과 정답률</h1>
      <p className="lead">
        {summary.dataset} · 지표 {summary.metric} · 채점된 {summary.scored_pages}쪽 기준
        {unscored > 0 && ` (채점 안 된 ${unscored}쪽 제외)`}
      </p>

      <table className="summary">
        <thead>
          <tr>
            <th>구분</th>
            <th className="num">비용</th>
            <th className="num">정답률</th>
            <th className="num">r-1 대비 비용 절감</th>
            <th className="num">r-1 대비 정답률</th>
          </tr>
        </thead>
        <tbody>
          {summary.strategies.map((s) => {
            const isBase = s === base
            const saving = base && !isBase && base.cost_usd > 0 ? 1 - s.cost_usd / base.cost_usd : null
            const delta = base && !isBase && s.score != null && base.score != null ? s.score - base.score : null
            const memo = note(s.name, summary)
            return (
              <tr key={s.name} className={s.name === 'routed' ? 'highlight' : s.name === 'oracle' ? 'reference' : undefined}>
                <td>
                  <div className="strategy-name">{LABELS[s.name] ?? s.name}</div>
                  {memo && <div className="note">{memo}</div>}
                  <Counts strategy={s} />
                </td>
                <td className="num">{usd(s.cost_usd)}</td>
                <td className="num">{score(s.score)}</td>
                <td className="num">{isBase ? '기준' : saving == null ? '-' : percent(saving)}</td>
                <td className="num">{isBase ? '기준' : scoreDelta(delta)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>

      <p className="foot">
        만든 시각 {formatTime(summary.generated_at)}. 페이지별로 보려면{' '}
        <a href={pagesHref('missed')}>라우터가 oracle과 다르게 고른 페이지</a>부터 보세요.
      </p>
    </section>
  )
}
