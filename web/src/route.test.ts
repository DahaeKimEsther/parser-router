import { describe, expect, it } from 'vitest'
import { GROUPS } from './groups'
import { hashAfterRunChange, parseHash, readRunParam, withRunParam } from './route'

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
    expect(hashAfterRunChange({ view: 'summary' }, '')).toBe('#/')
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
