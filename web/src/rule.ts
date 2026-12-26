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
