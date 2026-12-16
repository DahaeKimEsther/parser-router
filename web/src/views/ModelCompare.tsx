import { useEffect, useMemo, useRef, useState } from 'react'
import { boxLines, compareBoxes, diffMd, type BoxDiffItem, type MdDiff, type Segment } from '../compare'
import { LEVELS, levelLabel } from '../groups'
import { LLAMA, MODELS, type ModelBox, type PageRecord } from '../types'
import { PageImage } from './PageImage'

const [MINI, R1] = MODELS
const KIND_LABEL: Record<BoxDiffItem['kind'], string> = {
  merge: '합침',
  split: '합침',
  label: '종류 다름',
  shift: '위치만 조금',
  onlyA: '', // 고른 쌍의 이름으로 채운다
  onlyB: '',
}
/** 차이 설명에 쓰는 짧은 이름 */
const SHORT: Record<string, string> = { [MINI]: 'mini', [R1]: 'r-1', [LLAMA]: 'LlamaParse' }
const MARK_CLASS: Record<string, string> = { [MINI]: 'w-mini', [R1]: 'w-r1', [LLAMA]: 'w-llama' }

/** 비교할 두 모델 [a, b] */
type Pair = readonly [string, string]
const PAIRS: Pair[] = [
  [MINI, R1],
  [MINI, LLAMA],
  [R1, LLAMA],
]
const pairLabel = ([a, b]: Pair) => `level ${LEVELS[a]}·${LEVELS[b]}`

/** 칸 안에서 한 줄이 위에서 1/3쯤 오도록 스크롤한다(창 전체는 움직이지 않는다). */
function scrollToLine(pane: HTMLElement | null, line: number, smooth = true) {
  const el = pane?.querySelector(`[data-line="${line}"]`)
  if (!pane || !el) return
  const top = el.getBoundingClientRect().top - pane.getBoundingClientRect().top + pane.scrollTop - pane.clientHeight / 3
  pane.scrollTo({ top: Math.max(0, top), behavior: smooth ? 'smooth' : 'auto' })
}

/** 덩어리 n의 첫 줄로 두 칸을 스크롤한다. 한쪽에만 있는 덩어리면 그쪽 칸만 움직인다. */
function scrollToHunk(panes: Record<string, HTMLElement | null>, pair: Pair, diff: MdDiff | null, n: number, smooth = true) {
  const h = diff?.hunks[n]
  if (h?.a.length) scrollToLine(panes[pair[0]], h.a[0], smooth)
  if (h?.b.length) scrollToLine(panes[pair[1]], h.b[0], smooth)
}

function lineText(segments: Segment[] | undefined, line: string, model: string) {
  if (!segments) return line
  return segments.map((s, n) =>
    s.changed ? (
      <mark key={n} className={MARK_CLASS[model]}>
        {s.text}
      </mark>
    ) : (
      s.text
    ),
  )
}

/**
 * 원본 이미지 + level 1(r-1-mini)·level 2(r-1)의 .md를 모든 쪽에서 보인다(시안 E).
 * level 3(LlamaParse) 결과가 있는 쪽은 세 번째 칸으로 붙이고, 비교 쌍(1·2 / 1·3 / 2·3)을 고를 수 있다(기본 1·3).
 * 글자·상자 차이 표시는 고른 두 칸에만 한다. 글자 비교 규칙(블록 단위, 형식 차이 무시)은 compare.ts의 diffMd에 있다.
 * 위쪽 요약 줄에 상자 차이(칩)와 글자 차이 수를 보이고, 처음 열면 첫 글자 차이로 스크롤한다.
 */
export function ModelCompare({ page, base }: { page: PageRecord; base: string }) {
  const hasL3 = !!page.results[LLAMA]
  const shown: string[] = hasL3 ? [MINI, R1, LLAMA] : [MINI, R1]
  const pairs = hasL3 ? PAIRS : PAIRS.slice(0, 1)
  const [pair, setPair] = useState<Pair>(hasL3 ? PAIRS[1] : PAIRS[0])
  const [A, B] = pair
  const resA = page.results[A]
  const resB = page.results[B]
  const diff: MdDiff | null = useMemo(
    () => (resA && resB ? diffMd(resA.md, resB.md) : null),
    [resA, resB],
  )

  const boxes = useMemo(() => {
    const out: Record<string, ModelBox[]> = {}
    for (const m of [MINI, R1, LLAMA]) {
      const b = page.results[m]?.boxes
      if (b) out[m] = b
    }
    return out
  }, [page])
  const items = useMemo(
    () => (boxes[A] && boxes[B] ? compareBoxes(boxes[A], boxes[B], SHORT[A], SHORT[B]) : null),
    [boxes, A, B],
  )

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
    scrollToHunk(panes.current, pair, diff, n)
  }
  // 처음 열거나 쌍을 바꾸면 첫 글자 차이로 스크롤해 둔다. 쪽이 바뀌면 부모가 key로 새로 만든다.
  useEffect(() => scrollToHunk(panes.current, pair, diff, 0, false), [pair, diff])
  const choosePair = (p: Pair) => {
    setPair(p)
    setCur(0)
    setSel(null)
  }

  const linesOf = (m: string, ids: number[]) => ids.flatMap((i) => links[m]?.toLines[i] ?? [])
  const selectItem = (k: number) => {
    if (!items) return
    setSel(k)
    const it = items[k]
    for (const [m, ids] of [[A, it.a], [B, it.b]] as const) {
      const ls = linesOf(m, ids)
      if (ls.length) scrollToLine(panes.current[m], Math.min(...ls))
    }
  }
  const selItem = sel != null && items ? items[sel] : null
  const selected = new Set(selItem ? [...selItem.a.map((i) => `${A}:${i}`), ...selItem.b.map((j) => `${B}:${j}`)] : [])
  const selLines: Record<string, Set<number>> = {
    [A]: new Set(selItem ? linesOf(A, selItem.a) : []),
    [B]: new Set(selItem ? linesOf(B, selItem.b) : []),
  }
  const [hotModel, hotBox] = hot ? [hot.split(':')[0], Number(hot.split(':')[1])] : [null, -1]
  const hotLines = new Set(hotModel ? (links[hotModel]?.toLines[hotBox] ?? []) : [])

  // 상자를 누르면: 큰 차이에 든 상자면 그 칩을 고르고, 아니면 그 모델 .md에서 해당 줄로 간다.
  const onBoxClick = (key: string) => {
    const [m, i] = [key.split(':')[0], Number(key.split(':')[1])]
    const side = m === A ? 'a' : m === B ? 'b' : null
    const k = side ? (items?.findIndex((it) => it.major && it[side].includes(i)) ?? -1) : -1
    if (k >= 0) return selectItem(k)
    const ls = links[m]?.toLines[i] ?? []
    if (ls.length) scrollToLine(panes.current[m], ls[0])
  }

  const majors = items ? items.map((it, k) => [it, k] as const).filter(([it]) => it.major) : []
  const minor = items ? items.length - majors.length : 0

  return (
    <>
      {pairs.length > 1 && (
        <div className="diff-toolbar">
          <span>비교 쌍</span>
          {pairs.map((p) => (
            <button key={pairLabel(p)} type="button" className={`chip${p === pair ? ' active' : ''}`} onClick={() => choosePair(p)}>
              {pairLabel(p)}
            </button>
          ))}
          <span className="note">고른 두 칸에만 차이를 표시합니다.</span>
        </div>
      )}
      {diff && <DiffSummary diff={diff} names={[SHORT[A], SHORT[B]]} items={items} majors={majors} minor={minor} sel={sel} onSelect={selectItem} />}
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
          <span className="note">노란 줄 = 다른 단어가 든 줄, 색칠한 단어 = 다른 단어. 줄바꿈 위치, 빈 줄, 굵게·제목 대소문자 차이는 세지 않습니다.</span>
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
          // 고른 쌍이 아닌 칸은 차이 표시 없이 원문 그대로 보인다.
          const side = m === A ? 'a' : m === B ? 'b' : null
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
  names,
  items,
  majors,
  minor,
  sel,
  onSelect,
}: {
  diff: MdDiff
  names: [string, string]
  items: BoxDiffItem[] | null
  majors: (readonly [BoxDiffItem, number])[]
  minor: number
  sel: number | null
  onSelect: (k: number) => void
}) {
  const kindLabel = (k: BoxDiffItem['kind']) => (k === 'onlyA' ? `${names[0]}에만` : k === 'onlyB' ? `${names[1]}에만` : KIND_LABEL[k])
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
  majors.forEach(([it]) => counts.set(kindLabel(it.kind), (counts.get(kindLabel(it.kind)) ?? 0) + 1))
  const parts = [...counts].map(([k, n]) => `${k} ${n}`)
  if (diff.hunks.length) parts.push(`글자 ${diff.hunks.length}`)
  if (minor) parts.push(`위치만 조금 ${minor}`)
  const selItem = sel != null && items ? items[sel] : null
  const missing = selItem ? [selItem.a.length ? null : names[0], selItem.b.length ? null : names[1]].filter(Boolean) : []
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
          {n + 1}. {kindLabel(it.kind)}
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
