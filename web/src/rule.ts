// 규칙 찾기 화면의 순수 함수: 입력 검사, 요청 만들기, 쉬운 말로 바꾸기, 쪽 거르기.
import type { Estimate, EstimateRequest, JobEvent, JobStatus, KeyFields, PageRef, ParserList, RuleResult, SamplePageItem, UploadResult } from './api'

/** 샘플 최소 쪽 수. 서버도 같은 값으로 막는다. */
export const MIN_PAGES = 2
export const MAX_ITERATIONS = 10

/** 시작 전까지의 입력. 키가 들어 있으므로 저장소·주소·콘솔에 쓰지 않는다. */
export interface Draft {
  upload: UploadResult | null
  picked: PageRef[]
  cheap: string
  expensive: string
  /** 퍼센트로 적은 글. 처음 값은 정하지 않아 비워 둔다. */
  tolerance: string
  iterations: number
  /** 키 이름 → 값 */
  keys: Record<string, string>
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
  keys: {},
  estimated: null,
}

// ---- 지우기 ----

/** 올린 문서를 지우면 그 문서로 한 다른 작업에도 영향이 있다(서버가 쪽 목록과 이어하기에 올린 문서를 쓴다). */
export const UPLOAD_WARNING =
  '올린 문서를 서버에서 지웁니다. 되돌릴 수 없습니다. 같은 문서로 한 다른 작업이 있으면 그 작업의 쪽 비교와 이어하기도 할 수 없게 됩니다.'

/** 문서를 지운 뒤의 입력. 파서, 허용 오차, 키는 그대로 둔다. */
export const NO_UPLOAD = { upload: null, picked: [], estimated: null }

// ---- 쪽 고르기 ----

const samePage = (a: PageRef, b: PageRef) => a.file === b.file && a.page === b.page
export const isPicked = (picked: PageRef[], ref: PageRef) => picked.some((p) => samePage(p, ref))

export function togglePage(picked: PageRef[], ref: PageRef): PageRef[] {
  return isPicked(picked, ref) ? picked.filter((p) => !samePage(p, ref)) : [...picked, ref]
}

/** 파일 하나의 모든 쪽을 고르거나 뺀다. 다른 파일에서 고른 쪽은 그대로 둔다. */
export function setFilePages(picked: PageRef[], file: { name: string; pages: number }, on: boolean): PageRef[] {
  const others = picked.filter((p) => p.file !== file.name)
  return on ? [...others, ...Array.from({ length: file.pages }, (_, i) => ({ file: file.name, page: i + 1 }))] : others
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
  else if (cheap >= expensive) out.push('싼 파서의 가격이 비싼 파서보다 낮아야 합니다.')
  return out
}

/** 시작에 더 필요한 것. */
export function startProblems(draft: Draft, list: ParserList): string[] {
  const out: string[] = []
  if (parseTolerance(draft.tolerance) == null) out.push('허용 오차를 0~100 사이 숫자로 적어 주세요.')
  const missing = missingKeys(list, [draft.cheap, draft.expensive], draft.keys)
  if (missing.length) out.push(`키를 넣어 주세요: ${missing.join(', ')}`)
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

/** 꼭 필요한 키 이름: 고른 파서들의 키와 Jev 키. 같은 키를 쓰는 파서는 한 번만 묻는다. */
export function requiredKeys(list: ParserList, parsers: string[]): string[] {
  const names = list.parsers.filter((p) => parsers.includes(p.name)).map((p) => p.key_name)
  return [...new Set([...names, list.jev_key_name])]
}

/** 아직 비어 있는 필요한 키의 이름(값은 담지 않는다). */
export function missingKeys(list: ParserList, parsers: string[], keys: Record<string, string>): string[] {
  return requiredKeys(list, parsers).filter((name) => !keys[name]?.trim())
}

/** 입력한 키 가운데 이 작업에 필요한 것만 요청 모양으로 담는다. 빈 키는 넣지 않는다. */
export function keyFields(list: ParserList, parsers: string[], keys: Record<string, string>): KeyFields {
  const value = (name: string) => keys[name]?.trim() ?? ''
  const names = requiredKeys(list, parsers).filter((name) => name !== list.jev_key_name && value(name))
  return {
    keys: Object.fromEntries(names.map((name) => [name, value(name)])),
    jev_key: value(list.jev_key_name),
    anthropic_key: value(list.anthropic_key_name),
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

// ---- 쪽 거르기 ----

export const PAGE_FILTERS = [
  { id: 'all', label: '전체', match: () => true },
  { id: 'sent', label: '비싼 파서로 보낸 쪽', match: (p: SamplePageItem) => p.sent },
  { id: 'kept', label: '싼 파서로 끝낸 쪽', match: (p: SamplePageItem) => !p.sent },
  { id: 'missed', label: '차이가 큰데 안 보낸 쪽', match: (p: SamplePageItem) => p.missed },
] as const

export type PageFilter = (typeof PAGE_FILTERS)[number]['id']

export function isPageFilter(value: string | null): value is PageFilter {
  return PAGE_FILTERS.some((f) => f.id === value)
}

export function filterSamplePages(pages: SamplePageItem[], filter: PageFilter): SamplePageItem[] {
  return pages.filter(PAGE_FILTERS.find((f) => f.id === filter)!.match)
}
