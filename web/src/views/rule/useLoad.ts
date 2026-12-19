import { useEffect, useState } from 'react'

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** key가 바뀔 때마다 한 번 읽는다. 떠난 화면의 늦은 답은 버리고, key가 다른 옛 값은 보이지 않는다. */
export function useLoad<T>(key: string, load: (signal: AbortSignal) => Promise<T>): { data?: T; error?: string } {
  const [state, setState] = useState<{ key: string; data?: T; error?: string } | null>(null)
  useEffect(() => {
    const leave = new AbortController()
    load(leave.signal).then(
      (data) => leave.signal.aborted || setState({ key, data }),
      (e: unknown) => leave.signal.aborted || setState({ key, error: messageOf(e) }),
    )
    return () => leave.abort()
    // load는 그릴 때마다 새 함수라 key로만 다시 읽는다.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  return state?.key === key ? state : {}
}
