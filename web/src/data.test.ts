import { describe, expect, it } from 'vitest'
import { dataUrl, isMissingResponse, isSafeRelativePath, isValidRun, latestOnly, type LoadResult, pickRun, runBase, safeDataUrl } from './data'
import type { RunEntry } from './types'

function run(id: string, dataset_id: string): RunEntry {
  return { id, label: id, dataset_id, pages: 100, scored_pages: 100, path: `runs/${id}`, generated_at: '' }
}

describe('pickRun', () => {
  // runs.json은 id 순서라 doclaynet이 먼저 온다.
  const runs = [run('doclaynet-test-100', 'doclaynet-test'), run('parsebench-layout-514', 'parsebench-layout')]

  it('주소에 있는 실행을 고른다', () => {
    expect(pickRun(runs, 'doclaynet-test-100')?.id).toBe('doclaynet-test-100')
  })

  it('주소에 없거나 목록에 없는 id면 주 데이터셋(parsebench-layout)을 고른다', () => {
    expect(pickRun(runs, null)?.id).toBe('parsebench-layout-514')
    expect(pickRun(runs, 'gone-1')?.id).toBe('parsebench-layout-514')
  })

  it('주 데이터셋이 없으면 첫 실행, 목록이 비면 없음', () => {
    expect(pickRun([runs[0]], null)?.id).toBe('doclaynet-test-100')
    expect(pickRun([], null)).toBeUndefined()
  })
})

describe('dataUrl, runBase', () => {
  it('실행 폴더를 기준으로 이미지 경로를 붙이고 조각마다 인코딩한다', () => {
    const base = runBase(run('doclaynet-test-100', 'doclaynet-test'), '/eval')
    expect(base).toBe('/eval/runs/doclaynet-test-100')
    expect(dataUrl(base, 'pages/a b#1.png')).toBe('/eval/runs/doclaynet-test-100/pages/a%20b%231.png')
  })

  it('빈 조각과 ./는 버린다', () => {
    expect(dataUrl('/eval', './runs//x/summary.json')).toBe('/eval/runs/x/summary.json')
  })
})

describe('isMissingResponse', () => {
  it('404는 없는 것으로 본다', () => {
    expect(isMissingResponse(404, null)).toBe(true)
  })

  it('개발 서버가 대신 돌려준 index.html(200, text/html)도 없는 것으로 본다', () => {
    expect(isMissingResponse(200, 'text/html')).toBe(true)
  })

  it('JSON 응답은 있는 것, 서버 오류는 없는 것이 아니라 오류로 둔다', () => {
    expect(isMissingResponse(200, 'application/json; charset=utf-8')).toBe(false)
    expect(isMissingResponse(500, 'text/html')).toBe(false)
  })
})

describe('경로 검사', () => {
  it("실행 폴더 밖으로 나가는 경로('..', 절대 경로, 역슬래시)는 열지 않는다", () => {
    for (const bad of ['../summary.json', 'pages/../../x.png', '/etc/passwd', 'pages\\x.png', '']) {
      expect(isSafeRelativePath(bad)).toBe(false)
      expect(safeDataUrl('/eval/runs/a-1', bad)).toBeNull()
    }
    expect(() => dataUrl('/eval', '../x.json')).toThrow()
  })

  it('이름에 점이 들어간 파일은 연다', () => {
    expect(safeDataUrl('/eval/runs/a-1', 'pages/a..b.png')).toBe('/eval/runs/a-1/pages/a..b.png')
  })

  it('실행은 path가 runs/<id>이고 id가 폴더 이름 한 조각일 때만 쓴다', () => {
    expect(isValidRun(run('doclaynet-test-100', 'doclaynet-test'))).toBe(true)
    const bad = (id: string, path: string) => ({ ...run('x', 'd'), id, path })
    expect(isValidRun(bad('a-1', 'runs/b-1'))).toBe(false)
    expect(isValidRun(bad('a-1', '.'))).toBe(false)
    expect(isValidRun(bad('..', 'runs/..'))).toBe(false)
    expect(isValidRun(bad('a/b', 'runs/a/b'))).toBe(false)
    expect(isValidRun(null as unknown as RunEntry)).toBe(false)
  })
})

describe('latestOnly', () => {
  function deferred<T>() {
    let resolve!: (v: T) => void
    let reject!: (e: unknown) => void
    const promise = new Promise<T>((res, rej) => {
      resolve = res
      reject = rej
    })
    return { promise, resolve, reject }
  }

  it('실행을 바꾼 뒤 늦게 온 이전 응답은 버린다 (응답을 역순으로 끝냄)', async () => {
    const pending = { a: deferred<string>(), b: deferred<string>() }
    const load = latestOnly((id: 'a' | 'b') => pending[id].promise)
    const got: LoadResult<string>[] = []
    load('a', (r) => got.push(r))
    load('b', (r) => got.push(r))

    pending.b.resolve('B 데이터')
    await pending.b.promise
    pending.a.resolve('A 데이터') // 늦게 도착한 이전 실행
    await pending.a.promise
    await Promise.resolve()

    expect(got).toEqual([{ ok: true, value: 'B 데이터' }])
  })

  it('이전 요청의 실패도 지금 실행을 덮어쓰지 않는다', async () => {
    const pending = { a: deferred<string>(), b: deferred<string>() }
    const load = latestOnly((id: 'a' | 'b') => pending[id].promise)
    const got: LoadResult<string>[] = []
    load('a', (r) => got.push(r))
    load('b', (r) => got.push(r))

    pending.a.reject(new Error('A 실패'))
    pending.b.resolve('B 데이터')
    await Promise.allSettled([pending.a.promise, pending.b.promise])
    await Promise.resolve()

    expect(got).toEqual([{ ok: true, value: 'B 데이터' }])
  })
})
