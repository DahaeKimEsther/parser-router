import { useEffect, useState } from 'react'
import { formatPageRange, parsePageRange } from '../../rule'

/**
 * 인쇄 창처럼 '전체'와 '범위 지정' 중에 고른다. 기본은 전체다.
 * 범위를 잘못 적은 동안에는 이 파일에서 고른 쪽이 없는 것으로 본다.
 */
export function PageRangeInput({ name, total, picked, onChange }: { name: string; total: number; picked: number[]; onChange: (pages: number[]) => void }) {
  const every = Array.from({ length: total }, (_, i) => i + 1)
  const [all, setAll] = useState(() => picked.length === 0 || picked.length === total)
  const [text, setText] = useState(() => formatPageRange(picked.length ? picked : every))
  const invalid = !all && parsePageRange(text, total) == null

  // 고른 쪽이 없는 채로 처음 보이면 전체를 고른다.
  useEffect(() => {
    if (all && picked.length !== total) onChange(every)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const choose = (next: boolean) => {
    setAll(next)
    onChange(next ? every : (parsePageRange(text, total) ?? []))
  }

  return (
    <fieldset className="rule-range">
      <legend>
        <strong>{name}</strong> <span className="note">전체 {total}쪽 · {picked.length}쪽 선택</span>
      </legend>
      <label className={all ? 'on' : undefined}>
        <input type="radio" name={`range:${name}`} checked={all} onChange={() => choose(true)} />
        전체 페이지 (1-{total}페이지)
      </label>
      <label className={all ? undefined : 'on'}>
        <input type="radio" name={`range:${name}`} checked={!all} onChange={() => choose(false)} />
        범위 지정
      </label>
      {!all && (
        <input
          type="text"
          aria-label={`${name}에서 고를 쪽`}
          aria-invalid={invalid}
          placeholder="예: 1-5, 8, 11-13"
          autoFocus
          value={text}
          onChange={(e) => {
            setText(e.target.value)
            onChange(parsePageRange(e.target.value, total) ?? [])
          }}
        />
      )}
      {invalid && <p className="error" role="alert">1부터 {total} 사이의 쪽을 ‘1-5, 8’처럼 적어 주세요.</p>}
    </fieldset>
  )
}
