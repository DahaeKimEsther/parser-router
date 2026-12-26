import { describe, expect, it } from 'vitest'
import { GROUPS } from './groups'
import { hashAfterRunChange, isRuleRoute, NEW_DOC_HREF, pageHref, pagesHref, parseHash, readRunParam, ruleJobHref, rulePageHref, rulePagesHref, withRunParam } from './route'

describe('run 쿼리', () => {
  it('읽는다. 없거나 비면 null', () => {
    expect(readRunParam('?run=doclaynet-test-100')).toBe('doclaynet-test-100')
    expect(readRunParam('')).toBeNull()
    expect(readRunParam('?run=')).toBeNull()
  })

  it('run 값만 바꾸고 다른 쿼리는 둔다', () => {
    expect(withRunParam('', 'a-1')).toBe('?run=a-1')
    expect(withRunParam('?x=1&run=a-1', 'b-2')).toBe('?x=1&run=b-2')
  })
})

describe('hashAfterRunChange', () => {
  it('요약과 목록은 보던 화면을 유지한다', () => {
    expect(hashAfterRunChange({ view: 'summary' }, '')).toBe('#/eval')
    expect(hashAfterRunChange({ view: 'summary' }, '#/eval')).toBe('#/eval')
    expect(hashAfterRunChange({ view: 'pages', group: 'l2-higher' }, '#/pages?group=l2-higher')).toBe('#/pages?group=l2-higher')
  })

  it('페이지 상세는 목록으로 보낸다(같은 id가 다른 실행에 없으므로)', () => {
    expect(hashAfterRunChange({ view: 'page', id: 'x-p1' }, '#/page/x-p1')).toBe('#/pages?group=all')
  })
})

describe('parseHash', () => {
  it('기존 group 주소는 탭이 2단으로 바뀐 뒤에도 그대로 열린다', () => {
    for (const { id } of GROUPS) expect(parseHash(`#/pages?group=${id}`)).toEqual({ view: 'pages', group: id })
  })

  it('group 없이 열면 전체(큰 탭 전체)로 연다', () => {
    expect(parseHash('#/pages')).toEqual({ view: 'pages', group: 'all' })
  })

  it('모르는 group은 전체로 연다', () => {
    expect(parseHash('#/pages?group=missed')).toEqual({ view: 'pages', group: 'all' })
  })
})

describe('규칙 찾기 주소', () => {
  it('만든 주소를 그대로 다시 읽는다', () => {
    expect(parseHash(NEW_DOC_HREF)).toEqual({ view: 'rule-new' })
    expect(parseHash(ruleJobHref('j_1'))).toEqual({ view: 'rule-job', jobId: 'j_1' })
    expect(parseHash(rulePagesHref('j_1', 'missed'))).toEqual({ view: 'rule-pages', jobId: 'j_1', filter: 'missed' })
    expect(parseHash(rulePageHref('j_1', 'f0-1a-p1'))).toEqual({ view: 'rule-page', jobId: 'j_1', pageId: 'f0-1a-p1' })
  })

  it('모르는 filter는 전체로 연다', () => {
    expect(parseHash('#/rule/j_1/pages?filter=x')).toEqual({ view: 'rule-pages', jobId: 'j_1', filter: 'all' })
  })

  it('첫 화면(빈 주소, #/, #/rule)은 내 문서다', () => {
    for (const hash of ['', '#', '#/', '#/rule', '#/rule/', '#/모르는-주소']) expect(parseHash(hash)).toEqual({ view: 'rule-docs' })
  })

  it('평가 결과는 #/eval로 열고, 기존 #/pages, #/page/.. 주소는 그대로 열린다', () => {
    expect(parseHash('#/eval')).toEqual({ view: 'summary' })
    expect(parseHash(pagesHref('l2-higher'))).toEqual({ view: 'pages', group: 'l2-higher' })
    expect(parseHash(pageHref('x-p1'))).toEqual({ view: 'page', id: 'x-p1' })
  })

  it('평가 결과 주소와 섞이지 않는다', () => {
    expect(isRuleRoute(parseHash('#/rule/j_1'))).toBe(true)
    expect(isRuleRoute(parseHash('#/'))).toBe(true)
    for (const hash of ['#/eval', '#/pages?group=all', '#/page/rule']) expect(isRuleRoute(parseHash(hash))).toBe(false)
  })
})
