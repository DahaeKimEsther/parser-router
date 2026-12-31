import { useEffect, useRef, useState } from 'react'
import { copyText, jobTag } from '../../rule'

/**
 * 작은 회색 `#ab12cd34`. 누르거나 Enter·Space를 누르면 `#` 없이 복사하고 잠깐 "복사됨"을 보인다.
 * 복사하지 못하면 글자를 골라 두어 직접 복사할 수 있게 한다. 버튼 요소는 글자를 고르기 어려워 span에 역할을 준다.
 */
export function JobTag({ jobId }: { jobId: string }) {
  const tag = jobTag(jobId)
  const [copied, setCopied] = useState(false)
  const button = useRef<HTMLSpanElement>(null)
  const number = useRef<HTMLSpanElement>(null) // `#`을 뺀 번호 글자만 담는다

  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 1500)
    return () => clearTimeout(timer)
  }, [copied])

  const copy = async () => {
    if (await copyText(tag, navigator.clipboard)) return setCopied(true)
    setCopied(false) // 앞에서 띄운 '복사됨'이 남지 않게 한다
    // 직접 복사할 수 있게 `#`을 뺀 번호만 골라 둔다. 이미 골라져 있어도 다시 고를 뿐이다.
    const selection = window.getSelection()
    if (number.current && selection) selection.selectAllChildren(number.current)
  }

  /** 이 번호의 글자가 골라져 있는지. 다른 곳에서 고른 글은 상관하지 않는다. */
  const ownSelection = () => {
    const selection = window.getSelection()
    return !!button.current && !!selection && !selection.isCollapsed && selection.containsNode(button.current, true)
  }

  return (
    <span className="job-tag">
      <span
        ref={button}
        role="button"
        tabIndex={0}
        aria-label={`작업 번호 ${tag} 복사`}
        title="눌러서 작업 번호 복사"
        onClick={() => {
          // 이 번호의 글자를 마우스로 고르는 중이면 복사하지 않는다
          if (!ownSelection()) void copy()
        }}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' && e.key !== ' ') return
          e.preventDefault()
          void copy()
        }}
      >
        #<span ref={number}>{tag}</span>
      </span>
      <span aria-live="polite">{copied ? ' 복사됨' : ''}</span>
    </span>
  )
}
