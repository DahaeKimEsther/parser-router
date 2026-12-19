import { describe, expect, it } from 'vitest'
import type { Estimate, ParserList, SamplePageItem } from './api'
import {
  currentEstimate, type Draft, EMPTY_DRAFT, estimateKey, estimateProblems, estimateRequest, eventText, filterSamplePages,
  keyFields, missingKeys, money, PAGE_FILTERS, parseTolerance, questionLabel, requiredKeys, ruleText, savingsText, setFilePages, startProblems, togglePage,
} from './rule'

// 이름은 일부러 실제 파서와 다르게 둔다(화면이 이름을 고정해 두지 않는지 같이 본다).
const list: ParserList = {
  parsers: [
    { name: 'low', key_name: 'KEY_A', cost_per_page: 0.001 },
    { name: 'mid', key_name: 'KEY_A', cost_per_page: 0.01 },
    { name: 'high', key_name: 'KEY_B', cost_per_page: 0.04 },
  ],
  jev_key_name: 'KEY_JEV',
  anthropic_key_name: 'KEY_ANT',
}
const draft: Draft = {
  ...EMPTY_DRAFT,
  upload: { upload_id: 'u', files: [{ name: 'b.pdf', pages: 3 }, { name: 'a.pdf', pages: 2 }] },
  picked: [{ file: 'a.pdf', page: 1 }, { file: 'b.pdf', page: 2 }],
  cheap: 'low',
  expensive: 'mid',
  tolerance: '2',
  keys: { KEY_A: ' a ', KEY_JEV: 'j' },
}

describe('쪽 고르기', () => {
  it('누르면 고르고 다시 누르면 뺀다', () => {
    const one = togglePage([], { file: 'a.pdf', page: 1 })
    expect(one).toEqual([{ file: 'a.pdf', page: 1 }])
    expect(togglePage(one, { file: 'a.pdf', page: 1 })).toEqual([])
  })

  it('파일 전체를 고르거나 빼도 다른 파일은 그대로다', () => {
    const all = setFilePages(draft.picked, { name: 'b.pdf', pages: 3 }, true)
    expect(all).toHaveLength(4)
    expect(setFilePages(all, { name: 'b.pdf', pages: 3 }, false)).toEqual([{ file: 'a.pdf', page: 1 }])
  })
})

describe('입력 검사', () => {
  it('허용 오차는 퍼센트를 0~1로 바꾸고 범위 밖과 숫자가 아닌 글은 받지 않는다', () => {
    expect(parseTolerance('2')).toBe(0.02)
    expect(parseTolerance('0')).toBe(0)
    expect(parseTolerance('100')).toBe(1)
    for (const bad of ['', ' ', '-1', '101', 'abc', '1e1']) expect(parseTolerance(bad)).toBeNull()
  })

  it('다 채웠으면 문제가 없다', () => {
    expect(estimateProblems(draft, list)).toEqual([])
    expect(startProblems(draft, list)).toEqual([])
  })

  it('1쪽만 고르거나, 파서가 같거나 순서가 뒤집히면 추정하지 않는다', () => {
    expect(estimateProblems({ ...draft, picked: draft.picked.slice(1) }, list)).toHaveLength(1)
    expect(estimateProblems({ ...draft, expensive: 'low' }, list)).toHaveLength(1)
    expect(estimateProblems({ ...draft, cheap: 'high' }, list)).toHaveLength(1)
    expect(estimateProblems(EMPTY_DRAFT, list)).toHaveLength(2)
  })

  it('빈칸뿐인 키는 없는 키로 보고 이름만 알린다', () => {
    expect(startProblems({ ...draft, expensive: 'high', keys: { KEY_A: 'secret', KEY_B: ' ', KEY_JEV: 'j' } }, list)).toEqual(['키를 넣어 주세요: KEY_B'])
  })
})

describe('키', () => {
  it('같은 키를 쓰는 파서는 한 번만 묻는다', () => {
    expect(requiredKeys(list, ['low', 'mid'])).toEqual(['KEY_A', 'KEY_JEV'])
    expect(requiredKeys(list, ['low', 'high'])).toEqual(['KEY_A', 'KEY_B', 'KEY_JEV'])
  })

  it('비어 있는 필요한 키의 이름만 알린다', () => {
    expect(missingKeys(list, ['low', 'high'], { KEY_A: 'secret', KEY_B: ' ' })).toEqual(['KEY_B', 'KEY_JEV'])
    expect(missingKeys(list, ['low', 'mid'], { KEY_A: 'a', KEY_JEV: 'j' })).toEqual([])
  })

  it('고르지 않은 파서의 키는 보내지 않는다', () => {
    const keys = { KEY_A: ' a ', KEY_B: 'b', KEY_JEV: 'j', KEY_ANT: 'c' }
    expect(keyFields(list, ['low', 'mid'], keys)).toEqual({ keys: { KEY_A: 'a' }, jev_key: 'j', anthropic_key: 'c' })
  })
})

describe('비용 추정', () => {
  const estimate = { total_usd_approx: 1 } as Estimate

  it('쪽은 올린 파일 순서, 쪽 번호 순서로 보낸다', () => {
    expect(estimateRequest(draft).pages).toEqual([{ file: 'b.pdf', page: 2 }, { file: 'a.pdf', page: 1 }])
  })

  it('쪽이나 파서를 바꾸면 옛 추정을 쓰지 않는다. 허용 오차와 키는 비용과 무관하다', () => {
    const done: Draft = { ...draft, estimated: { key: estimateKey(draft), estimate } }
    expect(currentEstimate(done)).toBe(estimate)
    expect(currentEstimate({ ...done, tolerance: '5', keys: {} })).toBe(estimate)
    expect(currentEstimate({ ...done, expensive: 'high' })).toBeNull()
    expect(currentEstimate({ ...done, picked: [...done.picked, { file: 'a.pdf', page: 2 }] })).toBeNull()
  })
})

describe('쉬운 말', () => {
  it('금액과 절감률', () => {
    expect([money(0.0003), money(1.5), money(null)]).toEqual(['$0.0003', '$1.50', '-'])
    expect([savingsText(0.385), savingsText(-0.1), savingsText(null)]).toEqual(['38.5% 절약', '10% 더 듦', '아직 없음'])
  })

  it('새로 만든 질문은 질문 글을, 모르는 질문은 이름을 보인다', () => {
    const added = [{ id: 'q1', instructions: 'Is it?', true: '', false: '' }]
    expect(questionLabel('has_table', added)).toBe('표가 있다')
    expect(questionLabel('q1', added)).toBe('Is it?')
    expect(questionLabel('q2', added)).toBe('q2')
    expect(ruleText({ question: 'has_table', threshold: 0.5, parser: 'mid' }, [])).toBe('“표가 있다”일 확률이 50% 이상이면 mid로 보냅니다.')
  })

  it('이벤트. 저장된 쪽은 비용이 없다고 알리고, 모르는 종류는 이름을 보인다', () => {
    expect(eventText({ n: 1, type: 'page_done', page: 1, pages: 3, cost_usd: 0.0113 })).toBe('1/3쪽 끝남 ($0.0113)')
    expect(eventText({ n: 2, type: 'page_done', page: 1, pages: 3, cost_usd: 0 })).toContain('추가 비용 없음')
    expect(eventText({ n: 3, type: 'iteration_done', iteration: 1, savings: null })).toContain('아직 규칙을 못 찾음')
    expect(eventText({ n: 4, type: 'new_kind' })).toBe('new_kind')
  })
})

describe('쪽 거르기', () => {
  const page = (sent: boolean, missed: boolean) => ({ sent, missed }) as SamplePageItem
  const pages = [page(true, false), page(false, true), page(false, false)]

  it('보낸 쪽과 끝낸 쪽을 더하면 전체이고, 놓친 쪽은 끝낸 쪽 안에 있다', () => {
    expect(PAGE_FILTERS.map((f) => filterSamplePages(pages, f.id).length)).toEqual([3, 1, 2, 1])
  })
})
