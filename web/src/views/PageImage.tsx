import { useState } from 'react'
import { safeDataUrl } from '../data'
import type { GroundTruthRegion } from '../types'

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

/** 페이지 이미지 위에 정답 bbox([x, y, w, h], 0~1)를 겹쳐 그린다. */
export function PageImage({ base, image, gt }: { base: string; image: string | null; gt: GroundTruthRegion[] }) {
  const [showGt, setShowGt] = useState(true)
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

  return (
    <div>
      <label className="note gt-toggle">
        <input type="checkbox" checked={showGt} onChange={(e) => setShowGt(e.target.checked)} /> 정답 영역 {gt.length}개
        표시
      </label>
      <div className="page-image">
        <img src={src} alt="원본 페이지" onError={() => setFailed(true)} />
        {showGt && (
          <svg viewBox="0 0 1 1" preserveAspectRatio="none">
            {gt.map((r, i) => (
              <rect
                key={i}
                x={r.bbox[0]}
                y={r.bbox[1]}
                width={r.bbox[2]}
                height={r.bbox[3]}
                stroke={colorOf(r.class)}
                fill={colorOf(r.class)}
              >
                <title>{r.class}</title>
              </rect>
            ))}
          </svg>
        )}
      </div>
      {showGt && classes.length > 0 && (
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
