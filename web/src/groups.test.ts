import { describe, expect, it } from 'vitest'
import { direction, filterPages, GROUPS, levelLabel, reasonLabel, scoreGap, SECTIONS, sectionOf } from './groups'
import type { PageRecord } from './types'

function page(routed: string, oracle: string | null, mini = 0.8, r1 = 0.9): PageRecord {
  const result = (score: number) => ({ md: '', seconds: 1, cost_usd: 0.001, score, origin: 'public' })
  return {
    id: 'doc-p1',
    doc: 'doc',
    page: 1,
    source: 'doc.pdf',
    image: null,
    tags: [],
    results: { 'r-1-mini': result(mini), 'r-1': result(r1) },
    routed: { model: routed, reasons: [], cost_usd: null, score: null },
    oracle: { model: oracle, cost_usd: null, score: null },
    gt: [],
  }
}

describe('filterPages', () => {
  const pages = [
    page('r-1-mini', null, 0.8, 0.9), // level 1을 골랐는데 level 2가 높음
    page('r-1-mini', null, 0.9, 0.905), // 비슷함(차이 0.005)
    page('r-1', null, 0.9, 0.7), // level 2가 낮음
    page('r-1', null, 0.7, 0.9), // level 2가 높음
    page('llamaparse-agentic-plus', null, 0.8, 0.8),
  ]

  it('라우터가 보낸 모델별로 나눈다', () => {
    expect(filterPages(pages, 'routed-mini')).toHaveLength(2)
    expect(filterPages(pages, 'routed-r1')).toHaveLength(2)
    expect(filterPages(pages, 'routed-llama')).toHaveLength(1)
    expect(filterPages(pages, 'all')).toHaveLength(5)
  })

  it('level 2 − level 1 점수 차로 나눈다', () => {
    expect(filterPages(pages, 'l2-higher')).toEqual([pages[0], pages[3]])
    expect(filterPages(pages, 'similar')).toEqual([pages[1], pages[4]])
    expect(filterPages(pages, 'l2-lower')).toEqual([pages[2]])
  })

  it('level 1을 골랐는데 level 2가 더 높은 쪽', () => {
    expect(filterPages(pages, 'l1-but-l2-higher')).toEqual([pages[0]])
  })
})

describe('SECTIONS', () => {
  it('모든 그룹이 큰 탭 하나에 한 번씩 들어 있다', () => {
    expect(SECTIONS.flatMap((s) => s.groups).sort()).toEqual(GROUPS.map((g) => g.id).sort())
  })

  it('group 값으로 큰 탭을 알아낸다', () => {
    expect(sectionOf('all').id).toBe('all')
    expect(sectionOf('routed-mini').id).toBe('routed')
    expect(sectionOf('routed-llama').id).toBe('routed')
    expect(sectionOf('similar').id).toBe('gap')
    expect(sectionOf('l1-but-l2-higher').id).toBe('gap')
  })

  it('큰 탭은 전체 · 보낸 모델 별 · 점수 차이별이고, 누르면 각각 전체 · level 1로 끝냄 · level 2가 높음으로 간다', () => {
    expect(SECTIONS.map((s) => s.id)).toEqual(['all', 'routed', 'gap'])
    expect(SECTIONS.map((s) => s.groups[0])).toEqual(['all', 'routed-mini', 'l2-higher'])
  })

  it('전체에는 작은 탭이 없다', () => {
    expect(SECTIONS[0].groups).toEqual(['all'])
  })
})

describe('direction', () => {
  it('한쪽 점수가 없으면 점수 없음', () => {
    const p = page('r-1', null)
    p.results['r-1'] = undefined
    expect(direction(p)).toBe('no-score')
  })

  it('차이의 절댓값이 0.01 미만이면 비슷함, 0.01이면 비슷함이 아니다', () => {
    expect(direction(page('r-1', null, 0.5, 0.509))).toBe('similar')
    expect(direction(page('r-1', null, 0.509, 0.5))).toBe('similar')
    expect(direction(page('r-1', null, 0.5, 0.51))).toBe('l2-higher')
    expect(direction(page('r-1', null, 0.51, 0.5))).toBe('l2-lower')
  })
})

describe('levelLabel', () => {
  it('단계를 앞에 붙이고, 모르는 모델은 이름만', () => {
    expect(levelLabel('r-1-mini')).toBe('level 1 · r-1-mini')
    expect(levelLabel('llamaparse-agentic-plus')).toBe('level 3 · llamaparse-agentic-plus')
    expect(levelLabel('other')).toBe('other')
  })
})

describe('scoreGap', () => {
  it('r-1 점수에서 mini 점수를 뺀다', () => {
    expect(scoreGap(page('r-1', 'r-1', 0.7, 0.9))).toBeCloseTo(0.2)
  })

  it('한쪽 결과가 없으면 null이다', () => {
    const p = page('r-1', 'r-1')
    p.results['r-1'] = undefined
    expect(scoreGap(p)).toBeNull()
  })
})

describe('reasonLabel', () => {
  it('알려진 이유는 한국어로, 모르는 이유는 그대로 보여 준다', () => {
    expect(reasonLabel(['table', 'other'])).toBe('표 있음, other')
    expect(reasonLabel(['chart', 'complex_table'])).toBe('차트, 병합 칸이 있는 표')
    expect(reasonLabel([])).toBe('이유 없음')
  })
})
