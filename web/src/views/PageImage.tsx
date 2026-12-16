import { useState } from 'react'
import { safeDataUrl } from '../data'
import { levelLabel } from '../groups'
import type { GroundTruthRegion, ModelBox } from '../types'

// 정답 영역 class별 색. 모르는 class는 회색.
const CLASS_COLORS: Record<string, string> = {
  Table: '#d1495b',
  Text: '#2f5bd3',
  Section: '#9aa5c4',
  'Section-header': '#7b3fbf',
  Title: '#7b3fbf',
  Picture: '#1f7a4d',
  Caption: '#c77d00',
  Footnote: '#a0732a',
  Formula: '#8a4b0f',
  Code: '#0a8a8a',
  'List-item': '#0a8a8a',
  Form: '#c2185b',
  'Key-Value Region': '#e8710a',
  'Checkbox-Selected': '#5d4037',
  'Checkbox-Unselected': '#8d6e63',
  'Page-header': '#888',
  'Page-footer': '#888',
}

const colorOf = (cls: string) => CLASS_COLORS[cls] ?? '#888'

// 모델 상자의 CSS class. 색과 선 모양은 index.css에 있다(mini 실선, r-1 긴 점선, LlamaParse 짧은 점선).
const MODEL_CLASS: Record<string, string> = { 'r-1-mini': 'box-mini', 'r-1': 'box-r1', 'llamaparse-agentic-plus': 'box-llama' }
// 상자 좌표(0~1)에 곱하는 값. 0~1 그대로 쓰면 점선 간격이 페이지만큼 커져 실선처럼 보인다.
const S = 1000

interface Props {
  base: string
  image: string | null
  gt: GroundTruthRegion[]
  /** 모델별 상자. 비어 있으면 정답 상자만 예전처럼 class 색으로 그린다. */
  boxes?: Record<string, ModelBox[]>
  /** 진하게 보일 상자. "<모델>:<번호>" */
  selected?: Set<string>
  hot?: string | null
  onBoxHover?: (key: string | null) => void
  onBoxClick?: (key: string) => void
}

/** 페이지 이미지 위에 정답 bbox([x, y, w, h], 0~1)와 모델 상자를 겹쳐 그린다. */
export function PageImage({ base, image, gt, boxes = {}, selected, hot, onBoxHover, onBoxClick }: Props) {
  const [showGt, setShowGt] = useState(true)
  const [hidden, setHidden] = useState<Set<string>>(new Set())
  const [failed, setFailed] = useState(false)
  // 실행 폴더 밖을 가리키는 경로('..' 등)는 열지 않는다.
  const src = image ? safeDataUrl(base, image) : null

  if (!image || !src || failed) {
    return (
      <div className="placeholder">
        {image && !src
          ? `페이지 이미지 경로(${image})가 실행 폴더 밖을 가리켜 열지 않았습니다.`
          : image
          ? `페이지 이미지(${image})를 읽지 못했습니다.`
          : '페이지 이미지가 아직 없습니다. pipeline에서 parser-router-eval render를 돌리면 표시됩니다.'}
      </div>
    )
  }

  const classes = [...new Set(gt.map((r) => r.class))]
  const models = Object.keys(boxes)
  // 모델 상자가 있으면 정답은 회색 점선 한 가지로 그려 모델 색과 섞이지 않게 한다.
  const plainGt = models.length > 0
  const toggle = (m: string) =>
    setHidden((h) => {
      const next = new Set(h)
      if (!next.delete(m)) next.add(m)
      return next
    })

  return (
    <div>
      <div className="box-toggles">
        <label className="note gt-toggle">
          <input type="checkbox" checked={showGt} onChange={(e) => setShowGt(e.target.checked)} />
          {plainGt && <span className="line-swatch gt" />} 정답 영역 {gt.length}개 표시
        </label>
        {models.map((m) => (
          <label key={m} className="note gt-toggle">
            <input type="checkbox" checked={!hidden.has(m)} onChange={() => toggle(m)} />
            <span className={`line-swatch ${MODEL_CLASS[m] ?? ''}`} /> {levelLabel(m)} 상자 {boxes[m].length}개
          </label>
        ))}
      </div>
      <div className="page-image">
        <img src={src} alt="원본 페이지" onError={() => setFailed(true)} />
        <svg viewBox={`0 0 ${S} ${S}`} preserveAspectRatio="none">
          {showGt &&
            gt.map((r, i) => (
              <rect
                key={`gt${i}`}
                className={plainGt ? 'box-gt' : undefined}
                x={r.bbox[0] * S}
                y={r.bbox[1] * S}
                width={r.bbox[2] * S}
                height={r.bbox[3] * S}
                stroke={plainGt ? undefined : colorOf(r.class)}
                fill={plainGt ? undefined : colorOf(r.class)}
              >
                <title>{r.class}</title>
              </rect>
            ))}
          {models
            .filter((m) => !hidden.has(m))
            .flatMap((m) =>
              boxes[m].map((b, i) => {
                const key = `${m}:${i}`
                const state = selected?.has(key) ? 'sel' : hot === key ? 'hot' : ''
                return (
                  <rect
                    key={key}
                    className={`pick ${MODEL_CLASS[m] ?? ''} ${state}`}
                    x={b.bbox[0] * S}
                    y={b.bbox[1] * S}
                    width={b.bbox[2] * S}
                    height={b.bbox[3] * S}
                    onMouseEnter={() => onBoxHover?.(key)}
                    onMouseLeave={() => onBoxHover?.(null)}
                    onClick={() => onBoxClick?.(key)}
                  >
                    <title>{`${m} · ${b.label}${b.text ? `: ${b.text.slice(0, 80)}` : ''}`}</title>
                  </rect>
                )
              }),
            )}
        </svg>
      </div>
      {showGt && !plainGt && classes.length > 0 && (
        <ul className="legend">
          {classes.map((c) => (
            <li key={c}>
              <span className="swatch" style={{ background: colorOf(c) }} />
              {c}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
