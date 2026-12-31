import { describe, expect, it } from 'vitest'
import type { Estimate, JobEvent, JobStatus, ParserList, SamplePageItem } from './api'
import {
  currentEstimate, docActions, docTitle, type Draft, EMPTY_DRAFT, estimateKey, estimateProblems, estimateRequest, eventText, filterSamplePages, groupEvents,
  copyText, jobTag,
  money, PAGE_FILTERS, parseTolerance, questionLabel, ruleText, savingsText, setFilePages, shortTime, startProblems, formatPageRange, parsePageRange,
} from './rule'

// 이름은 일부러 실제 파서와 다르게 둔다(화면이 이름을 고정해 두지 않는지 같이 본다).
const list: ParserList = {
  parsers: [
    { name: 'low', cost_per_page: 0.001 },
    { name: 'mid', cost_per_page: 0.01 },
    { name: 'high', cost_per_page: 0.04 },
  ],
}
const draft: Draft = {
  ...EMPTY_DRAFT,
  upload: { upload_id: 'u', files: [{ name: 'b.pdf', pages: 3 }, { name: 'a.pdf', pages: 2 }] },
  picked: [{ file: 'a.pdf', page: 1 }, { file: 'b.pdf', page: 2 }],
  cheap: 'low',
  expensive: 'mid',
  tolerance: '2',
}
const cost = { total_usd_approx: 0.5 } as Estimate

describe('쪽 고르기', () => {
  it('인쇄 창처럼 적은 범위를 쪽 번호로 바꾼다', () => {
    expect(parsePageRange('1-3, 5,2 , 7~8,', 10)).toEqual([1, 2, 3, 5, 7, 8])
    expect(parsePageRange('', 10)).toEqual([])
  })

  it('형식이 틀리거나 없는 쪽은 받지 않는다', () => {
    for (const bad of ['0', '11', '3-1', '1-', '-3', 'a', '1 2', '1.5']) expect(parsePageRange(bad, 10)).toBeNull()
  })

  it('이어진 쪽은 묶어 적는다', () => {
    expect(formatPageRange([5, 1, 2, 3])).toBe('1-3, 5')
    expect(formatPageRange([])).toBe('')
  })

  it('파일 하나의 쪽을 바꿔도 다른 파일은 그대로다', () => {
    expect(setFilePages(draft.picked, 'b.pdf', [1, 3])).toEqual([{ file: 'a.pdf', page: 1 }, { file: 'b.pdf', page: 1 }, { file: 'b.pdf', page: 3 }])
    expect(setFilePages(draft.picked, 'b.pdf', [])).toEqual([{ file: 'a.pdf', page: 1 }])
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
    expect(startProblems(draft, cost, 1)).toEqual([])
  })

  it('1쪽만 고르거나, 파서가 같거나 순서가 뒤집히면 추정하지 않는다', () => {
    expect(estimateProblems({ ...draft, picked: draft.picked.slice(1) }, list)).toHaveLength(1)
    expect(estimateProblems({ ...draft, expensive: 'low' }, list)).toHaveLength(1)
    expect(estimateProblems({ ...draft, cheap: 'high' }, list)).toHaveLength(1)
    expect(estimateProblems(EMPTY_DRAFT, list)).toHaveLength(2)
  })

  it('추정이 남은 금액보다 크면 시작하지 않는다. 같으면 시작한다', () => {
    expect(startProblems(draft, cost, 0.4)).toEqual([expect.stringContaining('남은 금액 $0.4000보다 커서')])
    expect(startProblems(draft, cost, 0.5)).toEqual([])
  })

  it('남은 금액을 모르면 화면은 막지 않는다(서버가 막는다)', () => {
    expect(startProblems(draft, cost, null)).toEqual([])
  })
})

describe('내 문서', () => {
  it('파일이 여럿이면 첫 파일 외 몇 개로, 올린 PDF를 지웠으면 그렇게 적는다', () => {
    expect(docTitle({ files: ['a.pdf'] })).toBe('a.pdf')
    expect(docTitle({ files: ['a.pdf', 'b.pdf', 'c.pdf'] })).toBe('a.pdf 외 2개')
    expect(docTitle({ files: [] })).toBe('올린 PDF를 지운 작업')
  })

  it('서버 시각을 시간대를 바꾸지 않고 줄인다', () => {
    expect(shortTime('2026-12-26T14:10:05+09:00')).toBe('12-26 14:10')
    expect(shortTime('이상한 값')).toBe('이상한 값')
  })

  it('상태별 버튼', () => {
    const pdf = ['a.pdf']
    const actions = (status: JobStatus, files = pdf) => docActions({ status, files })
    for (const s of ['queued', 'running', 'stopping'] as const) expect(actions(s)).toEqual(['progress'])
    for (const s of ['stopped', 'failed'] as const) expect(actions(s)).toEqual(['resume', 'delete'])
    expect(actions('finished')).toEqual(['result', 'pages', 'delete'])
  })

  it('올린 PDF를 지운 작업에는 페이지 별 비교와 이어하기가 없다', () => {
    expect(docActions({ status: 'finished', files: [] })).toEqual(['result', 'delete'])
    expect(docActions({ status: 'stopped', files: [] })).toEqual(['progress', 'delete'])
  })
})

describe('비용 추정', () => {
  const estimate = { total_usd_approx: 1 } as Estimate

  it('쪽은 올린 파일 순서, 쪽 번호 순서로 보낸다', () => {
    expect(estimateRequest(draft).pages).toEqual([{ file: 'b.pdf', page: 2 }, { file: 'a.pdf', page: 1 }])
  })

  it('쪽이나 파서를 바꾸면 옛 추정을 쓰지 않는다. 허용 오차는 비용과 무관하다', () => {
    const done: Draft = { ...draft, estimated: { key: estimateKey(draft), estimate } }
    expect(currentEstimate(done)).toBe(estimate)
    expect(currentEstimate({ ...done, tolerance: '5' })).toBe(estimate)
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

describe('작업 번호', () => {
  it('j_ 뒤 앞 8자를 뽑는다(서버 로그의 job= 값과 같다)', () => {
    expect(jobTag('j_ab12cd34ef567890')).toBe('ab12cd34')
    expect(jobTag('j_ab12')).toBe('ab12')
    expect(jobTag('ab12cd34ef')).toBe('ab12cd34')
  })

  it('복사되면 true, 클립보드가 없거나(http 주소) 거절되면 오류 없이 false', async () => {
    const written: string[] = []
    expect(await copyText('ab12cd34', { writeText: async (t) => void written.push(t) })).toBe(true)
    expect(written).toEqual(['ab12cd34'])
    expect(await copyText('ab12cd34', undefined)).toBe(false)
    expect(await copyText('ab12cd34', { writeText: () => Promise.reject(new Error('denied')) })).toBe(false)
  })
})

describe('진행과정 묶기', () => {
  type Ev = Omit<JobEvent, 'n'>
  const numbered = (es: Ev[]): JobEvent[] => es.map((e, i) => ({ n: i + 1, ...e }))
  const start = (iteration: number, questions: number): Ev => ({ type: 'iteration_start', iteration, max_iterations: 3, questions })
  const pageStart = (page: number): Ev => ({ type: 'page_start', page, pages: 5 })
  const pageDone = (page: number, cost_usd: number): Ev => ({ type: 'page_done', page, pages: 5, cost_usd })
  const done = (iteration: number, savings: number | null): Ev => ({ type: 'iteration_done', iteration, savings })
  const view = (events: JobEvent[], active: boolean) => groupEvents(events, active).map((g) => ({ title: g.title, current: g.current, lines: g.lines.map((l) => l.text) }))

  // 확정한 모양 그대로: 오래된 것이 위, 쪽당 한 줄, 새 질문 수는 questions 차이
  const run = numbered([
    start(1, 10), pageStart(1), pageDone(1, 0.0113), done(1, 0.093),
    { type: 'questions_generating', iteration: 1 }, { type: 'questions_added', iteration: 1, count: 2, cost_usd: 0.012 },
    start(2, 12), pageStart(1), pageDone(1, 0.0001), done(2, 0.088),
    { type: 'questions_generating', iteration: 2 }, { type: 'questions_added', iteration: 2, count: 2 },
    start(3, 14), pageStart(1), pageDone(1, 0.00004), pageStart(2), pageDone(2, 0.0001), pageStart(4),
  ])

  it('반복별로 묶고, 지금 반복만 current다', () => {
    expect(view(run, true)).toEqual([
      { title: '1번째 · 파싱+Jev · 9.3% 절약', current: false, lines: ['✓ 1/5쪽 $0.0113', '✓ 새 질문 2개를 더함 (질문 만들기 $0.0120)'] },
      { title: '2번째 · 새 질문 2개만 Jev에 확인 · 8.8% 절약', current: false, lines: ['✓ 1/5쪽 Jev $0.0001', '✓ 새 질문 2개를 더함'] },
      { title: '3번째 · 새 질문 2개만 Jev에 확인 · 진행 중', current: true, lines: ['✓ 1/5쪽 Jev $0.0000', '✓ 2/5쪽 Jev $0.0001', '… 4/5쪽 확인 중'] },
    ])
  })

  it('반복의 key는 새 이벤트가 와도 그대로다(사용자가 연 상태를 지킨다)', () => {
    const before = groupEvents(run.slice(0, 8), true).map((g) => g.key)
    const after = groupEvents(run, true).map((g) => g.key)
    expect(after.slice(0, before.length)).toEqual(before)
  })

  it('질문을 만드는 중이면 그 반복 안에 보인다', () => {
    const lines = groupEvents(run.slice(0, 5), true)[0].lines.map((l) => l.text)
    expect(lines).toEqual(['✓ 1/5쪽 $0.0113', '… 놓친 쪽을 잡을 새 질문 만드는 중'])
  })

  it('작업이 끝났으면 끝나지 않은 쪽을 진행 중이라 하지 않는다', () => {
    const groups = view(numbered([start(1, 10), pageStart(1), pageDone(1, 0.01), pageStart(2)]), false)
    expect(groups).toEqual([{ title: '1번째 · 파싱+Jev · 끝나지 않음', current: false, lines: ['✓ 1/5쪽 $0.0100', '✗ 2/5쪽 끝나지 않음'] }])
  })

  it('이어하기 뒤 1번째 반복은 저장된 쪽을 저장된 결과로 보이고 Jev라 하지 않는다', () => {
    const events = numbered([
      start(1, 10), pageStart(1), pageDone(1, 0.01), pageStart(2), pageDone(2, 0.01), { type: 'stopped', stop_reason: '사용자가 중단했습니다' },
      start(1, 10), pageStart(1), pageDone(1, 0), pageStart(2), pageDone(2, 0), pageStart(3), pageDone(3, 0.02), done(1, 0.05),
    ])
    expect(view(events, false)).toEqual([
      { title: '1번째 · 파싱+Jev · 멈춤', current: false, lines: ['✓ 1/5쪽 $0.0100', '✓ 2/5쪽 $0.0100', '■ 멈춤: 사용자가 중단했습니다'] },
      {
        title: '1번째 · 이어하기: 저장 안 된 쪽만 파싱+Jev · 5% 절약',
        current: false,
        lines: ['✓ 1/5쪽 저장된 결과 사용', '✓ 2/5쪽 저장된 결과 사용', '✓ 3/5쪽 $0.0200'],
      },
    ])
  })

  it('이어하기 뒤 2번째 반복은 이어한 1번째와 질문 수를 비교한다', () => {
    const events = numbered([start(1, 10), { type: 'stopped', stop_reason: '멈춤' }, start(1, 10), done(1, null), start(2, 13), pageStart(1), pageDone(1, 0)])
    const titles = groupEvents(events, true).map((g) => g.title)
    expect(titles).toEqual(['1번째 · 파싱+Jev · 멈춤', '1번째 · 이어하기: 저장 안 된 쪽만 파싱+Jev · 규칙 못 찾음', '2번째 · 새 질문 3개만 Jev에 확인 · 진행 중'])
    expect(groupEvents(events, true)[2].lines[0].text).toBe('✓ 1/5쪽 저장된 결과 사용')
  })

  it('반복 사이에 멈추면 그 반복 안에 멈춤 줄이 있고, 제목은 절약률을 보인다', () => {
    const groups = view(numbered([start(1, 10), pageStart(1), pageDone(1, 0.01), done(1, 0.1), { type: 'stopped', stop_reason: '사용자가 중단했습니다' }]), false)
    expect(groups[0].title).toBe('1번째 · 파싱+Jev · 10% 절약')
    expect(groups[0].lines.at(-1)).toBe('■ 멈춤: 사용자가 중단했습니다')
  })

  it('parser_usd가 있으면 쪽 비용을 파서별과 Jev로 나눈다', () => {
    const done = (page: number, parser_usd: Record<string, number>, jev_usd: number): Ev => ({
      type: 'page_done', page, pages: 5, cost_usd: Object.values(parser_usd).reduce((a, b) => a + b, jev_usd), parser_usd, jev_usd,
    })
    const lines = (iteration: number, e: Ev) => groupEvents(numbered([start(iteration, 10), e]), false)[0].lines.map((l) => l.text)
    expect(lines(1, done(1, { 'r-1-mini': 0.001, 'r-1': 0.01 }, 0.000083))).toEqual(['✓ 1/5쪽 $0.0111 (r-1-mini $0.0010 · r-1 $0.0100 · Jev $0.0001)'])
    expect(lines(2, done(1, {}, 0.0001))).toEqual(['✓ 1/5쪽 Jev $0.0001'])
    // 1번째 반복이어도 Jev만 썼으면 Jev라고 한다(나눈 값이라 거짓이 아니다)
    expect(lines(1, done(2, {}, 0.0001))).toEqual(['✓ 2/5쪽 Jev $0.0001'])
    expect(lines(1, done(3, {}, 0))).toEqual(['✓ 3/5쪽 저장된 결과 사용'])
    // 파서만 부르고 Jev는 저장본이면 Jev를 빼고 보인다
    expect(lines(1, done(4, { 'r-1': 0.01 }, 0))).toEqual(['✓ 4/5쪽 $0.0100 (r-1 $0.0100)'])
  })

  it('파서를 부른 쪽만 총액을 굵게 보일 부분으로 내고, 총액은 cost_usd다', () => {
    const strong = (e: Ev) => groupEvents(numbered([start(1, 10), e]), false)[0].lines[0].strong
    // 총액은 나눈 값의 합이 아니라 cost_usd를 그대로 쓴다
    expect(strong({ type: 'page_done', page: 1, pages: 22, cost_usd: 0.0111, parser_usd: { 'r-1': 0.01 }, jev_usd: 0.0001 })).toBe('$0.0111')
    expect(strong({ type: 'page_done', page: 1, pages: 22, cost_usd: 0.0001, parser_usd: {}, jev_usd: 0.0001 })).toBeUndefined()
    expect(strong({ type: 'page_done', page: 1, pages: 22, cost_usd: 0, parser_usd: {}, jev_usd: 0 })).toBeUndefined()
    expect(strong({ type: 'page_done', page: 1, pages: 22, cost_usd: 0.01 })).toBeUndefined()
    expect(strong({ type: 'page_start', page: 1, pages: 22 })).toBeUndefined()
  })

  it('이벤트가 없으면 빈 목록, 반복 전에 온 이벤트는 준비로 묶는다', () => {
    expect(groupEvents([], true)).toEqual([])
    expect(view(numbered([{ type: 'new_kind' }]), false)).toEqual([{ title: '준비 · 끝나지 않음', current: false, lines: ['new_kind'] }])
  })
})

describe('쪽 거르기', () => {
  const page = (sent: boolean, missed: boolean) => ({ sent, missed }) as SamplePageItem
  const pages = [page(true, false), page(false, true), page(false, false)]

  it('보낸 쪽과 끝낸 쪽을 더하면 전체이고, 놓친 쪽은 끝낸 쪽 안에 있다', () => {
    expect(PAGE_FILTERS.map((f) => filterSamplePages(pages, f.id).length)).toEqual([3, 1, 2, 1])
  })
})
