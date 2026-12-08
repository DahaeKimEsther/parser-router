// 화면 틀을 잡기 위한 가짜 평가 결과를 만든다. 실제 측정값이 아니다.
// 형식은 docs/output-format.md를 따른다.
// 실행: npm run sample  →  public/sample/pages.json, summary.json, pages/sample-page.png

import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { deflateSync } from 'node:zlib'

const OUT = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'sample')
const COST = { 'r-1-mini': 0.001, 'r-1': 0.01 }
const ORACLE_TOLERANCE = 0
const PAGE_COUNT = 100

// 실행할 때마다 같은 값이 나오도록 고정 시드 난수를 쓴다.
let seed = 42
function rand() {
  seed = (seed * 1103515245 + 12345) % 2 ** 31
  return seed / 2 ** 31
}
const between = (lo, hi) => lo + (hi - lo) * rand()
const round = (v, d = 3) => Number(v.toFixed(d))
const pick = (xs) => xs[Math.floor(rand() * xs.length)]

function markdown(id, hasTable, model) {
  const body = `# ${id}\n\n(가짜 데이터) ${model}가 파싱한 본문 예시입니다. 실제 결과가 아닙니다.\n`
  if (!hasTable) return body
  if (model === 'r-1-mini') {
    return `${body}\n| 항목 | 2024 | 2025 |\n|---|---|---|\n| 매출 | 120 | 135 |\n| 영업이익 | 14 |  |\n`
  }
  return `${body}\n<table>\n  <tr><th>항목</th><th>2024</th><th>2025</th></tr>\n  <tr><td>매출</td><td>120</td><td>135</td></tr>\n  <tr><td>영업이익</td><td>14</td><td>17</td></tr>\n</table>\n`
}

function groundTruth(hasTable) {
  const regions = [
    { class: 'Title', bbox: [0.08, 0.06, 0.6, 0.05] },
    { class: 'Text', bbox: [0.08, 0.14, 0.84, round(between(0.1, 0.2))] },
  ]
  if (hasTable) regions.push({ class: 'Table', bbox: [0.08, 0.4, 0.84, round(between(0.2, 0.3))] })
  else regions.push({ class: 'Picture', bbox: [0.2, 0.42, 0.6, round(between(0.2, 0.3))] })
  regions.push({ class: 'Page-footer', bbox: [0.4, 0.94, 0.2, 0.02] })
  return regions
}

const pages = []
for (let i = 0; i < PAGE_COUNT; i++) {
  const doc = `annotated__sample-doc-${String(i + 1).padStart(3, '0')}`
  const id = `${doc}-p1`
  const hasTable = i % 10 < 3 // 30쪽: 라우터가 r-1로 보낸다
  const r1 = round(between(0.75, 1))
  // 표가 없으면 대체로 같고, 일부는 크게 떨어진다(라우터가 놓침). 표가 있으면 대체로 떨어진다.
  const roll = rand()
  const drop = hasTable
    ? roll < 0.2
      ? 0
      : between(0.05, 0.3)
    : roll < 0.7
      ? 0
      : roll < 0.9
        ? between(0, 0.03)
        : between(0.1, 0.3)
  const mini = round(Math.max(0, r1 - drop))
  const scores = { 'r-1-mini': mini, 'r-1': r1 }
  const result = (model, secs) => ({
    md: markdown(id, hasTable, model),
    seconds: round(secs, 2),
    cost_usd: COST[model],
    score: scores[model],
    origin: 'public',
  })
  const routedModel = hasTable ? 'r-1' : 'r-1-mini'
  const oracleModel = mini >= r1 - ORACLE_TOLERANCE ? 'r-1-mini' : 'r-1'
  pages.push({
    id,
    doc,
    page: 1,
    source: `../../../../parser-assess/data/parsebench-2/data_parsebench-2/layout/${doc}.pdf`,
    // 가짜 데이터는 모든 쪽이 같은 빈 이미지를 쓴다.
    image: 'pages/sample-page.png',
    tags: [pick(['easy', 'medium', 'hard'])],
    results: { 'r-1-mini': result('r-1-mini', between(1, 4)), 'r-1': result('r-1', between(4, 12)) },
    routed: {
      model: routedModel,
      reasons: hasTable ? ['table'] : ['no_table'],
      cost_usd: round(COST['r-1-mini'] + (hasTable ? COST['r-1'] : 0), 4),
      score: scores[routedModel],
    },
    oracle: { model: oracleModel, cost_usd: COST[oracleModel], score: scores[oracleModel] },
    gt: groundTruth(hasTable),
  })
}

const mean = (xs) => round(xs.reduce((a, b) => a + b, 0) / xs.length)
const sum = (xs) => round(xs.reduce((a, b) => a + b, 0), 4)
const countBy = (models) => {
  const counts = {}
  for (const m of models) counts[m] = (counts[m] ?? 0) + 1
  return counts
}
const strategy = (name, choose, cost) => ({
  name,
  cost_usd: sum(pages.map(cost)),
  score: mean(pages.map((p) => p.results[choose(p)].score)),
  counts: countBy(pages.map(choose)),
})

const summary = {
  generated_at: new Date('2026-12-08T17:20:00+09:00').toISOString(),
  metric: 'layout_grounding_pass_rate',
  dataset: `가짜 데이터 (${PAGE_COUNT}쪽)`,
  pages: pages.length,
  scored_pages: pages.length,
  oracle_tolerance: ORACLE_TOLERANCE,
  strategies: [
    strategy('r-1-only', () => 'r-1', () => COST['r-1']),
    strategy('mini-only', () => 'r-1-mini', () => COST['r-1-mini']),
    strategy('routed', (p) => p.routed.model, (p) => p.routed.cost_usd),
    strategy('oracle', (p) => p.oracle.model, (p) => p.oracle.cost_usd),
  ],
}

// 612x792 흰 바탕에 회색 테두리를 두른 PNG. 외부 라이브러리 없이 만든다.
function blankPagePng(width = 612, height = 792) {
  const crcTable = Array.from({ length: 256 }, (_, n) => {
    let c = n
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    return c >>> 0
  })
  const crc32 = (buf) => {
    let c = 0xffffffff
    for (const b of buf) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8)
    return (c ^ 0xffffffff) >>> 0
  }
  const chunk = (type, data) => {
    const len = Buffer.alloc(4)
    len.writeUInt32BE(data.length)
    const body = Buffer.concat([Buffer.from(type), data])
    const crc = Buffer.alloc(4)
    crc.writeUInt32BE(crc32(body))
    return Buffer.concat([len, body, crc])
  }
  const header = Buffer.alloc(13)
  header.writeUInt32BE(width, 0)
  header.writeUInt32BE(height, 4)
  header[8] = 8 // 비트 깊이
  header[9] = 0 // 회색조
  const raw = Buffer.alloc((width + 1) * height, 0xff)
  for (let y = 0; y < height; y++) {
    raw[y * (width + 1)] = 0 // 필터 없음
    for (let x = 0; x < width; x++) {
      if (x < 2 || y < 2 || x >= width - 2 || y >= height - 2) raw[y * (width + 1) + 1 + x] = 0xc8
    }
  }
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ])
}

mkdirSync(join(OUT, 'pages'), { recursive: true })
writeFileSync(join(OUT, 'pages.json'), `${JSON.stringify(pages, null, 2)}\n`)
writeFileSync(join(OUT, 'summary.json'), `${JSON.stringify(summary, null, 2)}\n`)
writeFileSync(join(OUT, 'pages', 'sample-page.png'), blankPagePng())
console.log(`가짜 데이터 ${pages.length}쪽을 ${OUT}에 썼습니다`)
console.log(JSON.stringify(summary.strategies))
