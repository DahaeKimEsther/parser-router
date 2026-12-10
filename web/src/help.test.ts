import { describe, expect, it } from 'vitest'
import { clampShift, RUN_INFO_HELP } from './help'

describe('clampShift', () => {
  it('화면 안에 있으면 옮기지 않는다', () => {
    expect(clampShift(100, 200, 800)).toBe(0)
  })

  it('오른쪽으로 넘치면 왼쪽으로 옮긴다', () => {
    expect(clampShift(250, 120, 360)).toBe(360 - 8 - 370)
  })

  it('왼쪽으로 넘치면 오른쪽으로 옮긴다', () => {
    expect(clampShift(-20, 100, 360)).toBe(28)
  })

  it('상자가 화면보다 넓으면 왼쪽 여백에 맞춘다', () => {
    expect(clampShift(50, 400, 360)).toBe(-42)
  })
})

describe('RUN_INFO_HELP', () => {
  it('정보 항목 여섯 개에 모두 설명이 있다', () => {
    expect(Object.values(RUN_INFO_HELP).filter((t) => t.length > 0)).toHaveLength(6)
  })
})
