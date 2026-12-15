// 쪽 상세 화면에서 두 모델 결과를 비교한다: .md 줄·단어 차이, 상자끼리 차이, 상자 ↔ .md 줄.
import type { ModelBox } from './types'

type Op = ['same' | 'a' | 'b', number, number]

/** 두 배열의 LCS로 같음(same)·a에만(a)·b에만(b) 순서를 만든다. */
function lcs<T>(a: T[], b: T[], eq: (x: T, y: T) => boolean): Op[] {
  const n = a.length
  const m = b.length
  const dp = Array.from({ length: n + 1 }, () => new Int32Array(m + 1))
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      dp[i][j] = eq(a[i], b[j]) ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
  const ops: Op[] = []
  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (eq(a[i], b[j])) ops.push(['same', i++, j++])
    else if (dp[i + 1][j] >= dp[i][j + 1]) ops.push(['a', i++, -1])
    else ops.push(['b', -1, j++])
  }
  while (i < n) ops.push(['a', i++, -1])
  while (j < m) ops.push(['b', -1, j++])
  return ops
}

/** 한 줄을 이루는 조각. changed면 상대 모델과 다른 단어다. */
export interface Segment {
  text: string
  changed: boolean
}

export interface MdDiff {
  /** mini(a), r-1(b)의 줄 */
  a: string[]
  b: string[]
  /** 다른 줄 덩어리. 각 덩어리의 a·b 줄 번호 */
  hunks: { a: number[]; b: number[] }[]
  /** 줄 번호 → 덩어리 번호 */
  hunkOfA: Map<number, number>
  hunkOfB: Map<number, number>
  /** 다른 줄의 단어 조각. 같은 줄은 없다. */
  segA: Map<number, Segment[]>
  segB: Map<number, Segment[]>
}

const isSpace = (t: string) => t !== '\n' && /^\s+$/.test(t)
const tokens = (lines: string[]) => lines.flatMap((l) => [...l.split(/(\s+)/).filter(Boolean), '\n'])

/** 덩어리 안 줄들을 단어 단위로 비교해 줄마다 조각으로 나눈다. */
function wordSegments(linesA: string[], linesB: string[]): [Segment[][], Segment[][]] {
  const ta = tokens(linesA)
  const tb = tokens(linesB)
  const ops = lcs(ta, tb, (x, y) => x === y || (isSpace(x) && isSpace(y)))
  const changedA = new Set(ops.filter((o) => o[0] === 'a').map((o) => o[1]))
  const changedB = new Set(ops.filter((o) => o[0] === 'b').map((o) => o[2]))
  const split = (toks: string[], changed: Set<number>) => {
    const out: Segment[][] = [[]]
    toks.forEach((t, n) => {
      if (t === '\n') return out.push([])
      out[out.length - 1].push({ text: t, changed: changed.has(n) && !isSpace(t) })
    })
    out.pop()
    return out
  }
  return [split(ta, changedA), split(tb, changedB)]
}

/**
 * 두 .md의 줄 단위 차이. 빈 줄만 다른 것은 차이로 세지 않는다(r-1은 문단 사이 빈 줄을 덜 넣는다).
 * 줄 앞뒤 공백도 무시한다.
 */
export function diffMd(mdA: string, mdB: string): MdDiff {
  const a = mdA.split('\n')
  const b = mdB.split('\n')
  const ia = a.flatMap((l, i) => (l.trim() ? [i] : []))
  const ib = b.flatMap((l, i) => (l.trim() ? [i] : []))
  const ops = lcs(
    ia.map((i) => a[i].trim()),
    ib.map((i) => b[i].trim()),
    (x, y) => x === y,
  )
  const hunks: MdDiff['hunks'] = []
  let cur: MdDiff['hunks'][number] | null = null
  for (const [t, x, y] of ops) {
    if (t === 'same') {
      cur = null
      continue
    }
    if (!cur) hunks.push((cur = { a: [], b: [] }))
    if (t === 'a') cur.a.push(ia[x])
    else cur.b.push(ib[y])
  }
  const hunkOfA = new Map<number, number>()
  const hunkOfB = new Map<number, number>()
  const segA = new Map<number, Segment[]>()
  const segB = new Map<number, Segment[]>()
  hunks.forEach((h, k) => {
    const [sa, sb] = wordSegments(
      h.a.map((i) => a[i]),
      h.b.map((i) => b[i]),
    )
    h.a.forEach((i, n) => (hunkOfA.set(i, k), segA.set(i, sa[n])))
    h.b.forEach((i, n) => (hunkOfB.set(i, k), segB.set(i, sb[n])))
  })
  return { a, b, hunks, hunkOfA, hunkOfB, segA, segB }
}

// ---- 상자 ----

type Bbox = ModelBox['bbox']
const area = (b: Bbox) => b[2] * b[3]
function inter(a: Bbox, b: Bbox): number {
  const w = Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])
  const h = Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1])
  return w > 0 && h > 0 ? w * h : 0
}
export function iou(a: Bbox, b: Bbox): number {
  const i = inter(a, b)
  return i / (area(a) + area(b) - i || 1)
}

/**
 * merge: r-1이 mini 상자 여러 개를 하나로 · split: mini가 r-1 상자 여러 개를 하나로
 * label: 같은 자리, 종류 다름 · shift: 같은 상자, 위치 조금 다름 · onlyA/onlyB: 한쪽에만 있음
 */
export type BoxDiffKind = 'merge' | 'split' | 'label' | 'shift' | 'onlyA' | 'onlyB'

export interface BoxDiffItem {
  kind: BoxDiffKind
  /** mini 상자 번호 */
  a: number[]
  /** r-1 상자 번호 */
  b: number[]
  /** shift만 false. 화면은 major만 칩으로 보인다. */
  major: boolean
  /** 화면에 보일 한 줄 설명 */
  text: string
}

// 판정 기준. 실제 10쪽에서 그럴듯했던 값이고, 더 많은 쪽에서 맞는지는 아직 모른다.
const CONTAINED = 0.6 // 다른 상자 안에 자기 넓이의 이 비율 이상이 들어가면 "그 안에 있다"
const SAME_BOX = 0.5 // 겹침(IoU)이 이 이상이면 같은 상자
const EXACT_BOX = 0.85 // 같은 상자 중 겹침이 이 미만이면 "위치 조금 다름"

/** mini 상자(A)와 비교 모델 상자(B, 이름 nameB)를 맞춰 차이 항목을 위에서 아래 순서로 만든다. 같은 상자는 넣지 않는다. */
export function compareBoxes(A: ModelBox[], B: ModelBox[], nameB = 'r-1'): BoxDiffItem[] {
  const usedA = new Set<number>()
  const usedB = new Set<number>()
  const items: Omit<BoxDiffItem, 'major'>[] = []
  const inside = (x: ModelBox, y: ModelBox) => inter(x.bbox, y.bbox) / (area(x.bbox) || 1) >= CONTAINED
  const labels = (boxes: ModelBox[], ids: number[]) => [...new Set(ids.map((i) => boxes[i].label))].join(', ')

  B.forEach((b, j) => {
    const kids = A.flatMap((a, i) => (!usedA.has(i) && inside(a, b) ? [i] : []))
    if (kids.length < 2) return
    kids.forEach((i) => usedA.add(i))
    usedB.add(j)
    items.push({ kind: 'merge', a: kids, b: [j], text: `${nameB}이(가) mini 상자 ${kids.length}개(${labels(A, kids)})를 하나(${b.label})로 합침` })
  })
  A.forEach((a, i) => {
    if (usedA.has(i)) return
    const kids = B.flatMap((b, j) => (!usedB.has(j) && inside(b, a) ? [j] : []))
    if (kids.length < 2) return
    kids.forEach((j) => usedB.add(j))
    usedA.add(i)
    items.push({ kind: 'split', a: [i], b: kids, text: `mini가 ${nameB} 상자 ${kids.length}개(${labels(B, kids)})를 하나(${a.label})로 합침` })
  })
  A.forEach((a, i) => {
    if (usedA.has(i)) return
    let best = -1
    let bestIou = 0
    B.forEach((b, j) => {
      const v = usedB.has(j) ? 0 : iou(a.bbox, b.bbox)
      if (v > bestIou) [best, bestIou] = [j, v]
    })
    if (best < 0 || bestIou < SAME_BOX) return
    usedA.add(i)
    usedB.add(best)
    const b = B[best]
    if (a.label !== b.label)
      items.push({ kind: 'label', a: [i], b: [best], text: `같은 자리, 종류가 다름: mini ${a.label} / ${nameB} ${b.label}` })
    else if (bestIou < EXACT_BOX)
      items.push({ kind: 'shift', a: [i], b: [best], text: `같은 상자(${a.label}), 위치가 조금 다름 (겹침 ${Math.round(bestIou * 100)}%)` })
  })
  A.forEach((a, i) => usedA.has(i) || items.push({ kind: 'onlyA', a: [i], b: [], text: `mini에만 있는 상자 (${a.label})` }))
  B.forEach((b, j) => usedB.has(j) || items.push({ kind: 'onlyB', a: [], b: [j], text: `${nameB}에만 있는 상자 (${b.label})` }))

  const top = (it: Omit<BoxDiffItem, 'major'>) => Math.min(...it.a.map((i) => A[i].bbox[1]), ...it.b.map((j) => B[j].bbox[1]))
  return items.sort((x, y) => top(x) - top(y)).map((it) => ({ ...it, major: it.kind !== 'shift' }))
}

// ---- 상자 ↔ .md 줄 ----

const normText = (s: string) =>
  s
    .replace(/^\s*(#+|[-*+]|>)\s+/, '')
    .replace(/[*_`]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()

/**
 * 상자 글자가 .md 몇째 줄에 있는지. 상자 글자의 줄마다 앞 30자를 .md 줄에서 찾는 근사라,
 * 표·수식처럼 .md에서 모양이 바뀌는 글자는 못 찾을 수 있다.
 */
export function boxLines(text: string, mdLines: string[]): number[] {
  const normed = mdLines.map(normText)
  const out = new Set<number>()
  for (const raw of text.split('\n')) {
    const key = normText(raw).slice(0, 30)
    if (key.length < 2) continue
    const i = normed.findIndex((l) => l && (l.includes(key) || (l.length >= 8 && key.startsWith(l))))
    if (i >= 0) out.add(i)
  }
  return [...out].sort((x, y) => x - y)
}
