import type { Api } from '../../api'
import { DOCS_HREF, ruleJobHref, rulePageHref, rulePagesHref } from '../../route'
import { filterSamplePages, PAGE_FILTERS, type PageFilter, rate } from '../../rule'
import { useLoad } from './useLoad'

export const DIFFERENCE_NOTE =
  '차이는 비싼 파서 결과를 기준으로 낱말, 표, 읽은 영역이 얼마나 다른지입니다. 차이가 0%여도 읽는 순서 등은 다를 수 있어, 저렴한 파서로 충분하다는 뜻은 아닙니다.'

export function RulePages({ api, jobId, filter }: { api: Api; jobId: string; filter: PageFilter }) {
  const { data: pages, error } = useLoad(jobId, (signal) => api.pages(jobId, signal))
  if (error) return <p className="error" role="alert">{error}</p>
  if (!pages) return <p className="muted">쪽 목록을 읽는 중…</p>
  const shown = filterSamplePages(pages, filter)
  return (
    <>
      <p>
        <a href={DOCS_HREF}>← 내 문서</a> · <a href={ruleJobHref(jobId)}>진행과 결과</a>
      </p>
      <h1>쪽마다 두 파서의 차이</h1>
      <p className="note">{DIFFERENCE_NOTE}</p>
      <nav className="tabs" aria-label="쪽 거르기">
        {PAGE_FILTERS.map((f) => (
          <a key={f.id} href={rulePagesHref(jobId, f.id)} className={f.id === filter ? 'active' : undefined} aria-current={f.id === filter ? 'page' : undefined}>
            {f.label} <span className="count">{filterSamplePages(pages, f.id).length}</span>
          </a>
        ))}
      </nav>
      {shown.length === 0 ? (
        <p className="muted">해당하는 쪽이 없습니다.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>쪽</th>
              <th className="num">두 파서의 차이</th>
              <th>규칙의 선택</th>
              <th>영역 상자</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((p) => (
              <tr key={p.page_id}>
                <td>
                  <a href={rulePageHref(jobId, p.page_id)}>
                    {p.file} · {p.page}쪽
                  </a>
                </td>
                <td className="num">{rate(p.difference)}</td>
                <td>
                  {p.sent ? '비싼 파서로 보냄' : '저렴한 파서로 끝냄'}
                  {p.missed && <span className="flag">차이가 허용 오차보다 큼</span>}
                </td>
                <td>{p.has_boxes ? '있음' : '없음'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}
