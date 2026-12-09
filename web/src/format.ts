export function usd(value: number): string {
  return `$${value.toFixed(value >= 0.1 ? 2 : 3)}`
}

export function score(value: number | null | undefined): string {
  return value == null ? '-' : value.toFixed(3)
}

/** 부호를 붙인 점수 차. */
export function scoreDelta(value: number | null | undefined): string {
  if (value == null) return '-'
  const sign = value > 0 ? '+' : value < 0 ? '−' : '±'
  return `${sign}${Math.abs(value).toFixed(3)}`
}

export function seconds(value: number): string {
  return `${value.toFixed(1)}초`
}

export function percent(value: number): string {
  return `${Math.round(value * 100)}%`
}

/** 화면에 보일 페이지 이름. title이 있으면 그것, 없으면 doc. */
export function pageTitle(page: { title?: string | null; doc: string }): string {
  return page.title ?? page.doc
}

/** 긴 doc 값(예: doclaynet__<sha 64자>)을 앞부분만 남겨 줄인다. 전체 값은 title 속성 등으로 따로 보인다. */
export function shortDoc(doc: string, max = 28): string {
  return doc.length > max ? `${doc.slice(0, max)}…` : doc
}
