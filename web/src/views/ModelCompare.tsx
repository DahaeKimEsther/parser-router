import { useEffect, useMemo, useRef, useState } from 'react'
import { boxLines, compareBoxes, diffMd, type BoxDiffItem, type MdDiff, type Segment } from '../compare'
import { levelLabel } from '../groups'
import { LLAMA, MODELS, type ModelBox, type PageRecord } from '../types'
import { PageImage } from './PageImage'

const [MINI, R1] = MODELS
const KIND_LABEL: Record<BoxDiffItem['kind'], string> = {
  merge: '합침',
  split: '합침',
  label: '종류 다름',
  shift: '위치만 조금',
  onlyA: 'mini에만',
  onlyB: 'r-1에만',
}

/** 칸 안에서 한 줄이 위에서 1/3쯤 오도록 스크롤한다(창 전체는 움직이지 않는다). */
function scrollToLine(pane: HTMLElement | null, line: number, smooth = true) {
  const el = pane?.querySelector(`[data-line="${line}"]`)
  if (!pane || !el) return
  const top = el.getBoundingClientRect().top - pane.getBoundingClientRect().top + pane.scrollTop - pane.clientHeight / 3
  pane.scrollTo({ top: Math.max(0, top), behavior: smooth ? 'smooth' : 'auto' })
}

/** 덩어리 n의 첫 줄로 두 칸을 스크롤한다. 한쪽에만 있는 덩어리면 그쪽 칸만 움직인다. */
function scrollToHunk(panes: Record<string, HTMLElement | null>, diff: MdDiff | null, n: number, smooth = true) {
  const h = diff?.hunks[n]
  if (h?.a.length) scrollToLine(panes[MINI], h.a[0], smooth)
  if (h?.b.length) scrollToLine(panes[R1], h.b[0], smooth)
}

function lineText(segments: Segment[] | undefined, line: string, model: string) {
  if (!segments) return line
  return segments.map((s, n) =>
    s.changed ? (
      <mark key={n} className={model === MINI ? 'w-mini' : 'w-r1'}>
        {s.text}
      </mark>
    ) : (
      s.text
    ),
  )
}

/**
 * 원본 이미지 + level 1(r-1-mini)과 level 2(r-1)의 .md를 모든 쪽에서 비교해 보인다(시안 E).
 * level 3(LlamaParse) 결과가 있는 쪽은 세 번째 칸으로 붙인다. 글자·상자 차이 표시는 level 1과 2 사이만 한다.
 * 위쪽 요약 줄에 상자 차이(칩)와 글자 차이 수를 보이고, 처음 열면 첫 글자 차이로 스크롤한다.
 */
export function ModelCompare({ page, base }: { page: PageRecord; base: string }) {
  const shown: string[] = page.results[LLAMA] ? [MINI, R1, LLAMA] : [MINI, R1]
  const mini = page.results[MINI]
  const r1 = page.results[R1]
  const diff: MdDiff | null = useMemo(() => (mini && r1 ? diffMd(mini.md, r1.md) : null), [mini, r1])

  const boxes = useMemo(() => {
    const out: Record<string, ModelBox[]> = {}
    for (const m of [MINI, R1, LLAMA]) {
      const b = page.results[m]?.boxes
      if (b) out[m] = b
    }
    return out
  }, [page])
  const items = useMemo(() => (boxes[MINI] && boxes[R1] ? compareBoxes(boxes[MINI], boxes[R1]) : null), [boxes])

  // 모델별: 상자 번호 → .md 줄들, .md 줄 → 상자 번호
  const links = useMemo(() => {
    const out: Record<string, { toLines: number[][]; toBox: Map<number, number> }> = {}
    for (const m of Object.keys(boxes)) {
      const md = page.results[m]?.md.split('\n') ?? []
      const toLines = boxes[m].map((b) => boxLines(b.text, md))
      const toBox = new Map<number, number>()
      toLines.forEach((ls, bi) => ls.forEach((l) => toBox.has(l) || toBox.set(l, bi)))
      out[m] = { toLines, toBox }
    }
    return out
  }, [boxes, page])

  const [cur, setCur] = useState(0)
  const [sel, setSel] = useState<number | null>(null)
  const [hot, setHot] = useState<string | null>(null)
  const panes = useRef<Record<string, HTMLDivElement | null>>({})

  const goHunk = (k: number) => {
    if (!diff?.hunks.length) return
    const n = (k + diff.hunks.length) % diff.hunks.length
    setCur(n)
    scrollToHunk(panes.current, diff, n)
  }
  // 처음 열면 첫 글자 차이로 스크롤해 둔다. 쪽이 바뀌면 부모가 key로 새로 만든다.
  useEffect(() => scrollToHunk(panes.current, diff, 0, false), [diff])

  const linesOf = (m: string, ids: number[]) => ids.flatMap((i) => links[m]?.toLines[i] ?? [])
  const selectItem = (k: number) => {
    if (!items) return
    setSel(k)
    const it = items[k]
    for (const [m, ids] of [[MINI, it.a], [R1, it.b]] as const) {
      const ls = linesOf(m, ids)
      if (ls.length) scrollToLine(panes.current[m], Math.min(...ls))
    }
  }
  const selItem = sel != null && items ? items[sel] : null
  const selected = new Set(selItem ? [...selItem.a.map((i) => `${MINI}:${i}`), ...selItem.b.map((j) => `${R1}:${j}`)] : [])
  const selLines: Record<string, Set<number>> = {
    [MINI]: new Set(selItem ? linesOf(MINI, selItem.a) : []),
    [R1]: new Set(selItem ? linesOf(R1, selItem.b) : []),
  }
  const [hotModel, hotBox] = hot ? [hot.split(':')[0], Number(hot.split(':')[1])] : [null, -1]
  const hotLines = new Set(hotModel ? (links[hotModel]?.toLines[hotBox] ?? []) : [])

  // 상자를 누르면: 큰 차이에 든 상자면 그 칩을 고르고, 아니면 그 모델 .md에서 해당 줄로 간다.
  const onBoxClick = (key: string) => {
    const [m, i] = [key.split(':')[0], Number(key.split(':')[1])]
    const side = m === MINI ? 'a' : m === R1 ? 'b' : null
    const k = side ? (items?.findIndex((it) => it.major && it[side].includes(i)) ?? -1) : -1
    if (k >= 0) return selectItem(k)
    const ls = links[m]?.toLines[i] ?? []
    if (ls.length) scrollToLine(panes.current[m], ls[0])
  }

  const majors = items ? items.map((it, k) => [it, k] as const).filter(([it]) => it.major) : []
  const minor = items ? items.length - majors.length : 0

  return (
    <>
      {diff && <DiffSummary diff={diff} items={items} majors={majors} minor={minor} sel={sel} onSelect={selectItem} />}
      {diff && diff.hunks.length > 0 && (
        <div className="diff-toolbar">
          <span>
            글자 차이 {cur + 1} / {diff.hunks.length}
          </span>
          <button type="button" className="nav" onClick={() => goHunk(cur - 1)}>
            ◀ 이전
          </button>
          <button type="button" className="nav" onClick={() => goHunk(cur + 1)}>
            다음 ▶
          </button>
          <span className="note">노란 줄 = 두 모델이 다른 줄, 색칠한 단어 = 다른 단어. 빈 줄 차이는 세지 않습니다.</span>
        </div>
      )}

      <div className={shown.length > 2 ? 'compare four' : 'compare'}>
        <div className="pane">
          <h2>원본 페이지</h2>
          <PageImage
            base={base}
            image={page.image}
            gt={page.gt}
            boxes={boxes}
            selected={selected}
            hot={hot}
            onBoxHover={setHot}
            onBoxClick={onBoxClick}
          />
        </div>
        {shown.map((m) => {
          const r = page.results[m]
          if (!r) {
            return (
              <div className="pane" key={m}>
                <h2>{levelLabel(m)} 결과 (.md 원문)</h2>
                <pre className="md">결과 없음</pre>
              </div>
            )
          }
          // level 3 칸은 차이 표시 없이 원문 그대로 보인다.
          const side = m === MINI ? 'a' : m === R1 ? 'b' : null
          const lines = diff && side ? diff[side] : r.md.split('\n')
          const hunkOf = side === 'a' ? diff?.hunkOfA : side === 'b' ? diff?.hunkOfB : undefined
          const segs = side === 'a' ? diff?.segA : side === 'b' ? diff?.segB : undefined
          return (
            <div className="pane" key={m}>
              <h2>{levelLabel(m)} 결과 (.md 원문)</h2>
              <div
                className="md-lines"
                ref={(el) => {
                  panes.current[m] = el
                }}
                onMouseLeave={() => setHot(null)}
              >
                {lines.map((l, i) => {
                  const k = hunkOf?.get(i)
                  const cls = [
                    'ln',
                    l.trim() ? '' : 'blank',
                    k != null ? 'chg' : '',
                    k != null && k === cur ? 'cur' : '',
                    selLines[m]?.has(i) ? 'sel' : '',
                    hotModel === m && hotLines.has(i) ? 'hot' : '',
                  ]
                    .filter(Boolean)
                    .join(' ')
                  const box = links[m]?.toBox.get(i)
                  return (
                    <div
                      key={i}
                      className={cls}
                      data-line={i}
                      onMouseEnter={() => setHot(box != null ? `${m}:${box}` : null)}
                    >
                      <span className="no">{i + 1}</span>
                      <span className="tx">{lineText(segs?.get(i), l, m)}</span>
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

function DiffSummary({
  diff,
  items,
  majors,
  minor,
  sel,
  onSelect,
}: {
  diff: MdDiff
  items: BoxDiffItem[] | null
  majors: (readonly [BoxDiffItem, number])[]
  minor: number
  sel: number | null
  onSelect: (k: number) => void
}) {
  const noBoxes = items == null ? ' 이 결과 파일에는 모델 상자가 없어 글자만 비교했습니다.' : ''
  if (!majors.length && !diff.hunks.length) {
    return (
      <div className="diff-summary same">
        두 모델 결과가 같습니다.
        {minor > 0 && ` 상자 위치만 조금 다른 곳이 ${minor}곳 있습니다.`}
        <span className="note">{noBoxes}</span>
      </div>
    )
  }
  const counts = new Map<string, number>()
  majors.forEach(([it]) => counts.set(KIND_LABEL[it.kind], (counts.get(KIND_LABEL[it.kind]) ?? 0) + 1))
  const parts = [...counts].map(([k, n]) => `${k} ${n}`)
  if (diff.hunks.length) parts.push(`글자 ${diff.hunks.length}`)
  if (minor) parts.push(`위치만 조금 ${minor}`)
  const selItem = sel != null && items ? items[sel] : null
  const missing = selItem ? [selItem.a.length ? null : 'mini', selItem.b.length ? null : 'r-1'].filter(Boolean) : []
  return (
    <div className="diff-summary">
      <strong>차이: {parts.join(' · ')}</strong>
      {majors.map(([it, k], n) => (
        <button
          type="button"
          key={k}
          className={`chip chip-${it.kind}${sel === k ? ' active' : ''}`}
          title={it.text}
          onClick={() => onSelect(k)}
        >
          {n + 1}. {KIND_LABEL[it.kind]}
        </button>
      ))}
      <span className="note sel-desc">
        {selItem
          ? `${selItem.text}${missing.length ? ` · ${missing.join(', ')}에는 이 자리에 상자가 없습니다.` : ''}`
          : majors.length
            ? '칩을 누르면 그 상자와 .md 줄로 갑니다.'
            : `상자는 크게 다르지 않고 글자만 다릅니다.${noBoxes}`}
      </span>
    </div>
  )
}
