import { describe, expect, it } from 'vitest'
import { pageTitle, shortDoc } from './format'

describe('pageTitle', () => {
  it('title이 있으면 title을 쓴다', () => {
    expect(pageTitle({ title: 'IBM-i-s5445349.pdf · 원본 122쪽', doc: 'doclaynet__abc' })).toBe(
      'IBM-i-s5445349.pdf · 원본 122쪽',
    )
  })

  it('title이 null이거나 키가 없으면(옛 pages.json) doc을 쓴다', () => {
    expect(pageTitle({ title: null, doc: 'annotated__x' })).toBe('annotated__x')
    expect(pageTitle({ doc: 'annotated__x' })).toBe('annotated__x')
  })
})

describe('shortDoc', () => {
  it('긴 doc은 앞부분만 남긴다', () => {
    const doc = `doclaynet__${'a'.repeat(64)}`
    expect(shortDoc(doc)).toBe(`${doc.slice(0, 28)}…`)
  })

  it('짧은 doc은 그대로 둔다', () => {
    expect(shortDoc('annotated__sample-doc-001')).toBe('annotated__sample-doc-001')
  })
})
