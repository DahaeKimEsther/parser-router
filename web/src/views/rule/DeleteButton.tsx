import { useState } from 'react'
import { messageOf } from './useLoad'

/** 누르면 지운다. confirmText를 주면 한 번 확인한 뒤 지운다. 실패하면 이유를 보이고 다시 누를 수 있다. */
export function DeleteButton({ label, icon, confirmText, disabled, onDelete }: { label: string; icon?: string; confirmText?: string; disabled?: boolean; onDelete: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async () => {
    if (confirmText && !window.confirm(confirmText)) return
    setBusy(true)
    setError(null)
    try {
      await onDelete()
    } catch (e) {
      setError(messageOf(e))
    }
    setBusy(false)
  }
  return (
    <>
      {/* icon을 주면 글 대신 아이콘만 보이고, label은 이름과 도움말로 쓴다. */}
      <button type="button" className={icon ? 'rule-x' : 'danger'} aria-label={label} title={icon ? label : undefined} disabled={busy || disabled} onClick={() => void run()}>
        {busy ? (icon ? '…' : '지우는 중…') : (icon ?? label)}
      </button>
      {error && <p className="error" role="alert">다 지우지 못했습니다. {error}</p>}
    </>
  )
}
