// 규칙 찾기 화면의 순수 함수: 입력 검사, 요청 만들기, 쉬운 말로 바꾸기, 쪽 거르기.
import type { Estimate, EstimateRequest, JobEvent, JobStatus, JobSummary, PageRef, ParserList, RuleResult, SamplePageItem, UploadResult } from './api'

/** 샘플 최소 쪽 수. 서버도 같은 값으로 막는다. */
export const MIN_PAGES = 2
export const MAX_ITERATIONS = 3

/** 시작 전까지의 입력. 메모리에만 두어 새로고침하면 사라진다. */
export interface Draft {
  upload: UploadResult | null
  picked: PageRef[]
  cheap: string
  expensive: string
  /** 퍼센트로 적은 글. 처음 값은 정하지 않아 비워 둔다. */
  tolerance: string
  iterations: number
  /** 추정한 조건(estimateKey)과 그 결과. 조건이 바뀌면 다시 추정해야 한다. */
  estimated: { key: string; estimate: Estimate } | null
}

export const EMPTY_DRAFT: Draft = {
  upload: null,
  picked: [],
  cheap: '',
  expensive: '',
  tolerance: '',
  iterations: MAX_ITERATIONS,
  estimated: null,
}

// ---- 지우기 ----

/** 입력 화면에서 올린 문서는 아직 어느 작업도 쓰지 않는다(시작하면 입력을 비운다). */
export const UPLOAD_WARNING = '올린 문서를 서버에서 지웁니다. 되돌릴 수 없습니다.'

/** 작업 지우기. 올린 문서는 서버가 쪽 비교와 이어하기에 쓰므로, 같은 문서를 쓰는 다른 작업이 있으면 남긴다. */
export const JOB_DELETE_WARNING =
  '이 문서의 결과와 쪽 이미지를 서버에서 지웁니다. 되돌릴 수 없습니다. 올린 PDF는 같은 PDF를 쓰는 다른 작업이 없을 때만 함께 지웁니다.'

/** 올린 문서를 비운 입력. 파서와 허용 오차는 그대로 둔다. 문서를 지웠을 때와 작업을 시작했을 때 쓴다. */
export const NO_UPLOAD = { upload: null, picked: [], estimated: null }

// ---- 쪽 고르기 ----

/**
 * 인쇄 창의 쪽 범위 글('1-5, 8')을 쪽 번호로. 빈 글은 빈 목록이다.
 * 형식이 틀렸거나 1~total을 벗어나면 null.
 */
export function parsePageRange(text: string, total: number): number[] | null {
  const pages = new Set<number>()
  for (const part of text.split(',').map((t) => t.trim()).filter(Boolean)) {
    const match = /^(\d+)(?:\s*[-~]\s*(\d+))?$/.exec(part)
    if (!match) return null
    const first = Number(match[1])
    const last = Number(match[2] ?? match[1])
    if (first < 1 || last > total || first > last) return null
    for (let page = first; page <= last; page++) pages.add(page)
  }
  return [...pages].sort((a, b) => a - b)
}

/** 쪽 번호를 이어진 것끼리 묶어 적는다. [1,2,3,5] → '1-3, 5' */
export function formatPageRange(pages: number[]): string {
  const runs: [number, number][] = []
  for (const page of [...pages].sort((a, b) => a - b)) {
    const run = runs.at(-1)
    if (run && page === run[1] + 1) run[1] = page
    else runs.push([page, page])
  }
  return runs.map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(', ')
}

/** 파일 하나에서 고른 쪽을 바꾼다. 다른 파일에서 고른 쪽은 그대로 둔다. */
export function setFilePages(picked: PageRef[], file: string, pages: number[]): PageRef[] {
  return [...picked.filter((p) => p.file !== file), ...pages.map((page) => ({ file, page }))]
}

// ---- 입력 검사와 요청 만들기 ----

/** 퍼센트 글을 서버가 받는 0~1 값으로. 숫자가 아니거나 범위를 벗어나면 null. */
export function parseTolerance(text: string): number | null {
  if (!/^\d+(\.\d+)?$/.test(text.trim())) return null
  const value = Number(text) / 100
  return value <= 1 ? value : null
}

/** 비용 추정에 필요한데 아직 안 된 것. 비어 있으면 추정할 수 있다. */
export function estimateProblems(draft: Draft, list: ParserList): string[] {
  const out: string[] = []
  if (!draft.upload) out.push('PDF를 올려 주세요.')
  else if (draft.picked.length < MIN_PAGES) out.push(`샘플 쪽을 ${MIN_PAGES}쪽 이상 골라 주세요.`)
  const cost = (name: string) => list.parsers.find((p) => p.name === name)?.cost_per_page
  const [cheap, expensive] = [cost(draft.cheap), cost(draft.expensive)]
  if (cheap == null || expensive == null) out.push('파서 2개를 골라 주세요.')
  else if (cheap >= expensive) out.push('저렴한 파서의 가격이 비싼 파서보다 낮아야 합니다.')
  return out
}

/** 시작에 더 필요한 것. remaining은 남은 금액이고, 모르면 null이다(그때는 서버가 막는다). */
export function startProblems(draft: Draft, estimate: Estimate, remaining: number | null): string[] {
  const out: string[] = []
  if (parseTolerance(draft.tolerance) == null) out.push('허용 오차를 0~100 사이 숫자로 적어 주세요.')
  if (remaining != null && estimate.total_usd_approx > remaining + 1e-9) {
    out.push(`추정 비용 ${money(estimate.total_usd_approx)}이 남은 금액 ${money(remaining)}보다 커서 시작할 수 없습니다. 쪽을 줄이거나 다른 파서를 골라 주세요.`)
  }
  return out
}

export function estimateRequest(draft: Draft): EstimateRequest {
  const order = draft.upload?.files.map((f) => f.name) ?? []
  return {
    upload_id: draft.upload?.upload_id ?? '',
    pages: [...draft.picked].sort((a, b) => order.indexOf(a.file) - order.indexOf(b.file) || a.page - b.page),
    cheap: draft.cheap,
    expensive: draft.expensive,
  }
}

export const estimateKey = (draft: Draft) => JSON.stringify(estimateRequest(draft))

/** 지금 조건으로 받은 추정만 돌려준다. 쪽이나 파서를 바꿨으면 null. */
export function currentEstimate(draft: Draft): Estimate | null {
  return draft.estimated?.key === estimateKey(draft) ? draft.estimated.estimate : null
}

// ---- 내 문서 ----

/** 목록에 보일 문서 이름. 파일이 여럿이면 첫 파일 외 몇 개로 줄인다. */
export function docTitle(job: Pick<JobSummary, 'files'>): string {
  const [first, ...rest] = job.files
  if (!first) return '올린 PDF를 지운 작업'
  return rest.length ? `${first} 외 ${rest.length}개` : first
}

/** 서버 시각(2026-12-26T14:10:05+09:00)을 서버 시간대 그대로 12-26 14:10으로 줄인다. */
export function shortTime(iso: string): string {
  return /^\d{4}-(\d\d-\d\d)T(\d\d:\d\d)/.exec(iso)?.slice(1).join(' ') ?? iso
}

export type DocAction = 'progress' | 'resume' | 'result' | 'pages' | 'delete'

/** 상태별 목록 버튼. 올린 PDF를 지운 작업은 쪽 비교와 이어하기를 할 수 없어(서버가 PDF를 다시 읽는다) 그 버튼을 뺀다. */
export function docActions(job: Pick<JobSummary, 'status' | 'files'>): DocAction[] {
  const hasPdf = job.files.length > 0
  switch (job.status) {
    case 'queued':
    case 'running':
    case 'stopping':
      return ['progress']
    case 'stopped':
    case 'failed':
      return hasPdf ? ['resume', 'delete'] : ['progress', 'delete']
    case 'finished':
      return hasPdf ? ['result', 'pages', 'delete'] : ['result', 'delete']
  }
}

// ---- 쉬운 말 ----

/** 작은 금액이 많아 1달러 미만은 소수 넷째 자리까지 보인다. */
export function money(value: number | null): string {
  return value == null ? '-' : `$${value.toFixed(value >= 1 ? 2 : 4)}`
}

/** 0~1 값을 소수 첫째 자리 퍼센트로. */
export function rate(value: number | null): string {
  return value == null ? '-' : `${Number((value * 100).toFixed(1))}%`
}

export function savingsText(savings: number | null): string {
  if (savings == null) return '아직 없음'
  return savings >= 0 ? `${rate(savings)} 절약` : `${rate(-savings)} 더 듦`
}

export const STATUS_LABEL: Record<JobStatus, string> = {
  queued: '차례를 기다리는 중',
  running: '찾는 중',
  stopping: '지금 쪽을 끝내고 멈추는 중',
  stopped: '멈춤',
  finished: '끝남',
  failed: '오류로 멈춤',
}

// 엔진의 기본 질문(src/parser_router/questions.py). 새로 만든 질문은 여기에 없어 질문 글을 그대로 보인다.
const QUESTION_LABEL: Record<string, string> = {
  has_table: '표가 있다',
  has_merged_cells: '표에 합쳐진 칸이 있다',
  multi_row_header: '표 머리글이 두 줄 이상이다',
  blank_cells_in_table: '표에 묶음의 일부로 보이는 빈 칸이 있다',
  nested_table: '표 안에 표가 있다',
  table_flattened_to_lines: '표가 줄글로 풀려 있다',
  designed_layout: '안내 책자처럼 꾸민 쪽이다',
  handwritten_text: '손글씨가 많다',
  has_chart: '차트가 있다',
}

export function questionLabel(id: string, added: RuleResult['added_questions'] = []): string {
  return QUESTION_LABEL[id] ?? added.find((q) => q.id === id)?.instructions ?? id
}

export function ruleText(rule: RuleResult['rules'][number], added: RuleResult['added_questions']): string {
  return `“${questionLabel(rule.question, added)}”일 확률이 ${rate(rule.threshold)} 이상이면 ${rule.parser}로 보냅니다.`
}

export function eventText(e: JobEvent): string {
  switch (e.type) {
    case 'iteration_start':
      return `${e.iteration}번째 반복 시작 (질문 ${e.questions}개)`
    case 'page_start':
      return `${e.page}/${e.pages}쪽 처리 시작`
    case 'page_done':
      return `${e.page}/${e.pages}쪽 끝남 (${e.cost_usd ? money(e.cost_usd) : '저장된 결과 사용, 추가 비용 없음'})`
    case 'iteration_done':
      return `${e.iteration}번째 반복 끝남 (${e.savings == null ? '아직 규칙을 못 찾음' : savingsText(e.savings)})`
    case 'questions_generating':
      return '놓친 쪽을 잡을 새 질문을 만드는 중'
    case 'questions_added':
      return `새 질문 ${e.count}개를 더함`
    case 'stopped':
      return `멈춤: ${e.stop_reason}`
    default:
      return e.type
  }
}

/** 화면에 보이는 작업 번호: `j_` 뒤 앞 8자. 서버 로그의 job= 값(server/logs.py의 job_tag)과 같아 로그에서 찾을 때 쓴다. */
export function jobTag(jobId: string): string {
  return jobId.replace(/^j_/, '').slice(0, 8)
}

/** 글을 복사하고 됐는지 돌려준다. 클립보드가 없거나(http 주소) 거절되면 오류 없이 false다. */
export async function copyText(text: string, clipboard: Pick<Clipboard, 'writeText'> | undefined): Promise<boolean> {
  if (!clipboard) return false
  try {
    await clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

/** '진행과정'의 반복 하나. key는 그 반복을 연 이벤트 번호라 새 이벤트가 와도 바뀌지 않는다. */
export interface IterationLog {
  key: string
  title: string
  /** 지금 진행 중인 반복(작업이 돌고 있고 마지막 반복)이면 true. 처음에 이것만 펼친다. */
  current: boolean
  /** strong은 text 안에서 굵게 보일 부분(파서를 부른 쪽의 총액 '$…'). */
  lines: { key: string; text: string; strong?: string }[]
}

/**
 * 이벤트를 오래된 것부터 반복별로 묶는다. iteration_start마다 새 반복을 연다.
 * 이어하기는 1번째 반복부터 다시 하므로 같은 번호가 또 나올 수 있다. 그래서 번호가 아니라 순서로 묶는다.
 * 쪽은 page_start와 page_done을 합쳐 한 줄로, 질문 만들기도 시작과 끝을 합쳐 한 줄로 보인다.
 * active는 작업이 아직 도는지(끝나지 않은 쪽을 '진행 중'으로 볼지)다.
 */
export function groupEvents(events: JobEvent[], active: boolean): IterationLog[] {
  type Group = { first: JobEvent; iteration: number | null; questions?: number; done?: JobEvent; stopped: boolean; resumed: boolean; lines: Map<string, JobEvent[]> }
  const groups: Group[] = []
  const open = (first: JobEvent, iteration: number | null) => {
    // 앞에 반복이 있었는데 1번째가 또 열리면 이어하기다
    const group: Group = { first, iteration, questions: first.questions, stopped: false, resumed: iteration === 1 && groups.length > 0, lines: new Map() }
    groups.push(group)
    return group
  }
  for (const e of events) {
    const group = e.type === 'iteration_start' ? open(e, e.iteration ?? null) : (groups.at(-1) ?? open(e, null))
    if (e.type === 'iteration_start') continue
    if (e.type === 'iteration_done') {
      group.done = e
      continue
    }
    if (e.type === 'stopped') group.stopped = true
    const lineKey = e.type === 'page_start' || e.type === 'page_done' ? `page-${e.page}` : e.type.startsWith('questions_') ? 'questions' : `n-${e.n}`
    group.lines.set(lineKey, [...(group.lines.get(lineKey) ?? []), e])
  }

  return groups.map((g, i) => {
    const current = active && i === groups.length - 1
    const prev = groups[i - 1]
    const newQuestions = prev?.iteration === (g.iteration ?? 0) - 1 && g.questions != null && prev.questions != null ? g.questions - prev.questions : null
    const work =
      g.iteration == null ? '준비' :
      g.iteration === 1 ? (g.resumed ? '이어하기: 저장 안 된 쪽만 파싱+Jev' : '파싱+Jev') :
      newQuestions == null ? '새 질문만 Jev에 확인' : `새 질문 ${newQuestions}개만 Jev에 확인`
    const status =
      g.done ? (g.done.savings == null ? '규칙 못 찾음' : savingsText(g.done.savings)) :
      g.stopped ? '멈춤' : current ? '진행 중' : '끝나지 않음'
    const title = [g.iteration == null ? null : `${g.iteration}번째`, work, status].filter(Boolean).join(' · ')
    const lines = [...g.lines].map(([key, es]) => {
      const total = pageTotal(es.at(-1)!)
      return { key, text: lineText(es, g.iteration ?? 1, current), ...(total && { strong: total }) }
    })
    return { key: `i-${g.first.n}`, title, current, lines }
  })
}

/**
 * 쪽 하나에 이번에 쓴 비용. parser_usd가 있으면 파서별과 Jev로 나눠 보이고, 쓴 것이 없으면 저장된 결과를 쓴 것이다.
 * parser_usd가 없는 예전 이벤트는 합계(cost_usd)만 있다. 1번째 반복의 합계는 파서+Jev라 'Jev'를 붙이지 않는다.
 */
function pageCost(e: JobEvent, iteration: number): string {
  if (e.parser_usd) {
    const parts = Object.entries(e.parser_usd).map(([name, usd]) => `${name} ${money(usd)}`)
    if (e.jev_usd) parts.push(`Jev ${money(e.jev_usd)}`)
    const total = pageTotal(e)
    if (total) return `${total} (${parts.join(' · ')})`
    return parts.length ? parts.join(' · ') : '저장된 결과 사용'
  }
  return !e.cost_usd ? '저장된 결과 사용' : iteration === 1 ? money(e.cost_usd) : `Jev ${money(e.cost_usd)}`
}

/** 파서를 부른 쪽(page_done에 parser_usd가 하나라도 있음)의 총액 글('$…'). 총액은 cost_usd다. 그 밖에는 null. */
function pageTotal(e: JobEvent): string | null {
  return e.type === 'page_done' && e.parser_usd && Object.keys(e.parser_usd).length ? money(e.cost_usd ?? null) : null
}

/** 한 줄로 합친 이벤트들의 글. 1번째 반복의 쪽 비용은 파서+Jev 합이라 'Jev'를 붙이지 않는다. */
function lineText(es: JobEvent[], iteration: number, current: boolean): string {
  const last = es.at(-1)!
  const unfinished = current ? '… ' : '✗ '
  switch (last.type) {
    case 'page_start':
      return `${unfinished}${last.page}/${last.pages}쪽 ${current ? (iteration === 1 ? '처리 중' : '확인 중') : '끝나지 않음'}`
    case 'page_done':
      return `✓ ${last.page}/${last.pages}쪽 ${pageCost(last, iteration)}`
    case 'questions_generating':
      return `${unfinished}놓친 쪽을 잡을 새 질문 ${current ? '만드는 중' : '만들기 끝나지 않음'}`
    case 'questions_added':
      return `✓ 새 질문 ${last.count}개를 더함${last.cost_usd ? ` (질문 만들기 ${money(last.cost_usd)})` : ''}`
    case 'stopped':
      return `■ 멈춤: ${last.stop_reason}`
    default:
      return eventText(last)
  }
}

// ---- 쪽 거르기 ----

export const PAGE_FILTERS = [
  { id: 'all', label: '전체', match: () => true },
  { id: 'sent', label: '비싼 파서로 보낸 쪽', match: (p: SamplePageItem) => p.sent },
  { id: 'kept', label: '저렴한 파서로 끝낸 쪽', match: (p: SamplePageItem) => !p.sent },
  { id: 'missed', label: '차이가 큰데 안 보낸 쪽', match: (p: SamplePageItem) => p.missed },
] as const

export type PageFilter = (typeof PAGE_FILTERS)[number]['id']

export function isPageFilter(value: string | null): value is PageFilter {
  return PAGE_FILTERS.some((f) => f.id === value)
}

export function filterSamplePages(pages: SamplePageItem[], filter: PageFilter): SamplePageItem[] {
  return pages.filter(PAGE_FILTERS.find((f) => f.id === filter)!.match)
}
