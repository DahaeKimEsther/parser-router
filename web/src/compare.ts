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
  /** 비교하는 두 모델(a, b)의 줄. 기본은 mini(a), r-1(b) */
  a: string[]
  b: string[]
  /** 차이 덩어리. 각 덩어리에서 다른 단어가 든 a·b 원본 줄 번호 */
  hunks: { a: number[]; b: number[] }[]
  /** 줄 번호 → 덩어리 번호 */
  hunkOfA: Map<number, number>
  hunkOfB: Map<number, number>
  /** 다른 줄의 단어 조각. 같은 줄은 없다. */
  segA: Map<number, Segment[]>
  segB: Map<number, Segment[]>
}

const isSpace = (t: string) => /^\s+$/.test(t)
const isHeading = (line: string) => /^\s*#/.test(line)
const stripBold = (text: string) => text.replace(/\*\*|<\/?b>/g, '')

/**
 * 형식 차이를 지운 글. 굵게(`**`, `<b>`)를 빼고, 제목 줄(#)은 대소문자를 무시한다.
 * 모델마다 형식이 달라(예: LlamaParse는 제목을 대문자로, 굵게를 `**`로 쓰고 r-1 계열은 `<b>`로 쓴다) 모든 비교에 쓴다.
 */
export function normalizeFormat(text: string, heading: boolean): string {
  const s = stripBold(text)
  return heading ? s.toLowerCase() : s
}

/** 비교 단위. 이어지는 일반 글 줄은 한 문단(여러 줄, para)이고, 나머지는 줄 하나다. */
interface Unit {
  lines: number[]
  key: string
  para: boolean
}

// 합치지 않고 줄마다 따로 비교하는 줄: 제목, 목록 항목, 마크다운 표, 인용, HTML 표 태그. 코드 블록 안 줄도 따로 둔다.
const STANDALONE = /^\s*(#|[-*+]\s|\d+[.)]\s|\||>)|<\/?(table|thead|tbody|tr|td|th)\b/i
const FENCE = /^\s*```/

/** .md 줄들을 비교 단위로 나눈다. 빈 줄은 문단을 끊을 뿐 단위가 되지 않는다. */
function units(lines: string[]): Unit[] {
  const key = (i: number) => normalizeFormat(lines[i], isHeading(lines[i])).replace(/\s+/g, ' ').trim()
  const out: Unit[] = []
  let para: number[] = []
  let inCode = false
  const flush = () => {
    if (para.length) out.push({ lines: para, key: para.map(key).join(' '), para: true })
    para = []
  }
  lines.forEach((l, i) => {
    const fence = FENCE.test(l)
    if (!l.trim() && !fence) return flush()
    if (fence || inCode || STANDALONE.test(l)) {
      flush()
      out.push({ lines: [i], key: key(i), para: false })
      if (fence) inCode = !inCode
      return
    }
    para.push(i)
  })
  flush()
  return out
}

/** 비교할 단어 하나. n은 원본 줄을 공백 포함해 나눈 조각 번호다. */
interface Word {
  line: number
  n: number
  key: string
  heading: boolean
}

const pieces = (line: string) => line.split(/(\s+)/).filter(Boolean)

/** 줄들의 단어. 형식 표시만 있는 조각(예: "**")은 단어로 세지 않는다. */
function words(lines: string[], idx: number[]): Word[] {
  return idx.flatMap((i) =>
    pieces(lines[i]).flatMap((t, n) => {
      const key = stripBold(t)
      return isSpace(t) || !key ? [] : [{ line: i, n, key, heading: isHeading(lines[i]) }]
    }),
  )
}

const sameWord = (x: Word, y: Word) =>
  x.key === y.key || ((x.heading || y.heading) && x.key.toLowerCase() === y.key.toLowerCase())

/**
 * 두 .md의 글자 차이. 줄이 아니라 블록 단위로 비교해 모델이 줄을 어디서 끊는지는 차이로 세지 않는다.
 * 빈 줄 사이의 이어지는 일반 글 줄은 공백 하나로 이어 한 문단으로 비교하고, 제목·목록·표·코드·인용은 줄마다 비교한다.
 * 형식 차이(normalizeFormat)도 세지 않는다. 결과의 줄 번호는 원본 줄이며, 다른 단어가 든 줄만 덩어리에 들어간다.
 */
export function diffMd(mdA: string, mdB: string): MdDiff {
  const a = mdA.split('\n')
  const b = mdB.split('\n')
  const ua = units(a)
  const ub = units(b)
  const ops = lcs(ua, ub, (x, y) => x.key === y.key)

  // 같지 않은 단위가 이어진 묶음
  const groups: { a: Unit[]; b: Unit[] }[] = []
  let cur: (typeof groups)[number] | null = null
  for (const [t, x, y] of ops) {
    if (t === 'same') {
      cur = null
      continue
    }
    if (!cur) groups.push((cur = { a: [], b: [] }))
    if (t === 'a') cur.a.push(ua[x])
    else cur.b.push(ub[y])
  }

  const hunks: MdDiff['hunks'] = []
  const hunkOfA = new Map<number, number>()
  const hunkOfB = new Map<number, number>()
  const segA = new Map<number, Segment[]>()
  const segB = new Map<number, Segment[]>()
  for (const g of groups) {
    // 묶음 안 단어를 비교해, 다른 단어와 그 단어가 든 원본 줄만 남긴다.
    const wa = words(a, g.a.flatMap((u) => u.lines))
    const wb = words(b, g.b.flatMap((u) => u.lines))
    const wops = lcs(wa, wb, sameWord)
    const changedA = new Set(wops.filter((o) => o[0] === 'a').map((o) => `${wa[o[1]].line}:${wa[o[1]].n}`))
    const changedB = new Set(wops.filter((o) => o[0] === 'b').map((o) => `${wb[o[2]].line}:${wb[o[2]].n}`))
    const linesOf = (changed: Set<string>) => [...new Set([...changed].map((k) => Number(k.split(':')[0])))].sort((p, q) => p - q)
    let h = { a: linesOf(changedA), b: linesOf(changedB) }
    if (!h.a.length && !h.b.length) {
      // 단어는 같은데 단위가 다르다. 문단끼리면 문단을 나눈 곳만 다른 것이라 세지 않고,
      // 표·목록·코드·제목·인용이 끼면 줄 나눔(구조)이 다른 것이라 그 단위의 줄 전체를 차이로 둔다.
      const structural = (us: Unit[]) => us.filter((u) => !u.para).flatMap((u) => u.lines)
      h = { a: structural(g.a), b: structural(g.b) }
      if (!h.a.length && !h.b.length) continue
    }
    const k = hunks.length
    hunks.push(h)
    const segs = (line: string, i: number, changed: Set<string>) =>
      pieces(line).map((text, n) => ({ text, changed: changed.has(`${i}:${n}`) }))
    h.a.forEach((i) => (hunkOfA.set(i, k), segA.set(i, segs(a[i], i, changedA))))
    h.b.forEach((i) => (hunkOfB.set(i, k), segB.set(i, segs(b[i], i, changedB))))
  }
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

/** A 모델 상자와 B 모델 상자를 맞춰 차이 항목을 위에서 아래 순서로 만든다. 같은 상자는 넣지 않는다. 이름은 설명 글에 쓴다. */
export function compareBoxes(A: ModelBox[], B: ModelBox[], nameA = 'mini', nameB = 'r-1'): BoxDiffItem[] {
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
    items.push({ kind: 'merge', a: kids, b: [j], text: `${nameB}이(가) ${nameA} 상자 ${kids.length}개(${labels(A, kids)})를 하나(${b.label})로 합침` })
  })
  A.forEach((a, i) => {
    if (usedA.has(i)) return
    const kids = B.flatMap((b, j) => (!usedB.has(j) && inside(b, a) ? [j] : []))
    if (kids.length < 2) return
    kids.forEach((j) => usedB.add(j))
    usedA.add(i)
    items.push({ kind: 'split', a: [i], b: kids, text: `${nameA}${nameA === 'mini' ? '가' : '이(가)'} ${nameB} 상자 ${kids.length}개(${labels(B, kids)})를 하나(${a.label})로 합침` })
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
      items.push({ kind: 'label', a: [i], b: [best], text: `같은 자리, 종류가 다름: ${nameA} ${a.label} / ${nameB} ${b.label}` })
    else if (bestIou < EXACT_BOX)
      items.push({ kind: 'shift', a: [i], b: [best], text: `같은 상자(${a.label}), 위치가 조금 다름 (겹침 ${Math.round(bestIou * 100)}%)` })
  })
  A.forEach((a, i) => usedA.has(i) || items.push({ kind: 'onlyA', a: [i], b: [], text: `${nameA}에만 있는 상자 (${a.label})` }))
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
