import { describe, expect, it } from 'vitest'
import { boxLines, compareBoxes, diffMd } from './compare'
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
