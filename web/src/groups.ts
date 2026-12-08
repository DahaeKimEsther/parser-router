import type { PageRecord } from './types'

export const GROUPS = [
  { id: 'all', label: '전체' },
  { id: 'routed-mini', label: 'r-1-mini로 보냄' },
  { id: 'routed-r1', label: 'r-1로 보냄' },
  { id: 'missed', label: '규칙이 oracle과 다른 페이지' },
] as const

export type GroupId = (typeof GROUPS)[number]['id']

export function isGroupId(value: string | null): value is GroupId {
  return GROUPS.some((g) => g.id === value)
}

/** 라우터의 선택이 oracle과 다른 페이지인가. oracle이 없으면(채점 전) 판단하지 않는다. */
export function isMissed(page: PageRecord): boolean {
  return page.oracle.model !== null && page.routed.model !== page.oracle.model
}

export function filterPages(pages: PageRecord[], group: GroupId): PageRecord[] {
  switch (group) {
    case 'all':
      return pages
    case 'routed-mini':
      return pages.filter((p) => p.routed.model === 'r-1-mini')
    case 'routed-r1':
      return pages.filter((p) => p.routed.model === 'r-1')
    case 'missed':
      return pages.filter(isMissed)
  }
}

/** r-1 점수에서 r-1-mini 점수를 뺀 값. 어느 한쪽이라도 없으면 null. */
export function scoreGap(page: PageRecord): number | null {
  const mini = page.results['r-1-mini']?.score
  const r1 = page.results['r-1']?.score
  if (mini == null || r1 == null) return null
  return r1 - mini
}

const REASON_LABELS: Record<string, string> = {
  table: '표 있음',
  no_table: '표 없음',
}

export function reasonLabel(reasons: string[]): string {
  return reasons.length ? reasons.map((r) => REASON_LABELS[r] ?? r).join(', ') : '이유 없음'
}
