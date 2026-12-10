import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { clampShift } from '../help'

/**
 * 항목 옆의 (?) 아이콘. 마우스를 올리거나, 키보드로 초점을 옮기거나, 눌러서(터치) 설명을 본다.
 * 누른 설명은 다시 누르거나 바깥을 누르거나 Esc를 누르면 닫힌다.
 */
export function HelpTip({ label, text }: { label: string; text: string }) {
  const id = useId()
  const wrapRef = useRef<HTMLSpanElement>(null)
  const boxRef = useRef<HTMLSpanElement>(null)
  const [hover, setHover] = useState(false)
  const [keyboardFocus, setKeyboardFocus] = useState(false)
  const [pinned, setPinned] = useState(false)
  const open = hover || keyboardFocus || pinned

  // 열릴 때 상자가 화면 밖으로 나가면 가로로 옮긴다.
  useLayoutEffect(() => {
    const box = boxRef.current
    if (!open || !box) return
    box.style.transform = ''
    const rect = box.getBoundingClientRect()
    const dx = clampShift(rect.left, rect.width, document.documentElement.clientWidth)
    box.style.transform = dx ? `translateX(${dx}px)` : ''
  }, [open])

  // 눌러서 연 설명은 바깥을 누르면 닫는다(터치 기기는 blur가 오지 않을 수 있다).
  useEffect(() => {
    if (!pinned) return
    const onDown = (e: PointerEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setPinned(false)
    }
    document.addEventListener('pointerdown', onDown)
    return () => document.removeEventListener('pointerdown', onDown)
  }, [pinned])

  return (
    // hover는 감싼 요소에서 받아, 마우스를 설명 상자로 옮겨도 닫히지 않게 한다.
    <span
      className="help"
      ref={wrapRef}
      onPointerEnter={(e) => e.pointerType === 'mouse' && setHover(true)}
      onPointerLeave={(e) => e.pointerType === 'mouse' && setHover(false)}
    >
      <button
        type="button"
        className="help-icon"
        aria-label={`${label} 설명`}
        aria-describedby={id}
        aria-expanded={open}
        // 마우스·터치로 누를 때는 :focus-visible이 아니어서 pinned만 바뀐다.
        onFocus={(e) => setKeyboardFocus(e.currentTarget.matches(':focus-visible'))}
        onBlur={() => {
          setKeyboardFocus(false)
          setPinned(false)
        }}
        onClick={() => setPinned((p) => !p)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            setKeyboardFocus(false)
            setPinned(false)
          }
        }}
      >
        ?
      </button>
      <span id={id} role="tooltip" className="help-box" ref={boxRef} hidden={!open}>
        {text}
      </span>
    </span>
  )
}
