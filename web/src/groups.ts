import { LLAMA, type PageRecord } from './types'

/** 모델 단계. 가격이 오르는 순서이며 품질 순서가 아니다. */
export const LEVELS: Record<string, number> = { 'r-1-mini': 1, 'r-1': 2, [LLAMA]: 3 }

/** 'level 1 · r-1-mini'. 단계를 모르는 모델은 이름만. */
export function levelLabel(model: string): string {
  return LEVELS[model] ? `level ${LEVELS[model]} · ${model}` : model
}

export const LEVEL_NOTE = '단계(level)는 가격이 오르는 순서이며 품질 순서가 아닙니다.'

/** 이 차이(절댓값) 미만이면 level 1과 level 2 점수가 비슷하다고 본다. */
export const SIMILAR_GAP = 0.01

export const GROUPS = [
  { id: 'all', label: '전체' },
  { id: 'routed-mini', label: 'level 1로 끝냄' },
  { id: 'routed-r1', label: 'level 2로 보냄' },
  { id: 'routed-llama', label: 'level 3으로 보냄' },
  { id: 'l2-higher', label: 'level 2가 높음' },
  { id: 'similar', label: '비슷함' },
  { id: 'l2-lower', label: 'level 2가 낮음' },
  { id: 'no-score', label: '점수 없음' },
  { id: 'l1-but-l2-higher', label: 'level 1을 골랐는데 level 2가 더 높음' },
] as const

export type GroupId = (typeof GROUPS)[number]['id']

export function isGroupId(value: string | null): value is GroupId {
  return GROUPS.some((g) => g.id === value)
}

/** level 2(r-1) 점수에서 level 1(r-1-mini) 점수를 뺀 값. 어느 한쪽이라도 없으면 null. */
export function scoreGap(page: PageRecord): number | null {
  const mini = page.results['r-1-mini']?.score
  const r1 = page.results['r-1']?.score
  if (mini == null || r1 == null) return null
  return r1 - mini
}

type Direction = 'l2-higher' | 'similar' | 'l2-lower' | 'no-score'

/** 점수 차(level 2 − level 1)로 가른 방향. */
export function direction(page: PageRecord): Direction {
  const gap = scoreGap(page)
  if (gap == null) return 'no-score'
  if (Math.abs(gap) < SIMILAR_GAP) return 'similar'
  return gap > 0 ? 'l2-higher' : 'l2-lower'
}

export function filterPages(pages: PageRecord[], group: GroupId): PageRecord[] {
  switch (group) {
    case 'all':
      return pages
    case 'routed-mini':
      return pages.filter((p) => p.routed.model === 'r-1-mini')
    case 'routed-r1':
      return pages.filter((p) => p.routed.model === 'r-1')
    case 'routed-llama':
      return pages.filter((p) => p.routed.model === LLAMA)
    case 'l2-higher':
    case 'similar':
    case 'l2-lower':
    case 'no-score':
      return pages.filter((p) => direction(p) === group)
    case 'l1-but-l2-higher':
      return pages.filter((p) => p.routed.model === 'r-1-mini' && direction(p) === 'l2-higher')
  }
}

const REASON_LABELS: Record<string, string> = {
  complex_table: '병합 칸이 있는 표',
  simple_table: '단순한 표',
  no_table: '표 없음',
  chart: '차트',
  // 2026-12-11 전에 만든 파일의 값
  table: '표 있음',
}

export function reasonLabel(reasons: string[]): string {
  return reasons.length ? reasons.map((r) => REASON_LABELS[r] ?? r).join(', ') : '이유 없음'
}
