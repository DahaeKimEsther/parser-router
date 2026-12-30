// 규칙 찾기 서버(FastAPI) 요청. 형식은 docs/2026-12-19-backend-api-spec.html, 서버 설명은 docs/server.md.
// 파서와 Jev 키는 서버가 가지고 있어 화면은 키를 다루지 않는다. 비용은 접속 코드마다 정한 한도 안에서만 쓴다.

export interface ParserInfo {
  name: string
  cost_per_page: number
}

export interface ParserList {
  parsers: ParserInfo[]
  /** 서버가 쓰는 엔진. mock은 모의 실행(MockRunner)이다. 이 값을 보내지 않는 서버도 있다. */
  engine?: 'mock' | 'real'
}

export interface UploadResult {
  upload_id: string
  files: { name: string; pages: number }[]
}

export interface PageRef {
  file: string
  page: number
}

export interface EstimateRequest {
  upload_id: string
  pages: PageRef[]
  cheap: string
  expensive: string
}

export interface Estimate {
  pages: number
  cheap_usd: number
  expensive_usd: number
  jev_usd_approx: number
  total_usd_approx: number
  note: string
}

export interface JobRequest extends EstimateRequest {
  tolerance: number
  max_iterations: number
  accepted_estimate_usd: number
}

export interface ResumeRequest {
  accepted_estimate_usd: number
}

/** 접속 코드의 계정과 한도. remaining_usd는 한도에서 쓴 금액을 뺀 값이다. */
export interface Me {
  name: string
  limit_usd: number
  spent_usd: number
  remaining_usd: number
}

export type JobStatus = 'queued' | 'running' | 'stopping' | 'stopped' | 'finished' | 'failed'

/** 서버가 번호 n을 붙인 이벤트. 종류마다 값이 다르다(src/parser_router/progress.py). */
export interface JobEvent {
  n: number
  type: string
  page?: number
  pages?: number
  cost_usd?: number
  /** page_done: 이번에 실제로 부른 파서 이름 → 비용. 저장본을 쓰면 {}. 예전 이벤트에는 없다. cost_usd는 그대로 합계다. */
  parser_usd?: Record<string, number>
  /** page_done: 이번에 쓴 Jev 비용(안 물었으면 0). */
  jev_usd?: number
  iteration?: number
  max_iterations?: number
  questions?: number
  savings?: number | null
  count?: number
  stop_reason?: string
}

/** 내 문서 목록의 한 줄. files는 고른 쪽이 있는 파일 이름이고, 올린 문서를 지운 작업은 빈 목록이다. */
export interface JobSummary {
  job_id: string
  upload_id: string
  status: JobStatus
  files: string[]
  pages: number
  cheap: string
  expensive: string
  /** 서버 시각(ISO 8601, 예: 2026-12-26T14:10:05+09:00) */
  created_at: string
  /** 이번 반복에서 끝난 쪽 수와 반복 번호. 옛 서버는 보내지 않는다 */
  progress?: { page: number; iteration: number }
}

export interface JobState {
  job_id: string
  status: JobStatus
  // 작업 설정. 작업과 함께 올린 문서를 지우는 데 쓴다.
  upload_id: string
  cheap: string
  expensive: string
  tolerance: number
  max_iterations: number
  progress: { page: number; pages: number; iteration: number; max_iterations: number; spent_usd: number }
  events: JobEvent[]
  next_after: number
  /** failed일 때만 있다. */
  error?: string
}

/** 엔진이 쓴 result.json. 형식은 docs/output-format.md의 "규칙 찾기 결과". */
export interface RuleResult {
  found: boolean
  rules: { question: string; threshold: number; parser: string }[]
  reason: string
  pages: number
  sent: number | null
  mean_difference: number | null
  cost_cheap_only: number | null
  cost_expensive_only: number | null
  cost_with_rule: number | null
  savings: number | null
  iterations: number
  questions_added: number
  added_questions: { id: string; instructions: string; true: string; false: string }[]
  stop_reason: string
  jev_usd: number
  question_gen_usd: number
  tolerance: number
  cheap: string
  expensive: string
  note: string
  /** 규칙을 못 찾았을 때 평균 차이가 가장 작았던 후보. 옛 결과에는 없다 */
  closest?: {
    rules: RuleResult['rules']
    sent: number
    mean_difference: number
    cost_with_rule: number
    savings: number
  } | null
}

export interface SamplePageItem {
  page_id: string
  file: string
  page: number
  difference: number
  probabilities: Record<string, number>
  sent: boolean
  missed: boolean
  has_boxes: boolean
}

/** 쪽 크기 대비 0~1, 왼쪽 위가 원점. label은 파서가 붙인 이름 그대로다. */
export interface ParserBox {
  label: string
  x: number
  y: number
  w: number
  h: number
  confidence: number | null
}

export interface ParserOutput {
  parser: string
  markdown: string
  boxes: ParserBox[]
}

export interface SamplePageDetail {
  page_id: string
  difference: number
  probabilities: Record<string, number>
  cheap: ParserOutput
  expensive: ParserOutput
}

/** 서버가 준 오류({code, message}). 서버에 닿지 못했으면 status는 0, code는 'unreachable'이다. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  try {
    const { error } = (await res.json()) as { error: { code: string; message: string } }
    if (typeof error.code === 'string' && typeof error.message === 'string') return new ApiError(res.status, error.code, error.message)
  } catch {
    // 서버가 아니라 중간의 프록시가 답하면 약속한 형식이 아니다.
  }
  return new ApiError(res.status, 'internal', `서버가 응답하지 않거나 알 수 없는 답을 보냈습니다(HTTP ${res.status}). 서버가 켜져 있는지 확인해 주세요.`)
}

/** 접속 코드를 담은 요청 묶음. onUnauthorized는 접속 코드가 틀렸을 때(401) 한 번 알린다. */
export function createApi(accessCode: string, onUnauthorized?: () => void) {
  async function send(path: string, init: RequestInit = {}): Promise<Response> {
    let res: Response
    try {
      res = await fetch(`/api${path}`, { ...init, headers: { ...init.headers, 'X-Access-Code': accessCode } })
    } catch (e) {
      if (init.signal?.aborted) throw e
      throw new ApiError(0, 'unreachable', '서버에 연결하지 못했습니다. 서버가 켜져 있는지 확인해 주세요.')
    }
    if (res.ok) return res
    if (res.status === 401) onUnauthorized?.()
    throw await toApiError(res)
  }
  const get = async <T>(path: string, signal?: AbortSignal) => (await (await send(path, { signal })).json()) as T
  const post = async <T>(path: string, body?: unknown) => {
    const init: RequestInit = { method: 'POST' }
    if (body !== undefined) Object.assign(init, { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    return (await (await send(path, init)).json()) as T
  }
  /** 이미 지워진 것(404)은 지운 것으로 본다. */
  const remove = async (path: string) => {
    try {
      await send(path, { method: 'DELETE' })
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e
    }
  }
  const job = (id: string) => `/jobs/${encodeURIComponent(id)}`
  const page = (id: string, pageId: string) => `${job(id)}/pages/${encodeURIComponent(pageId)}`

  return {
    parsers: () => get<ParserList>('/parsers'),
    me: (signal?: AbortSignal) => get<Me>('/me', signal),
    jobs: async (signal?: AbortSignal) => (await get<{ jobs: JobSummary[] }>('/jobs', signal)).jobs,
    upload: async (files: File[]) => {
      const form = new FormData()
      for (const f of files) form.append('files', f)
      // Content-Type은 브라우저가 경계 값과 함께 붙인다.
      return (await (await send('/uploads', { method: 'POST', body: form })).json()) as UploadResult
    },
    estimate: (body: EstimateRequest) => post<Estimate>('/estimate', body),
    startJob: (body: JobRequest) => post<{ job_id: string; status: JobStatus }>('/jobs', body),
    job: (id: string, after: number, signal?: AbortSignal) => get<JobState>(`${job(id)}?after=${after}`, signal),
    stop: (id: string) => post<{ status: JobStatus }>(`${job(id)}/stop`),
    resume: (id: string, body: ResumeRequest) => post<{ job_id: string; status: JobStatus }>(`${job(id)}/resume`, body),
    result: (id: string, signal?: AbortSignal) => get<RuleResult>(`${job(id)}/result`, signal),
    pages: async (id: string, signal?: AbortSignal) => (await get<{ pages: SamplePageItem[] }>(`${job(id)}/pages`, signal)).pages,
    page: (id: string, pageId: string, signal?: AbortSignal) => get<SamplePageDetail>(page(id, pageId), signal),
    // <img src>로는 접속 코드 헤더를 보낼 수 없어 직접 받는다.
    pageImage: async (id: string, pageId: string, signal?: AbortSignal) => (await send(`${page(id, pageId)}/image`, { signal })).blob(),
    deleteJob: (id: string) => remove(job(id)),
    deleteUpload: (uploadId: string) => remove(`/uploads/${encodeURIComponent(uploadId)}`),
  }
}

export type Api = ReturnType<typeof createApi>

/**
 * 새 파일을 올리고, 성공하면 입력에서 쓰던 이전 업로드를 지운다. 올리기가 실패하면 이전 것은 남긴다(던진다).
 * 이전 것 지우기는 실패해도(404, 409, 연결 실패 등) 새 업로드를 그대로 돌려준다. 남은 것은 서버에만 남고 흐름은 막지 않는다.
 */
export async function replaceUpload(api: Pick<Api, 'upload' | 'deleteUpload'>, files: File[], previousId: string | null): Promise<UploadResult> {
  const next = await api.upload(files)
  if (previousId) await api.deleteUpload(previousId).catch(() => undefined)
  return next
}

/**
 * 작업을 지우고, 같은 올린 문서를 쓰는 작업이 더는 없으면 그 문서도 지운다. 문서를 지웠으면 true.
 * 목록을 본 직후 같은 문서로 새 작업이 생기면 서버가 문서 지우기를 거절하므로(409) 작업만 지운 것(false)으로 본다.
 * 문서 지우기만 실패했을 때 다시 부르면 이미 지운 작업은 건너뛴다.
 */
export async function deleteJobAndUnusedUpload(api: Pick<Api, 'deleteJob' | 'deleteUpload' | 'jobs'>, jobId: string, uploadId: string): Promise<boolean> {
  await api.deleteJob(jobId)
  if ((await api.jobs()).some((j) => j.upload_id === uploadId)) return false
  try {
    await api.deleteUpload(uploadId)
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) return false
    throw e
  }
  return true
}

/**
 * 이어한다. 지금 추정 비용이 accepted보다 크면 서버가 시작하지 않으므로(422), 그 금액을 돌려준다. 시작했으면 null.
 * accepted를 0으로 부르면 시작하지 않고 금액만 알 수 있다(샘플이 2쪽 이상이라 추정은 항상 0보다 크다).
 * 작업 상태 응답에 쪽 목록이 없어 새 탭에서는 POST /api/estimate를 부를 수 없고, 금액은 오류 글에만 있다(server/app.py의 _check_accepted).
 */
export async function resumeJob(api: Pick<Api, 'resume'>, jobId: string, accepted: number): Promise<number | null> {
  try {
    await api.resume(jobId, { accepted_estimate_usd: accepted })
    return null
  } catch (e) {
    const amount = e instanceof ApiError && e.code === 'estimate_changed' ? /\$(\d[\d.]*(?:e-?\d+)?)/.exec(e.message) : null
    if (!amount) throw e
    return Number(amount[1])
  }
}

/** 진행 상황을 묻는 간격. 서버 제안은 2~3초다. */
export const POLL_MS = 2500
/** 연결 실패나 서버 오류(5xx)가 이만큼 이어지면 그만 묻는다. */
export const MAX_POLL_FAILURES = 5

/** 폴링 오류 뒤에 할 일. retry: 계속 묻는다 · lost: 연결이 안 돼 그만뒀다 · stop: 다시 물어도 소용없는 오류다 */
export type PollFailure = 'retry' | 'lost' | 'stop'

/** 더 바뀌지 않는 상태(이어하기를 누르기 전까지). */
export const isSettled = (status: JobStatus) => status === 'stopped' || status === 'finished' || status === 'failed'

/** 새로 받은 상태에 이미 받은 이벤트를 앞에 붙인다. 번호가 겹치는 이벤트는 한 번만 둔다. */
export function mergeJob(prev: JobState | null, next: JobState): JobState {
  const seen = prev?.events ?? []
  const last = seen.at(-1)?.n ?? 0
  return { ...next, events: [...seen, ...next.events.filter((e) => e.n > last)] }
}

const wait = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    if (signal.aborted) return resolve()
    const done = () => {
      clearTimeout(timer)
      signal.removeEventListener('abort', done)
      resolve()
    }
    const timer = setTimeout(done, ms)
    signal.addEventListener('abort', done)
  })

/**
 * 작업이 끝나거나 멈출 때까지 진행 상황을 묻는다. 지난번 next_after 뒤의 이벤트만 받아 쌓는다.
 * 서버에 닿지 못하거나 서버 오류(5xx)면 계속 묻다가 MAX_POLL_FAILURES번 이어지면 그만두고, 그 밖의 오류(401, 404 등)면 바로 그만둔다.
 */
export async function pollJob(
  api: Pick<Api, 'job'>,
  jobId: string,
  signal: AbortSignal,
  onUpdate: (state: JobState) => void,
  onError: (error: unknown, failure: PollFailure) => void,
): Promise<void> {
  let state: JobState | null = null
  let failures = 0
  while (!signal.aborted) {
    try {
      const next = await api.job(jobId, state?.next_after ?? 0, signal)
      if (signal.aborted) return
      failures = 0
      state = mergeJob(state, next)
      onUpdate(state)
      if (isSettled(state.status)) return
    } catch (e) {
      if (signal.aborted) return
      const temporary = e instanceof ApiError && (e.status === 0 || e.status >= 500)
      const failure: PollFailure = !temporary ? 'stop' : ++failures >= MAX_POLL_FAILURES ? 'lost' : 'retry'
      onError(e, failure)
      if (failure !== 'retry') return
    }
    await wait(POLL_MS, signal)
  }
}
