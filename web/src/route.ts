import { useEffect, useState } from 'react'
import { type GroupId, isGroupId } from './groups'
import { isPageFilter, type PageFilter } from './rule'

// 화면 주소. 라이브러리 없이 해시로 나눈다.
// 첫 화면은 내 문서다. 벤치마크 평가 화면은 메뉴에 없고 주소로만 연다.
// 규칙 찾기(서버를 쓰는 화면). 작업 번호는 서버가 준 job_id(j_로 시작)다.
//   빈 주소, #/, #/rule                      내 문서
//   #/rule/new                              새 문서: 샘플 올리기부터 시작까지
//   #/rule/<작업>                           진행과 결과
//   #/rule/<작업>/pages?filter=<값>         쪽 목록
//   #/rule/<작업>/page/<쪽>                 쪽 상세
// 벤치마크 평가. 고른 실행은 해시 앞 쿼리(?run=<id>)에 둔다. 해시 화면 주소와 따로 움직이고 새로고침해도 남는다.
//   #/eval                  요약표
//   #/pages?group=<그룹>     페이지 목록
//   #/page/<id>             페이지 상세 (id는 pages.json의 id)
export type EvalRoute =
  | { view: 'summary' }
  | { view: 'pages'; group: GroupId }
  | { view: 'page'; id: string }
export type RuleRoute =
  | { view: 'rule-docs' }
  | { view: 'rule-new' }
  | { view: 'rule-job'; jobId: string }
  | { view: 'rule-pages'; jobId: string; filter: PageFilter }
  | { view: 'rule-page'; jobId: string; pageId: string }
export type Route = EvalRoute | RuleRoute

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
  if (parts[0] === 'eval') return { view: 'summary' }
  if (parts[0] === 'rule') return parseRule(parts.slice(1).map(decodeURIComponent), query)
  return { view: 'rule-docs' }
}

function parseRule([jobId, kind, pageId]: string[], query: string): RuleRoute {
  if (!jobId) return { view: 'rule-docs' }
  if (jobId === 'new') return { view: 'rule-new' }
  if (kind === 'pages') {
    const filter = new URLSearchParams(query).get('filter')
    return { view: 'rule-pages', jobId, filter: isPageFilter(filter) ? filter : 'all' }
  }
  if (kind === 'page' && pageId) return { view: 'rule-page', jobId, pageId }
  return { view: 'rule-job', jobId }
}

export function isRuleRoute(route: Route): route is RuleRoute {
  return route.view.startsWith('rule')
}

export const DOCS_HREF = '#/'
export const NEW_DOC_HREF = '#/rule/new'
export const EVAL_HREF = '#/eval'

export function ruleJobHref(jobId: string): string {
  return `#/rule/${encodeURIComponent(jobId)}`
}

export function rulePagesHref(jobId: string, filter: PageFilter = 'all'): string {
  return `${ruleJobHref(jobId)}/pages?filter=${filter}`
}

export function rulePageHref(jobId: string, pageId: string): string {
  return `${ruleJobHref(jobId)}/page/${encodeURIComponent(pageId)}`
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

/** 주소 쿼리(location.search)에서 고른 실행 id를 읽는다. */
export function readRunParam(search: string): string | null {
  return new URLSearchParams(search).get('run') || null
}

/** 쿼리의 run 값만 바꾼 쿼리 문자열. 다른 쿼리 값은 그대로 둔다. */
export function withRunParam(search: string, runId: string): string {
  const params = new URLSearchParams(search)
  params.set('run', runId)
  return `?${params.toString()}`
}

/** 실행을 바꿀 때 머물 화면. 페이지 상세는 같은 id가 다른 실행에 없으므로 목록으로 보낸다. */
export function hashAfterRunChange(route: Route, currentHash: string): string {
  return route.view === 'page' ? pagesHref('all') : currentHash || EVAL_HREF
}

/** 주소의 run 값. 드롭다운으로 바꾸면 기록을 남겨 뒤로 가기로 돌아갈 수 있다. */
/**
 * 주소의 run 값을 히스토리를 늘리지 않고 바꾼다. run 없이 열었거나 목록에 없는 id여서
 * 기본 실행을 골랐을 때, 주소에도 실제로 보고 있는 실행을 남긴다.
 */
export function replaceRunParam(runId: string): void {
  const { pathname, search, hash } = window.location
  if (readRunParam(search) === runId) return
  window.history.replaceState(window.history.state, '', `${pathname}${withRunParam(search, runId)}${hash}`)
}

export function useRunParam(): [string | null, (runId: string, route: Route) => void] {
  const [run, setRun] = useState(() => readRunParam(window.location.search))
  useEffect(() => {
    const onPop = () => setRun(readRunParam(window.location.search))
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])
  const select = (runId: string, route: Route) => {
    const { pathname, search, hash } = window.location
    const nextHash = hashAfterRunChange(route, hash)
    window.history.pushState(null, '', `${pathname}${withRunParam(search, runId)}${nextHash}`)
    setRun(runId)
    // pushState는 hashchange를 일으키지 않으므로 화면 주소도 직접 알린다.
    if (nextHash !== hash) window.dispatchEvent(new HashChangeEvent('hashchange'))
  }
  return [run, select]
}
