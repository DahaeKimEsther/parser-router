import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { JobTag } from './JobTag'

describe('작업 번호 표시', () => {
  it('회색 작은 #앞8자를 키보드로 누를 수 있는 버튼으로 보이고, 처음에는 복사됨이 없다', () => {
    const html = renderToStaticMarkup(<JobTag jobId="j_ab12cd34ef567890" />)
    expect(html).toContain('class="job-tag"')
    expect(html).toContain('role="button"')
    expect(html).toContain('tabindex="0"')
    expect(html).toContain('aria-label="작업 번호 ab12cd34 복사"')
    // 보이는 모양은 #ab12cd34이고, 복사 실패 때 고를 번호는 #을 뺀 따로 된 글자다
    expect(html).toContain('>#<span>ab12cd34</span></span>')
    expect(html).not.toContain('복사됨')
  })
})
