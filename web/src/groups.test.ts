import { describe, expect, it } from 'vitest'
import { compareModel, filterPages, isMissed, reasonLabel, scoreGap } from './groups'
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
  const pages = [page('r-1-mini', 'r-1-mini'), page('r-1-mini', 'r-1'), page('r-1', 'r-1-mini'), page('r-1', null)]

  it('라우터가 보낸 모델별로 나눈다', () => {
    expect(filterPages(pages, 'routed-mini')).toHaveLength(2)
    expect(filterPages(pages, 'routed-r1')).toHaveLength(2)
    expect(filterPages(pages, 'all')).toHaveLength(4)
    expect(filterPages([...pages, page('llamaparse-agentic-plus', null)], 'routed-llama')).toHaveLength(1)
  })

  it('놓친 페이지는 라우터의 선택이 oracle과 다른 페이지다', () => {
    expect(filterPages(pages, 'missed')).toEqual([pages[1], pages[2]])
  })
})

describe('compareModel', () => {
  it('mini에서 끝난 쪽은 r-1과, 나머지는 라우터가 고른 모델과 비교한다', () => {
    expect(compareModel(page('r-1-mini', null))).toBe('r-1')
    expect(compareModel(page('r-1', null))).toBe('r-1')
    expect(compareModel(page('llamaparse-agentic-plus', null))).toBe('llamaparse-agentic-plus')
  })
})

describe('isMissed', () => {
  it('oracle이 없으면(채점 전) 놓친 것으로 보지 않는다', () => {
    expect(isMissed(page('r-1', null))).toBe(false)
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
