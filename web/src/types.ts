// 평가 결과 파일의 형식. 정식 정의는 docs/output-format.md(pipeline 탭 작성)에 있다.

/** 표시 순서를 정한 모델 이름. 결과 파일에는 다른 이름이 올 수도 있어 키는 string으로 둔다. */
export const MODELS = ['r-1-mini', 'r-1'] as const

export interface ModelResult {
  md: string
  seconds: number
  cost_usd: number
  /** 채점 전이면 null. */
  score: number | null
  /** public: ParseBench-2 공개 결과, api: 직접 호출 */
  origin: string
}

export interface GroundTruthRegion {
  class: string
  /** [x, y, w, h], 페이지 크기 대비 0~1, 왼쪽 위 기준 */
  bbox: [number, number, number, number]
}

export interface PageRecord {
  /** <doc>-p<page>. 이미지 파일 이름과 화면 주소에 쓴다. */
  id: string
  doc: string
  page: number
  /** 표시용 이름(예: "IBM-i-s5445349.pdf · 원본 122쪽"). 정답에 원본 문서명이 없으면 null. 2026-12-09 전 파일에는 키가 없다. */
  title?: string | null
  source: string
  /** 실행 폴더 기준 상대 경로. render 전이면 null. */
  image: string | null
  tags: string[]
  /** 저장본이 있는 모델만 들어 있다. */
  results: Record<string, ModelResult | undefined>
  routed: { model: string; reasons: string[]; cost_usd: number | null; score: number | null }
  /** 정답 점수를 안다고 가정한 비교용 상한. 라우터가 아니다. */
  oracle: { model: string | null; cost_usd: number | null; score: number | null }
  gt: GroundTruthRegion[]
}

export interface Strategy {
  name: string
  cost_usd: number
  score: number | null
  counts: Record<string, number>
}

export interface DatasetSource {
  name: string
  revision: string | null
  split: string | null
}

export interface Summary {
  generated_at: string
  metric: string
  dataset: string
  // 아래 다섯 키는 2026-12-09에 더해졌다. 그 전에 만든 파일에는 없을 수 있다.
  run_id?: string
  dataset_id?: string
  dataset_source?: DatasetSource
  pages_list?: { path: string; sha256: string }
  gt_note?: string
  pages: number
  scored_pages: number
  oracle_tolerance: number
  strategies: Strategy[]
}

/** runs.json의 실행 하나. */
export interface RunEntry {
  id: string
  label: string
  dataset_id: string
  pages: number
  scored_pages: number
  /** 실행 폴더. data/output/eval/ 기준 상대 경로(runs/<id>). */
  path: string
  generated_at: string
}

export interface RunsFile {
  generated_at: string
  runs: RunEntry[]
}
