import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { MockRunNotice } from './MockRunNotice'

describe('모의 실행 안내 띠', () => {
  it('mock이면 보인다', () => {
    expect(renderToStaticMarkup(<MockRunNotice engine="mock" />)).toContain(
      '모의 실행 결과입니다. 파서 글, 영역 상자, 비용은 미리 정한 값이고 실제 파서를 부르지 않았습니다.',
    )
  })
  it('real이면 없다', () => {
    expect(renderToStaticMarkup(<MockRunNotice engine="real" />)).toBe('')
  })
  it('서버가 engine을 보내지 않으면 없다', () => {
    expect(renderToStaticMarkup(<MockRunNotice engine={undefined} />)).toBe('')
  })
})
