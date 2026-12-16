import { percent, scoreDelta, score, usd } from '../format'
import { RUN_INFO_HELP } from '../help'
import { LEVEL_NOTE, levelLabel } from '../groups'
import { pagesHref } from '../route'
import type { RunEntry, Strategy, Summary } from '../types'
import { HelpTip } from './HelpTip'

const LABELS: Record<string, string> = {
  'r-1-only': 'level 2 (r-1)만 사용',
  'mini-only': 'level 1 (r-1-mini)만 사용',
  routed: '혼합 사용 (라우터)',
}

// summary.json에 남아 있어도 화면에 보이지 않는 전략. oracle은 2026-12-16에 화면에서 뺐다.
const HIDDEN = new Set(['oracle'])

function note(name: string): string | null {
  if (name === 'routed')
    return '모든 쪽을 level 1(r-1-mini)로 먼저 파싱하고, 차트면 level 3(LlamaParse), 아니고 병합 칸이 있는 표면 level 2(r-1)로 다시 파싱 (다시 파싱한 쪽은 두 번 과금)'
  return null
}

// 라우터 행의 쪽수를 누르면 페이지 목록의 해당 그룹으로 간다.
const ROUTED_LINKS: Record<string, string> = {
  'r-1-mini': pagesHref('routed-mini'),
  'r-1': pagesHref('routed-r1'),
  'llamaparse-agentic-plus': pagesHref('routed-llama'),
}

function Counts({ strategy }: { strategy: Strategy }) {
  const entries = Object.entries(strategy.counts ?? {})
  if (entries.length === 0) return null
  return (
    <ul className="counts">
      {entries.map(([model, count]) => {
        const href = strategy.name === 'routed' ? ROUTED_LINKS[model] : undefined
        const text = `${levelLabel(model)} ${count}쪽`
        return <li key={model}>{href ? <a href={href}>{text}</a> : text}</li>
      })}
    </ul>
  )
}

function formatTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('ko-KR')
}

function sourceText(summary: Summary): string | null {
  const src = summary.dataset_source
  if (!src) return null
  const parts = [src.name]
  if (src.split) parts.push(src.split)
  if (src.revision) parts.push(`@${src.revision.slice(0, 7)}`)
  return parts.join(' · ')
}

/** 요약표 위에 이 실행이 어떤 데이터셋·정답으로 채점됐는지 보여 준다. */
function RunInfo({ summary, run }: { summary: Summary; run: RunEntry }) {
  const source = sourceText(summary)
  return (
    <div className="run-info">
      <dl>
        <div>
          <dt>
            데이터셋 <HelpTip label="데이터셋" text={RUN_INFO_HELP.dataset} />
          </dt>
          <dd>
            {summary.dataset} <span className="note">({summary.dataset_id ?? run.dataset_id})</span>
          </dd>
        </div>
        <div>
          <dt>
            쪽수 <HelpTip label="쪽수" text={RUN_INFO_HELP.pages} />
          </dt>
          <dd>
            {summary.pages}쪽 (채점된 {summary.scored_pages}쪽)
          </dd>
        </div>
        {source && (
          <div>
            <dt>
            출처 <HelpTip label="출처" text={RUN_INFO_HELP.source} />
          </dt>
            <dd>{source}</dd>
          </div>
        )}
        <div>
          <dt>
            정답 <HelpTip label="정답" text={RUN_INFO_HELP.groundTruth} />
          </dt>
          <dd>{summary.gt_note ?? '정답 메모 없음 (summary.json에 gt_note가 없습니다)'}</dd>
        </div>
        {summary.pages_list && (
          <div>
            <dt>
            페이지 목록 <HelpTip label="페이지 목록" text={RUN_INFO_HELP.pagesList} />
          </dt>
            <dd>
              {summary.pages_list.path} <span className="note">sha256 {summary.pages_list.sha256.slice(0, 12)}</span>
            </dd>
          </div>
        )}
        <div>
          <dt>
            실행 <HelpTip label="실행" text={RUN_INFO_HELP.run} />
          </dt>
          <dd>
            {run.id} <span className="note">· 만든 시각 {formatTime(summary.generated_at)}</span>
          </dd>
        </div>
      </dl>
      <p className="note">데이터셋마다 정답을 만든 방식이 달라, 실행끼리 점수를 비교하거나 합치지 않습니다.</p>
    </div>
  )
}

export function SummaryView({ summary, run }: { summary: Summary; run: RunEntry }) {
  // 합계는 summary.json 값을 그대로 쓴다. "r-1 대비" 열만 두 값의 차를 화면에서 구한다.
  const base = summary.strategies.find((s) => s.name === 'r-1-only')
  const unscored = summary.pages - summary.scored_pages

  return (
    <section>
      <h1>전략별 비용과 정답률</h1>
      <RunInfo summary={summary} run={run} />
      <p className="lead">
        지표 {summary.metric} · 채점된 {summary.scored_pages}쪽 기준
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
          {summary.strategies.filter((s) => !HIDDEN.has(s.name)).map((s) => {
            const isBase = s === base
            const saving = base && !isBase && base.cost_usd > 0 ? 1 - s.cost_usd / base.cost_usd : null
            const delta = base && !isBase && s.score != null && base.score != null ? s.score - base.score : null
            const memo = note(s.name)
            return (
              <tr key={s.name} className={s.name === 'routed' ? 'highlight' : undefined}>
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

      <p className="note">{LEVEL_NOTE}</p>
      <p className="foot">
        페이지별로 보려면{' '}
        <a href={pagesHref('l1-but-l2-higher')}>level 1을 골랐는데 level 2가 더 높은 쪽</a>부터 보세요.
      </p>
    </section>
  )
}
