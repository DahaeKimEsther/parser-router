import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { FakeEngineNotice } from './FakeEngineNotice'

describe('가짜 엔진 안내 띠', () => {
  it('fake이면 보인다', () => {
    expect(renderToStaticMarkup(<FakeEngineNotice engine="fake" />)).toContain(
      '시험용 가짜 결과입니다. 파서 글, 영역 상자, 비용은 미리 정한 값이고 실제 파서를 부르지 않았습니다.',
    )
  })
  it('real이면 없다', () => {
    expect(renderToStaticMarkup(<FakeEngineNotice engine="real" />)).toBe('')
  })
  it('서버가 engine을 보내지 않으면 없다', () => {
    expect(renderToStaticMarkup(<FakeEngineNotice engine={undefined} />)).toBe('')
  })
})
