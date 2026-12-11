// 화면 틀을 잡기 위한 가짜 평가 결과를 만든다. 실제 측정값이 아니다.
// 형식은 docs/output-format.md를 따른다(runs.json + 실행마다 runs/<id>/ 폴더).
// 실행: npm run sample  →  public/sample/runs.json, runs/<id>/{summary.json, pages.json, pages/sample-page.png}

import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { deflateSync } from 'node:zlib'

const OUT = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'sample')
const COST = { 'r-1-mini': 0.001, 'r-1': 0.01 }
const ORACLE_TOLERANCE = 0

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
  // ParseBench와 DocLayNet 모두 같은 class 이름 체계로 둔다(가짜 데이터라 구분하지 않는다).
  const regions = [
    { class: 'Title', bbox: [0.08, 0.06, 0.6, 0.05] },
    { class: 'Text', bbox: [0.08, 0.14, 0.84, round(between(0.1, 0.2))] },
  ]
  if (hasTable) regions.push({ class: 'Table', bbox: [0.08, 0.4, 0.84, round(between(0.2, 0.3))] })
  else regions.push({ class: 'Picture', bbox: [0.2, 0.42, 0.6, round(between(0.2, 0.3))] })
  regions.push({ class: 'Page-footer', bbox: [0.4, 0.94, 0.2, 0.02] })
  return regions
}

// 모델 상자(results.<모델>.boxes). 난수를 쓰지 않아 다른 가짜 값은 그대로다.
// mini는 정답 상자 그대로, r-1은 쪽마다 다르게 어긋나게 해 비교 화면의 칩이 생기게 한다.
function addBoxes(page, i) {
  const textOf = (model, cls) => {
    const lines = page.results[model].md.split('\n')
    if (cls === 'Title') return lines[0].replace(/^# /, '')
    if (cls === 'Text') return lines[2]
    if (cls === 'Table') return lines[4]
    return ''
  }
  const boxesOf = (model) => page.gt.map((g) => ({ label: g.class, bbox: [...g.bbox], text: textOf(model, g.class) }))
  const mini = boxesOf('r-1-mini')
  let r1 = boxesOf('r-1')
  if (i % 5 === 0) {
    // r-1이 제목과 본문을 목록 하나로 합친 경우
    const [title, text] = r1
    const merged = [title.bbox[0], title.bbox[1], Math.max(title.bbox[2], text.bbox[2]), text.bbox[1] + text.bbox[3] - title.bbox[1]]
    r1 = [{ label: 'List-item', bbox: merged.map((v) => round(v, 4)), text: `${title.text}\n${text.text}` }, ...r1.slice(2)]
  } else if (i % 5 === 1) {
    r1[0].label = 'Section-header' // 같은 자리, 종류만 다름
  } else if (i % 5 === 2) {
    r1[r1.length - 1].bbox[0] = round(r1[r1.length - 1].bbox[0] + 0.03, 4) // 위치만 조금 다름
  }
  page.results['r-1-mini'].boxes = mini
  page.results['r-1'].boxes = r1
}

// 실행 하나의 가짜 결과. unscored만큼 마지막 쪽들은 r-1 점수가 없다(채점 안 된 쪽).
function makeRun({ id, label, datasetId, dataset, source, gtNote, docName, titleName, tagChoices, pageCount, unscored, generatedAt, pagesListSha }) {
  const pages = []
  for (let i = 0; i < pageCount; i++) {
    const doc = docName(i)
    const pageId = `${doc}-p1`
    const hasTable = i % 10 < 3 // 30%: 라우터가 r-1로 보낸다
    const scored = i < pageCount - unscored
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
    const scores = { 'r-1-mini': mini, 'r-1': scored ? r1 : null }
    const result = (model, secs) => ({
      md: markdown(pageId, hasTable, model),
      seconds: round(secs, 2),
      cost_usd: COST[model],
      score: scores[model],
      origin: datasetId === 'parsebench-layout' ? 'public' : 'api',
    })
    const routedModel = hasTable ? 'r-1' : 'r-1-mini'
    const oracleModel = scored ? (mini >= r1 - ORACLE_TOLERANCE ? 'r-1-mini' : 'r-1') : null
    pages.push({
      id: pageId,
      doc,
      page: 1,
      title: titleName(i),
      source: `${source}/${doc}.pdf`,
      // 가짜 데이터는 모든 쪽이 그 실행 폴더의 같은 빈 이미지를 쓴다(실행 폴더 기준 경로).
      image: 'pages/sample-page.png',
      tags: [pick(tagChoices)],
      results: { 'r-1-mini': result('r-1-mini', between(1, 4)), 'r-1': result('r-1', between(4, 12)) },
      routed: {
        model: routedModel,
        reasons: hasTable ? ['table'] : ['no_table'],
        cost_usd: round(COST['r-1-mini'] + (hasTable ? COST['r-1'] : 0), 4),
        score: scores[routedModel],
      },
      oracle: oracleModel
        ? { model: oracleModel, cost_usd: COST[oracleModel], score: scores[oracleModel] }
        : { model: null, cost_usd: null, score: null },
      gt: groundTruth(hasTable),
    })
  }

  pages.forEach(addBoxes)

  // 전략 합계는 채점된 쪽만으로 계산한다(docs/output-format.md).
  const scoredPages = pages.filter((p) => p.oracle.model != null)
  const mean = (xs) => round(xs.reduce((a, b) => a + b, 0) / xs.length)
  const sum = (xs) => round(xs.reduce((a, b) => a + b, 0), 4)
  const countBy = (models) => {
    const counts = {}
    for (const m of models) counts[m] = (counts[m] ?? 0) + 1
    return counts
  }
  const strategy = (name, choose, cost) => ({
    name,
    cost_usd: sum(scoredPages.map(cost)),
    score: mean(scoredPages.map((p) => p.results[choose(p)].score)),
    counts: countBy(scoredPages.map(choose)),
  })

  const summary = {
    generated_at: generatedAt,
    metric: 'layout_grounding_pass_rate',
    dataset,
    run_id: id,
    dataset_id: datasetId,
    dataset_source: source === PARSEBENCH_SOURCE
      ? { name: 'llamaindex/ParseBench-2 (layout)', revision: null, split: null }
      : { name: 'docling-project/DocLayNet-v1.2', revision: '0daf93102e2efce76c3e11a274a5e0d0969391d3', split: 'test' },
    pages_list: { path: `samples/${id}.txt`, sha256: pagesListSha },
    gt_note: gtNote,
    pages: pages.length,
    scored_pages: scoredPages.length,
    oracle_tolerance: ORACLE_TOLERANCE,
    strategies: [
      strategy('r-1-only', () => 'r-1', () => COST['r-1']),
      strategy('mini-only', () => 'r-1-mini', () => COST['r-1-mini']),
      strategy('routed', (p) => p.routed.model, (p) => p.routed.cost_usd),
      strategy('oracle', (p) => p.oracle.model, (p) => p.oracle.cost_usd),
    ],
  }
  const entry = {
    id,
    label,
    dataset_id: datasetId,
    pages: summary.pages,
    scored_pages: summary.scored_pages,
    path: `runs/${id}`,
    generated_at: generatedAt,
  }
  return { entry, summary, pages }
}

const PARSEBENCH_SOURCE = '../../../../../../parser-assess/data/parsebench-2/data_parsebench-2/layout'
const hex = (n) => Array.from({ length: n }, () => Math.floor(rand() * 16).toString(16)).join('')

const runs = [
  makeRun({
    id: 'parsebench-layout-100',
    label: '가짜 ParseBench-2 layout 100쪽',
    datasetId: 'parsebench-layout',
    dataset: '가짜 데이터: ParseBench-2 layout (100쪽)',
    source: PARSEBENCH_SOURCE,
    gtNote: '(가짜) ParseBench-2 정답(test.json) 그대로',
    docName: (i) => `annotated__sample-doc-${String(i + 1).padStart(3, '0')}`,
    // ParseBench 정답에는 원본 문서명이 없어 title은 null이다.
    titleName: () => null,
    tagChoices: ['easy', 'medium', 'hard'],
    pageCount: 100,
    unscored: 0,
    generatedAt: new Date('2026-12-08T17:20:00+09:00').toISOString(),
    pagesListSha: hex(64),
  }),
  makeRun({
    id: 'doclaynet-test-100',
    label: '가짜 DocLayNet test 100쪽',
    datasetId: 'doclaynet-test',
    dataset: '가짜 데이터: DocLayNet test (100쪽)',
    source: '../../../../datasets/doclaynet-test/layout',
    gtNote: '(가짜) DocLayNet 상자 + PDF 글자 조각. 단어 규칙 없음',
    docName: () => `doclaynet__${hex(64)}`,
    // 난수를 쓰지 않아 다른 가짜 값은 그대로다. 10쪽마다 한 번은 원본 문서명이 없는 경우(null)로 둔다.
    titleName: (i) => (i % 10 === 9 ? null : `sample-report-${String(Math.floor(i / 5) + 1).padStart(2, '0')}.pdf · 원본 ${(i % 5) * 7 + 3}쪽`),
    tagChoices: ['financial_reports', 'scientific_articles', 'laws_and_regulations', 'government_tenders', 'manuals', 'patents'],
    pageCount: 100,
    unscored: 2,
    generatedAt: new Date('2026-12-09T18:00:00+09:00').toISOString(),
    pagesListSha: hex(64),
  }),
]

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


// 예전 구조(루트의 summary.json, pages.json, pages/)와 옛 실행 폴더를 지우고 새로 쓴다.
for (const name of ['summary.json', 'pages.json', 'pages', 'runs', 'runs.json']) {
  rmSync(join(OUT, name), { recursive: true, force: true })
}
const png = blankPagePng()
for (const { entry, summary, pages } of runs) {
  const dir = join(OUT, entry.path)
  mkdirSync(join(dir, 'pages'), { recursive: true })
  pages.sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
  writeFileSync(join(dir, 'pages.json'), `${JSON.stringify(pages, null, 2)}\n`)
  writeFileSync(join(dir, 'summary.json'), `${JSON.stringify(summary, null, 2)}\n`)
  writeFileSync(join(dir, 'pages', 'sample-page.png'), png)
  console.log(`가짜 실행 ${entry.id}: ${pages.length}쪽 (채점 ${summary.scored_pages}쪽) → ${dir}`)
}
const runsFile = {
  generated_at: runs.map((r) => r.entry.generated_at).sort().at(-1),
  runs: runs.map((r) => r.entry).sort((a, b) => (a.id < b.id ? -1 : 1)),
}
writeFileSync(join(OUT, 'runs.json'), `${JSON.stringify(runsFile, null, 2)}\n`)
console.log(`실행 목록 ${runsFile.runs.length}개를 ${join(OUT, 'runs.json')}에 썼습니다`)
