import { useState } from 'react'
import { messageOf } from './useLoad'

/** 누르면 한 번 확인한 뒤 지운다. 실패하면 이유를 보이고 다시 누를 수 있다. */
export function DeleteButton({ label, confirmText, disabled, onDelete }: { label: string; confirmText: string; disabled?: boolean; onDelete: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async () => {
    if (!window.confirm(confirmText)) return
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
      <button type="button" className="danger" disabled={busy || disabled} onClick={() => void run()}>
        {busy ? '지우는 중…' : label}
      </button>
      {error && <p className="error" role="alert">다 지우지 못했습니다. {error}</p>}
    </>
  )
}
