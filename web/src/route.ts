import { useEffect, useState } from 'react'
import { type GroupId, isGroupId } from './groups'

// 화면 주소. 라이브러리 없이 해시로 나눈다.
//   #/                      요약표
//   #/pages?group=<그룹>     페이지 목록
//   #/page/<id>             페이지 상세 (id는 pages.json의 id)
export type Route =
  | { view: 'summary' }
  | { view: 'pages'; group: GroupId }
  | { view: 'page'; id: string }

export function parseHash(hash: string): Route {
  const [path, query = ''] = hash.replace(/^#/, '').split('?')
  const parts = path.split('/').filter(Boolean)

  if (parts[0] === 'pages') {
    const group = new URLSearchParams(query).get('group')
    return { view: 'pages', group: isGroupId(group) ? group : 'all' }
  }
  if (parts[0] === 'page' && parts.length === 2) {
    return { view: 'page', id: decodeURIComponent(parts[1]) }
  }
  return { view: 'summary' }
}

export function pagesHref(group: GroupId): string {
  return `#/pages?group=${group}`
}

export function pageHref(id: string): string {
  return `#/page/${encodeURIComponent(id)}`
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash))
  useEffect(() => {
    const onChange = () => {
      setRoute(parseHash(window.location.hash))
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
