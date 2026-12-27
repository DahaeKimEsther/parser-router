import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, createApi, deleteJobAndUnusedUpload, type JobState, type JobStatus, MAX_POLL_FAILURES, mergeJob, POLL_MS, pollJob, replaceUpload, resumeJob } from './api'

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const fetchMock = vi.fn<typeof fetch>()
beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const call = (i = 0) => {
  const [url, init] = fetchMock.mock.calls[i]
  return { url: String(url), init: init!, headers: new Headers(init!.headers) }
}

describe('요청', () => {
  it('모든 요청에 접속 코드 헤더를 붙인다', async () => {
    fetchMock.mockImplementation(async () => json({ pages: [] }))
    const api = createApi('code-1')
    await api.parsers()
    await api.upload([new File(['x'], 'a.pdf')])
    await api.job('j_1', 0)
    await api.stop('j_1')
    await api.pageImage('j_1', 'p')
    expect(fetchMock).toHaveBeenCalledTimes(5)
    for (let i = 0; i < 5; i++) expect(call(i).headers.get('X-Access-Code')).toBe('code-1')
  })

  it('본문이 있는 요청은 JSON 형식 헤더도 함께 보낸다', async () => {
    fetchMock.mockResolvedValue(json({}))
    const body = { upload_id: 'u_1', pages: [{ file: 'a.pdf', page: 1 }], cheap: 'a', expensive: 'b' }
    await createApi('c').estimate(body)
    expect(call().url).toBe('/api/estimate')
    expect(call().init.method).toBe('POST')
    expect(call().headers.get('Content-Type')).toBe('application/json')
    expect(JSON.parse(String(call().init.body))).toEqual(body)
  })

  it('파일은 files라는 이름으로 모두 보내고 Content-Type은 브라우저에 맡긴다', async () => {
    fetchMock.mockResolvedValue(json({}))
    await createApi('c').upload([new File(['x'], 'a.pdf'), new File(['y'], 'b.pdf')])
    expect((call().init.body as FormData).getAll('files').map((f) => (f as File).name)).toEqual(['a.pdf', 'b.pdf'])
    expect(call().headers.has('Content-Type')).toBe(false)
  })

  it('이어하기 본문에는 확인한 금액만 담는다', async () => {
    fetchMock.mockResolvedValue(json({ job_id: 'j_1', status: 'queued' }))
    await createApi('c').resume('j_1', { accepted_estimate_usd: 1 })
    expect(call().url).toBe('/api/jobs/j_1/resume')
    expect(JSON.parse(String(call().init.body))).toEqual({ accepted_estimate_usd: 1 })
  })

  it('내 정보와 작업 목록을 읽는다', async () => {
    const me = { name: 'default', limit_usd: 1, spent_usd: 0.25, remaining_usd: 0.75 }
    const jobs = [{ job_id: 'j_1', upload_id: 'u_1', status: 'finished', files: ['a.pdf'], pages: 2, cheap: 'a', expensive: 'b', created_at: '2026-12-26T14:10:05+09:00' }]
    fetchMock.mockResolvedValueOnce(json(me)).mockResolvedValueOnce(json({ jobs }))
    expect(await createApi('c').me()).toEqual(me)
    expect(await createApi('c').jobs()).toEqual(jobs)
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual(['/api/me', '/api/jobs'])
  })
})

describe('오류', () => {
  it('서버가 준 code와 message를 그대로 담는다', async () => {
    fetchMock.mockResolvedValue(json({ error: { code: 'estimate_changed', message: '금액이 커졌습니다.' } }, 422))
    const error = await createApi('c').parsers().catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 422, code: 'estimate_changed', message: '금액이 커졌습니다.' })
  })

  it('401이면 접속 코드가 틀렸다고 알린다. 다른 오류에서는 알리지 않는다', async () => {
    const onUnauthorized = vi.fn()
    const api = createApi('c', onUnauthorized)
    fetchMock.mockResolvedValueOnce(json({ error: { code: 'not_found', message: '없음' } }, 404))
    await expect(api.result('j')).rejects.toMatchObject({ code: 'not_found' })
    expect(onUnauthorized).not.toHaveBeenCalled()
    fetchMock.mockResolvedValueOnce(json({ error: { code: 'unauthorized', message: '틀림' } }, 401))
    await expect(api.parsers()).rejects.toMatchObject({ code: 'unauthorized' })
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it('약속한 형식이 아닌 오류(프록시의 빈 답 등)도 읽을 수 있는 글로 바꾼다', async () => {
    fetchMock.mockResolvedValue(new Response('', { status: 500 }))
    await expect(createApi('c').parsers()).rejects.toMatchObject({ status: 500, code: 'internal', message: expect.stringContaining('HTTP 500') })
  })

  it('서버에 닿지 못하면 unreachable이다', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(createApi('c').parsers()).rejects.toMatchObject({ status: 0, code: 'unreachable' })
  })
})

function state(status: JobStatus, ns: number[], next_after: number): JobState {
  return {
    job_id: 'j',
    status,
    upload_id: 'u',
    cheap: 'a',
    expensive: 'b',
    tolerance: 0.02,
    max_iterations: 10,
    progress: { page: 0, pages: 2, iteration: 1, max_iterations: 10, spent_usd: 0 },
    events: ns.map((n) => ({ n, type: 'page_done' })),
    next_after,
  }
}

describe('지우기', () => {
  const gone = () => json({ error: { code: 'not_found', message: '없음' } }, 404)
  const empty = () => new Response(null, { status: 204 })
  const list = (...uploads: string[]) => json({ jobs: uploads.map((upload_id, i) => ({ job_id: `j_${i + 9}`, upload_id })) })
  const requests = () => fetchMock.mock.calls.map(([url, init]) => `${init?.method ?? 'GET'} ${String(url)}`)

  it('작업을 지운 뒤 같은 문서를 쓰는 작업이 없으면 올린 문서도 지운다', async () => {
    fetchMock.mockResolvedValueOnce(empty()).mockResolvedValueOnce(list('u_2')).mockResolvedValueOnce(empty())
    expect(await deleteJobAndUnusedUpload(createApi('c'), 'j_1', 'u_1')).toBe(true)
    expect(requests()).toEqual(['DELETE /api/jobs/j_1', 'GET /api/jobs', 'DELETE /api/uploads/u_1'])
    expect(call(2).headers.get('X-Access-Code')).toBe('c')
  })

  it('같은 문서를 쓰는 다른 작업이 있으면 올린 문서는 남긴다', async () => {
    fetchMock.mockResolvedValueOnce(empty()).mockResolvedValueOnce(list('u_1'))
    expect(await deleteJobAndUnusedUpload(createApi('c'), 'j_1', 'u_1')).toBe(false)
    expect(requests()).toEqual(['DELETE /api/jobs/j_1', 'GET /api/jobs'])
  })

  it('목록을 본 직후 같은 문서로 새 작업이 생겨 문서 지우기가 거절되면(409) 작업만 지운 것으로 본다', async () => {
    const inUse = json({ error: { code: 'conflict', message: '이 업로드를 쓰는 작업이 있습니다.' } }, 409)
    fetchMock.mockResolvedValueOnce(empty()).mockResolvedValueOnce(list()).mockResolvedValueOnce(inUse)
    expect(await deleteJobAndUnusedUpload(createApi('c'), 'j_1', 'u_1')).toBe(false)
    expect(requests()).toEqual(['DELETE /api/jobs/j_1', 'GET /api/jobs', 'DELETE /api/uploads/u_1'])
  })

  it('문서 지우기의 다른 오류는 그대로 알린다', async () => {
    fetchMock.mockResolvedValueOnce(empty()).mockResolvedValueOnce(list()).mockResolvedValueOnce(json({ error: { code: 'internal', message: '오류' } }, 500))
    await expect(deleteJobAndUnusedUpload(createApi('c'), 'j_1', 'u_1')).rejects.toMatchObject({ status: 500, code: 'internal' })
  })

  it('이미 지워진 것(404)은 넘어간다', async () => {
    fetchMock.mockResolvedValueOnce(gone()).mockResolvedValueOnce(list()).mockResolvedValueOnce(gone())
    expect(await deleteJobAndUnusedUpload(createApi('c'), 'j_1', 'u_1')).toBe(true)
    expect(requests()).toHaveLength(3)
  })

  it('작업을 지우지 못하면(409) 올린 문서는 건드리지 않고 알린다', async () => {
    fetchMock.mockImplementation(async () => json({ error: { code: 'conflict', message: '도는 중' } }, 409))
    await expect(deleteJobAndUnusedUpload(createApi('c'), 'j_1', 'u_1')).rejects.toMatchObject({ code: 'conflict' })
    expect(requests()).toEqual(['DELETE /api/jobs/j_1'])
  })

  it('문서 지우기가 실패하면 알리고, 다시 부르면 이미 지운 작업은 넘어간다', async () => {
    const api = createApi('c')
    fetchMock.mockResolvedValueOnce(empty()).mockResolvedValueOnce(list()).mockRejectedValueOnce(new TypeError('x'))
    await expect(deleteJobAndUnusedUpload(api, 'j_1', 'u_1')).rejects.toMatchObject({ code: 'unreachable' })
    fetchMock.mockResolvedValueOnce(gone()).mockResolvedValueOnce(list()).mockResolvedValueOnce(empty())
    await deleteJobAndUnusedUpload(api, 'j_1', 'u_1')
    expect(requests().at(-1)).toBe('DELETE /api/uploads/u_1')
  })
})

describe('replaceUpload', () => {
  const uploaded = { upload_id: 'u_new', files: [{ name: 'b.pdf', pages: 2 }] }
  const requests = () => fetchMock.mock.calls.map(([url, init]) => `${init?.method ?? 'GET'} ${String(url)}`)
  const pdf = [new File(['x'], 'b.pdf')]

  it('새 업로드가 성공한 뒤에 이전 업로드를 지운다', async () => {
    fetchMock.mockResolvedValueOnce(json(uploaded)).mockResolvedValueOnce(new Response(null, { status: 204 }))
    expect(await replaceUpload(createApi('c'), pdf, 'u_old')).toEqual(uploaded)
    expect(requests()).toEqual(['POST /api/uploads', 'DELETE /api/uploads/u_old'])
  })

  it('이전 업로드가 없으면 지우지 않는다', async () => {
    fetchMock.mockResolvedValueOnce(json(uploaded))
    expect(await replaceUpload(createApi('c'), pdf, null)).toEqual(uploaded)
    expect(requests()).toEqual(['POST /api/uploads'])
  })

  it('이전 것 지우기가 404, 409, 연결 실패여도 새 업로드를 그대로 쓴다', async () => {
    const failures = [
      () => json({ error: { code: 'not_found', message: '없음' } }, 404),
      () => json({ error: { code: 'conflict', message: '쓰는 작업이 있음' } }, 409),
    ]
    for (const fail of failures) {
      fetchMock.mockResolvedValueOnce(json(uploaded)).mockResolvedValueOnce(fail())
      expect(await replaceUpload(createApi('c'), pdf, 'u_old')).toEqual(uploaded)
    }
    fetchMock.mockResolvedValueOnce(json(uploaded)).mockRejectedValueOnce(new TypeError('x'))
    expect(await replaceUpload(createApi('c'), pdf, 'u_old')).toEqual(uploaded)
  })

  it('업로드가 실패하면 알리고 이전 것은 남긴다', async () => {
    fetchMock.mockResolvedValueOnce(json({ error: { code: 'too_large', message: '너무 큼' } }, 413))
    await expect(replaceUpload(createApi('c'), pdf, 'u_old')).rejects.toMatchObject({ status: 413 })
    expect(requests()).toEqual(['POST /api/uploads'])
  })
})

describe('resumeJob', () => {
  const tooLow = (amount: string) =>
    json({ error: { code: 'estimate_changed', message: `추정 비용이 확인한 금액보다 커졌습니다(지금 $${amount}). 다시 확인해 주세요.` } }, 422)

  it('확인한 금액보다 크면 시작하지 않고 지금 금액을 돌려준다', async () => {
    fetchMock.mockResolvedValueOnce(tooLow('0.056683')).mockResolvedValueOnce(tooLow('6.8e-05'))
    expect(await resumeJob(createApi('c'), 'j_1', 0)).toBe(0.056683)
    expect(JSON.parse(String(call().init.body))).toEqual({ accepted_estimate_usd: 0 })
    expect(await resumeJob(createApi('c'), 'j_1', 0)).toBe(0.000068)
  })

  it('시작했으면 null이다', async () => {
    fetchMock.mockResolvedValue(json({ job_id: 'j_1', status: 'queued' }, 202))
    expect(await resumeJob(createApi('c'), 'j_1', 0.056683)).toBeNull()
  })

  it('다른 오류와 금액을 읽을 수 없는 422는 그대로 알린다', async () => {
    fetchMock.mockResolvedValueOnce(json({ error: { code: 'conflict', message: '$5' } }, 409))
    await expect(resumeJob(createApi('c'), 'j_1', 0)).rejects.toMatchObject({ code: 'conflict' })
    fetchMock.mockResolvedValueOnce(json({ error: { code: 'estimate_changed', message: '커졌습니다' } }, 422))
    await expect(resumeJob(createApi('c'), 'j_1', 0)).rejects.toMatchObject({ code: 'estimate_changed' })
  })
})

describe('mergeJob', () => {
  it('새 이벤트를 뒤에 붙이고 겹친 번호는 한 번만 둔다', () => {
    const merged = mergeJob(state('running', [1, 2], 2), state('finished', [2, 3], 3))
    expect(merged.events.map((e) => e.n)).toEqual([1, 2, 3])
    expect(merged.status).toBe('finished')
  })
})

describe('pollJob', () => {
  beforeEach(() => void vi.useFakeTimers())
  afterEach(() => void vi.useRealTimers())

  it('0에서 시작해 지난 next_after로 묻고, 끝나면 멈춘다', async () => {
    const job = vi
      .fn()
      .mockResolvedValueOnce(state('running', [1, 2], 2))
      .mockResolvedValueOnce(state('running', [], 2))
      .mockResolvedValueOnce(state('finished', [3], 3))
    const seen: number[][] = []
    const done = pollJob({ job }, 'j', new AbortController().signal, (s) => seen.push(s.events.map((e) => e.n)), vi.fn())
    await vi.advanceTimersByTimeAsync(POLL_MS - 1)
    expect(job).toHaveBeenCalledTimes(1) // 간격이 지나기 전에는 다시 묻지 않는다
    await vi.advanceTimersByTimeAsync(POLL_MS * 5)
    await done
    expect(job.mock.calls.map((c) => c[1])).toEqual([0, 2, 2])
    expect(seen).toEqual([[1, 2], [1, 2], [1, 2, 3]])
  })

  it('잠깐 닿지 못하면 알리고 같은 after로 다시 묻는다', async () => {
    const job = vi
      .fn()
      .mockResolvedValueOnce(state('running', [1], 1))
      .mockRejectedValueOnce(new ApiError(0, 'unreachable', ''))
      .mockResolvedValueOnce(state('stopped', [2], 2))
    const onError = vi.fn()
    const done = pollJob({ job }, 'j', new AbortController().signal, vi.fn(), onError)
    await vi.advanceTimersByTimeAsync(POLL_MS * 3)
    await done
    expect(onError.mock.calls.map((c) => c[1])).toEqual(['retry'])
    expect(job.mock.calls.map((c) => c[1])).toEqual([0, 1, 1])
  })

  it('연결 실패와 5xx가 섞여도 5번 이어지면 그만둔다', async () => {
    const job = vi.fn().mockRejectedValue(new ApiError(0, 'unreachable', ''))
    job.mockRejectedValueOnce(new ApiError(502, 'internal', ''))
    const onError = vi.fn()
    const done = pollJob({ job }, 'j', new AbortController().signal, vi.fn(), onError)
    await vi.advanceTimersByTimeAsync(POLL_MS * 20)
    await done
    expect(MAX_POLL_FAILURES).toBe(5)
    expect(job).toHaveBeenCalledTimes(5)
    expect(onError.mock.calls.map((c) => c[1])).toEqual(['retry', 'retry', 'retry', 'retry', 'lost'])
  })

  it('한 번 성공하면 실패 횟수를 처음부터 센다', async () => {
    const job = vi.fn()
    const fail = (times: number) => {
      for (let i = 0; i < times; i++) job.mockRejectedValueOnce(new ApiError(500, 'internal', ''))
    }
    fail(4)
    job.mockResolvedValueOnce(state('running', [1], 1))
    fail(4)
    job.mockResolvedValueOnce(state('finished', [2], 2))
    const onError = vi.fn()
    const done = pollJob({ job }, 'j', new AbortController().signal, vi.fn(), onError)
    await vi.advanceTimersByTimeAsync(POLL_MS * 20)
    await done
    expect(job).toHaveBeenCalledTimes(10)
    expect(onError.mock.calls.every((c) => c[1] === 'retry')).toBe(true)
  })

  it('없는 작업(404)이면 알리고 그만둔다', async () => {
    const job = vi.fn().mockRejectedValue(new ApiError(404, 'not_found', ''))
    const onError = vi.fn()
    await pollJob({ job }, 'j', new AbortController().signal, vi.fn(), onError)
    expect(job).toHaveBeenCalledTimes(1)
    expect(onError.mock.calls.map((c) => c[1])).toEqual(['stop'])
  })

  it('화면을 떠나면(abort) 더 묻지 않는다', async () => {
    const job = vi.fn().mockResolvedValue(state('running', [], 0))
    const leave = new AbortController()
    const done = pollJob({ job }, 'j', leave.signal, vi.fn(), vi.fn())
    await vi.advanceTimersByTimeAsync(10)
    leave.abort()
    await done
    await vi.advanceTimersByTimeAsync(POLL_MS * 3)
    expect(job).toHaveBeenCalledTimes(1)
  })
})
