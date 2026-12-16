import { describe, expect, it } from 'vitest'
import { boxLines, compareBoxes, diffMd, normalizeFormat } from './compare'
import type { ModelBox } from './types'

const box = (label: string, bbox: ModelBox['bbox'], text = ''): ModelBox => ({ label, bbox, text })

describe('diffMd', () => {
  it('빈 줄만 다르면 차이가 없다', () => {
    expect(diffMd('가\n\n나\n', '가\n나').hunks).toHaveLength(0)
  })

  it('다른 줄을 덩어리로 묶고, 바뀐 단어만 표시한다', () => {
    const d = diffMd('## Step 1. optional\n\n본문', '- Step 1. optional\n본문')
    expect(d.hunks).toEqual([{ a: [0], b: [0] }])
    expect(d.hunkOfA.get(0)).toBe(0)
    expect(d.segA.get(0)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['##'])
    expect(d.segB.get(0)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['-'])
    // 같은 줄은 조각을 만들지 않는다
    expect(d.segA.has(2)).toBe(false)
  })

  it('한쪽에만 있는 줄도 덩어리가 된다', () => {
    const d = diffMd('가\n나\n다', '가\n다')
    expect(d.hunks).toEqual([{ a: [1], b: [] }])
  })
  it('줄바꿈 위치만 다른 같은 문단은 차이가 없다', () => {
    const a = 'Although skip hyperconnections increase\nthe failure-resiliency of distributed DNNs,\nthey do not.'
    const b = 'Although skip hyperconnections increase the failure-resiliency of distributed DNNs, they do not.'
    expect(diffMd(a, b).hunks).toHaveLength(0)
  })

  it('문단에서 단어 하나가 다르면 그 단어가 든 원본 줄의 그 단어만 차이다', () => {
    const a = '첫 줄 글\n둘째 줄 사과\n셋째 줄 글'
    const b = '첫 줄 글 둘째 줄 배 셋째 줄 글'
    const d = diffMd(a, b)
    expect(d.hunks).toEqual([{ a: [1], b: [0] }])
    expect(d.segA.get(1)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['사과'])
    expect(d.segB.get(0)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['배'])
    // 같은 문단의 다른 원본 줄은 칠하지 않는다
    expect(d.hunkOfA.has(0)).toBe(false)
    expect(d.hunkOfA.has(2)).toBe(false)
  })

  it('표·코드·목록은 합치지 않고 줄마다 비교한다', () => {
    // 줄을 합쳤다면 같았을 글이지만, 표·목록·코드는 줄 단위라 줄 나눔이 다르면 차이다.
    expect(diffMd('| a | b |\n| c | d |', '| a | b | | c | d |').hunks).toHaveLength(1)
    expect(diffMd('- 사과\n- 배', '- 사과 - 배').hunks).toHaveLength(1)
    expect(diffMd('1. 사과\n2. 배', '1. 사과 2. 배').hunks).toHaveLength(1)
    expect(diffMd('```\nx = 1\ny = 2\n```', '```\nx = 1 y = 2\n```').hunks).toHaveLength(1)
    expect(diffMd('<tr><td>1</td>\n<td>2</td></tr>', '<tr><td>1</td> <td>2</td></tr>').hunks).toHaveLength(1)
    expect(diffMd('> 인용 하나\n> 인용 둘', '> 인용 하나 > 인용 둘').hunks).toHaveLength(1)
    // 줄이 같으면 차이 없음
    expect(diffMd('- 사과\n- 배', '- 사과\n\n- 배').hunks).toHaveLength(0)
  })

  it('목록 다음의 일반 글 줄은 목록 항목에 붙지 않는다', () => {
    const d = diffMd('- 항목\n본문 글', '- 항목\n\n본문 글')
    expect(d.hunks).toHaveLength(0)
  })

  it('형식 차이(굵게 **, <b>, 제목 대소문자)만 다르면 차이가 없다', () => {
    const a = '## <b>Outcomes And Value</b>\n<b>Vertically distributed MLP:</b> simple'
    const b = '## **OUTCOMES AND VALUE**\n**Vertically distributed MLP:** simple'
    expect(diffMd(a, b).hunks).toHaveLength(0)
  })

  it('제목이 아닌 줄의 대소문자와 실제 글자 차이는 센다', () => {
    expect(diffMd('Total value', 'TOTAL VALUE').hunks).toHaveLength(1)
    const d = diffMd('## <b>Result</b> 10', '## **RESULT** 12')
    expect(d.segA.get(0)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['10'])
    expect(d.segB.get(0)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['12'])
  })

  it('형식 표시만 있는 조각은 바뀐 단어로 칠하지 않는다', () => {
    const d = diffMd('가 ** 나 다', '가 나 라')
    expect(d.segA.get(0)?.filter((s) => s.changed).map((s) => s.text)).toEqual(['다'])
  })
})

describe('normalizeFormat', () => {
  it('굵게 표시를 빼고, 제목이면 소문자로 바꾼다', () => {
    expect(normalizeFormat('**A** <b>B</b>', false)).toBe('A B')
    expect(normalizeFormat('## **OUR MODEL**', true)).toBe('## our model')
  })
})

describe('compareBoxes', () => {
  it('r-1 상자 하나가 mini 상자 여러 개를 덮으면 합침이다', () => {
    const A = [box('Section-header', [0.1, 0.1, 0.3, 0.02]), box('Text', [0.1, 0.13, 0.6, 0.1])]
    const B = [box('List-item', [0.09, 0.09, 0.62, 0.15])]
    const items = compareBoxes(A, B)
    expect(items).toHaveLength(1)
    expect(items[0]).toMatchObject({ kind: 'merge', a: [0, 1], b: [0], major: true })
  })

  it('같은 자리에 종류가 다르면 label, 조금 어긋나면 shift(major 아님)', () => {
    const A = [box('Section-header', [0.1, 0.1, 0.5, 0.05]), box('Text', [0.1, 0.5, 0.5, 0.1])]
    const B = [box('List-item', [0.1, 0.1, 0.5, 0.05]), box('Text', [0.13, 0.52, 0.5, 0.1])]
    expect(compareBoxes(A, B).map((i) => [i.kind, i.major])).toEqual([
      ['label', true],
      ['shift', false],
    ])
  })

  it('거의 같은 상자는 항목에 넣지 않고, 짝이 없으면 한쪽에만 있음이다', () => {
    const A = [box('Text', [0.1, 0.1, 0.5, 0.05])]
    const B = [box('Text', [0.101, 0.1, 0.5, 0.05]), box('Page-footer', [0.4, 0.95, 0.2, 0.02])]
    expect(compareBoxes(A, B)).toMatchObject([{ kind: 'onlyB', a: [], b: [1] }])
  })
})

describe('boxLines', () => {
  it('머리 기호를 빼고 상자 글자의 줄마다 .md 줄을 찾는다', () => {
    const md = ['## Step 1. This is optional.', '', 'You can change the default values here.', '그 외']
    expect(boxLines('- Step 1. This is optional.\nYou can change the default values', md)).toEqual([0, 2])
  })

  it('찾지 못하거나 너무 짧은 글자는 건너뛴다', () => {
    expect(boxLines('없는 문장입니다\n1', ['다른 줄'])).toEqual([])
  })
})
