import { useEffect, useState } from 'react'
import type { Api, Me } from '../../api'
import { money } from '../../rule'

const REFRESH_MS = 5000

/** 상단의 사용 가능 금액. 작업이 도는 동안에도 줄어들어, 주기적으로와 화면을 옮길 때 다시 읽는다. */
export function Balance({ api, screen }: { api: Api; screen: string }) {
  const [me, setMe] = useState<Me | null>(null)

  useEffect(() => {
    const leave = new AbortController()
    let timer: number | undefined
    const read = async () => {
      try {
        const next = await api.me(leave.signal)
        if (!leave.signal.aborted) setMe(next)
      } catch {
        // 잠깐 못 읽으면 마지막 값을 그대로 둔다.
      }
      if (!leave.signal.aborted) timer = window.setTimeout(() => void read(), REFRESH_MS)
    }
    void read()
    return () => {
      leave.abort()
      window.clearTimeout(timer)
    }
  }, [api, screen])

  if (!me) return null
  return (
    <span className="balance">
      사용 가능 <strong>{money(me.remaining_usd)}</strong> <span className="note">/ {money(me.limit_usd)}</span>
    </span>
  )
}
