import type { PageRecord, RunEntry, RunsFile, Summary } from './types'

// 결과 폴더를 읽을 위치. 둘 다 docs/output-format.md의 구조(runs.json + runs/<id>/)를 따른다.
//   /sample  web/public/sample/의 가짜 데이터 (npm run dev)
//   /eval    data/output/eval/의 실제 결과 (npm run dev:eval, vite.config.ts가 서빙)
export const DATA_ROOT: string = import.meta.env.VITE_DATA_BASE ?? '/sample'
export const IS_SAMPLE = DATA_ROOT === '/sample'

/** 처음 열 때 고르는 데이터셋. 주 평가 데이터다. */
export const DEFAULT_DATASET_ID = 'parsebench-layout'

export interface EvalData {
  summary: Summary
  pages: PageRecord[]
}

/**
 * 폴더 안에 머무는 상대 경로인지. 절대 경로, '..' 조각, 역슬래시는 받지 않는다.
 * (encodeURIComponent는 '..'를 그대로 두므로 브라우저가 상위 폴더로 풀어 버린다.)
 */
export function isSafeRelativePath(relativePath: string): boolean {
  if (relativePath === '' || relativePath.startsWith('/') || relativePath.includes('\\')) return false
  return relativePath.split('/').every((part) => part !== '..')
}

/** 기준 주소 뒤에 상대 경로를 붙인다. 폴더 밖으로 나가는 경로면 null. */
export function safeDataUrl(base: string, relativePath: string): string | null {
  if (!isSafeRelativePath(relativePath)) return null
  // 파일 이름에 공백 등이 있으므로 경로 조각마다 인코딩한다.
  const parts = relativePath.split('/').filter((part) => part !== '' && part !== '.')
  return [base, ...parts.map(encodeURIComponent)].join('/')
}

/** safeDataUrl과 같되, 폴더 밖으로 나가는 경로면 오류를 낸다. 코드에 적힌 파일 이름에 쓴다. */
export function dataUrl(base: string, relativePath: string): string {
  const url = safeDataUrl(base, relativePath)
  if (url == null) throw new Error(`폴더 밖을 가리키는 경로입니다: ${relativePath}`)
  return url
}

/** 실행 id로 쓸 수 있는 이름. 폴더 이름 한 조각이다. */
const RUN_ID = /^[A-Za-z0-9][A-Za-z0-9._-]*$/

/** runs.json의 실행 항목이 약속대로 runs/<id> 폴더를 가리키는지. */
export function isValidRun(run: RunEntry): boolean {
  return run != null && typeof run.id === 'string' && RUN_ID.test(run.id) && run.path === `runs/${run.id}`
}

/** 실행 폴더의 주소. 그 실행의 파일 안 경로는 모두 이 주소 기준이다. */
export function runBase(run: RunEntry, root: string = DATA_ROOT): string {
  return dataUrl(root, run.path)
}

/**
 * 주소의 run 값으로 실행을 고른다. 없거나 목록에 없으면 주 데이터셋의 첫 실행,
 * 그것도 없으면 목록의 첫 실행.
 */
export function pickRun(runs: RunEntry[], requested: string | null): RunEntry | undefined {
  return (
    runs.find((r) => r.id === requested) ?? runs.find((r) => r.dataset_id === DEFAULT_DATASET_ID) ?? runs[0]
  )
}

/**
 * runs.json이 "없다"고 볼 응답인지. 개발 서버는 public/에 없는 파일을 물으면
 * index.html을 200으로 돌려주므로 상태 코드와 함께 Content-Type도 본다.
 */
export function isMissingResponse(status: number, contentType: string | null): boolean {
  if (status === 404) return true
  return status >= 200 && status < 300 && !(contentType ?? '').includes('json')
}

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`${url}를 읽지 못했습니다 (HTTP ${res.status})`)
  return (await res.json()) as T
}

export interface LoadedRuns {
  runs: RunEntry[]
  /** path가 runs/<id> 형식이 아니어서 뺀 실행의 id. */
  skipped: string[]
}

/** runs.json을 읽는다. 파일이 없으면 null. 약속에 맞지 않는 실행은 빼고 skipped에 적는다. */
export async function loadRuns(root: string = DATA_ROOT): Promise<LoadedRuns | null> {
  const url = dataUrl(root, 'runs.json')
  const res = await fetch(url)
  if (isMissingResponse(res.status, res.headers.get('Content-Type'))) return null
  if (!res.ok) throw new Error(`${url}를 읽지 못했습니다 (HTTP ${res.status})`)
  const file = (await res.json()) as RunsFile
  if (!Array.isArray(file.runs)) throw new Error(`${url}에 runs 배열이 없습니다`)
  return {
    runs: file.runs.filter(isValidRun),
    skipped: file.runs.filter((r) => !isValidRun(r)).map((r) => String(r?.id)),
  }
}

export async function loadRunData(run: RunEntry): Promise<EvalData> {
  const base = runBase(run)
  const [summary, pages] = await Promise.all([
    fetchJson<Summary>(dataUrl(base, 'summary.json')),
    fetchJson<PageRecord[]>(dataUrl(base, 'pages.json')),
  ])
  return { summary, pages }
}

export type LoadResult<T> = { ok: true; value: T } | { ok: false; error: unknown }

/**
 * 마지막으로 부른 요청의 결과만 onDone으로 넘긴다. 실행을 빨리 바꿨을 때
 * 늦게 도착한 이전 실행의 응답이 지금 실행의 데이터를 덮어쓰지 않게 한다.
 */
export function latestOnly<A, T>(load: (arg: A) => Promise<T>) {
  let latest = 0
  return (arg: A, onDone: (result: LoadResult<T>) => void): void => {
    const mine = ++latest
    load(arg).then(
      (value) => mine === latest && onDone({ ok: true, value }),
      (error: unknown) => mine === latest && onDone({ ok: false, error }),
    )
  }
}
