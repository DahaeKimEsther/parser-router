import { pageTitle, scoreDelta, score, seconds, shortDoc, usd } from '../format'
import { type KeyboardEvent } from 'react'
import { filterPages, GROUPS, type GroupId, LEVEL_NOTE, LEVELS, levelLabel, reasonLabel, scoreGap, SECTIONS, sectionOf, SIMILAR_GAP } from '../groups'
import { pageHref, pagesHref } from '../route'
import { LLAMA, MODELS, type PageRecord } from '../types'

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

/** 라우터가 고른 모델의 점수. level 1·2를 골랐으면 옆 열과 같은 값이라 숫자를 되풀이하지 않는다. */
function ChosenCell({ page }: { page: PageRecord }) {
  const m = page.routed.model
  if ((MODELS as readonly string[]).includes(m)) return <td className="num muted">level {LEVELS[m]} 열과 같음</td>
  return <ModelCell page={page} model={m} />
}

/** level 3 점수 − level 1 점수. 어느 한쪽이라도 없으면 null. */
function l3Gap(page: PageRecord): number | null {
  const l1 = page.results['r-1-mini']?.score
  const l3 = page.results[LLAMA]?.score
  return l1 == null || l3 == null ? null : l3 - l1
}

interface Tab {
  id: string
  label: string
  href: string
  active: boolean
  count?: number
}

/** 탭 줄. 고른 탭만 Tab 키로 들어오고, 화살표·Home·End로 옮기면 그 탭 주소로 간다. */
function TabList({ label, tabs, className }: { label: string; tabs: Tab[]; className: string }) {
  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    const now = tabs.findIndex((t) => t.active)
    const next = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: tabs.length - 1 }[e.key]
    if (next == null) return
    e.preventDefault()
    const n = (next + tabs.length) % tabs.length
    e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')[n]?.focus()
    window.location.hash = tabs[n].href
  }
  return (
    <nav className={className} role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map((t) => (
        <a
          key={t.id}
          href={t.href}
          role="tab"
          aria-selected={t.active}
          tabIndex={t.active ? 0 : -1}
          className={t.active ? 'active' : undefined}
        >
          {t.label}
          {t.count != null && <span className="count"> {t.count}</span>}
        </a>
      ))}
    </nav>
  )
}

export function PageListView({ pages, group }: { pages: PageRecord[]; group: GroupId }) {
  const shown = filterPages(pages, group)
  // level 3 열은 'level 3으로 보냄' 탭에서만 보인다.
  const showL3 = group === 'routed-llama'
  const section = sectionOf(group)

  return (
    <section>
      <h1>페이지 목록</h1>
      <TabList
        label="페이지 묶는 기준"
        className="tabs tabs-section"
        tabs={SECTIONS.map((s) => ({
          id: s.id,
          label: s.label,
          href: pagesHref(s.groups[0]),
          active: s.id === section.id,
          // 쪽수는 작은 탭에 붙인다. 작은 탭이 없는 '전체'만 큰 탭에 붙인다.
          count: s.groups.length === 1 ? filterPages(pages, s.groups[0]).length : undefined,
        }))}
      />
      {section.groups.length > 1 && (
        <TabList
          label={section.label}
          className="tabs"
          tabs={section.groups.map((id) => ({
            id,
            label: GROUPS.find((g) => g.id === id)?.label ?? id,
            href: pagesHref(id),
            active: id === group,
            count: filterPages(pages, id).length,
          }))}
        />
      )}
      <p className="note">
        {section.id === 'gap' && `비슷함 = level 2 점수 − level 1 점수의 절댓값이 ${SIMILAR_GAP} 미만. `}
        {LEVEL_NOTE}
      </p>
      {showL3 && <p className="note">점수는 영역 위치가 맞은 비율이며 차트 내용을 읽은 정도는 재지 않습니다.</p>}

      <table className="pages">
        <thead>
          <tr>
            <th>페이지</th>
            <th>라우터 선택(단계)</th>
            {MODELS.map((m) => (
              <th key={m} className="num">
                level {LEVELS[m]} 점수
              </th>
            ))}
            <th className="num">선택 점수</th>
            <th className="num">점수 차 (level 2 − level 1)</th>
            {showL3 && <th className="num">level 3 점수</th>}
            {showL3 && <th className="num">level 3 − level 1</th>}
          </tr>
        </thead>
        <tbody>
          {shown.map((p) => (
            <tr key={p.id}>
              <td>
                <a href={pageHref(p.id)}>{pageTitle(p)}</a>
                <div className="note">
                  {/* title에는 원본 쪽 번호가 들어 있어 page 대신 doc을 줄여 보여 준다. */}
                  {p.title ? <span title={p.doc}>{shortDoc(p.doc)}</span> : `${p.page}쪽`}
                  {p.tags.length > 0 && ` · ${p.tags.join(', ')}`}
                </div>
              </td>
              <td>
                <span className={`model model-${p.routed.model}`}>{levelLabel(p.routed.model)}</span>
                <div className="note">{reasonLabel(p.routed.reasons)}</div>
              </td>
              {MODELS.map((m) => (
                <ModelCell key={m} page={p} model={m} />
              ))}
              <ChosenCell page={p} />
              <td className="num">{scoreDelta(scoreGap(p))}</td>
              {showL3 && <ModelCell page={p} model={LLAMA} />}
              {showL3 && <td className="num">{scoreDelta(l3Gap(p))}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      {shown.length === 0 && <p className="muted">이 그룹에 해당하는 페이지가 없습니다.</p>}
    </section>
  )
}
