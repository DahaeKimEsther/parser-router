import type { PageRecord, Summary } from './types'

// 결과 파일을 읽을 위치.
//   /sample  web/public/sample/의 가짜 데이터 (npm run dev)
//   /eval    data/output/eval/의 실제 결과 (npm run dev:eval, vite.config.ts가 서빙)
export const DATA_BASE: string = import.meta.env.VITE_DATA_BASE ?? '/sample'
export const IS_SAMPLE = DATA_BASE === '/sample'

export interface EvalData {
  summary: Summary
  pages: PageRecord[]
}

/** 결과 파일 안의 상대 경로(data/output/eval/ 기준)를 화면에서 열 수 있는 주소로 바꾼다. */
export function dataUrl(relativePath: string): string {
  // 파일 이름에 공백 등이 있으므로 경로 조각마다 인코딩한다.
  return `${DATA_BASE}/${relativePath.split('/').map(encodeURIComponent).join('/')}`
}

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(dataUrl(path))
  if (!res.ok) throw new Error(`${dataUrl(path)}를 읽지 못했습니다 (HTTP ${res.status})`)
  return (await res.json()) as T
}

export async function loadEvalData(): Promise<EvalData> {
  const [summary, pages] = await Promise.all([
    fetchJson<Summary>('summary.json'),
    fetchJson<PageRecord[]>('pages.json'),
  ])
  return { summary, pages }
}
