import { createReadStream, statSync } from 'node:fs'
import { extname, resolve, sep } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

// 파이프라인 결과 폴더. 화면은 이 폴더의 파일만 읽는다 (docs/output-format.md).
const EVAL_DIR = resolve(import.meta.dirname, '../data/output/eval')

const CONTENT_TYPES: Record<string, string> = {
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
}

/** 개발 서버에서 data/output/eval/을 /eval/ 주소로 읽기 전용 서빙한다. */
function serveEvalDir(): Plugin {
  return {
    name: 'serve-eval-dir',
    configureServer(server) {
      server.middlewares.use('/eval', (req, res, next) => {
        if (req.method !== 'GET' && req.method !== 'HEAD') return next()
        const path = decodeURIComponent((req.url ?? '/').split('?')[0])
        const file = resolve(EVAL_DIR, `.${path}`)
        const type = CONTENT_TYPES[extname(file)]
        // 폴더 밖으로 나가는 경로와 약속에 없는 파일 종류는 내보내지 않는다.
        if (!file.startsWith(EVAL_DIR + sep) || !type) {
          res.statusCode = 404
          return res.end()
        }
        try {
          if (!statSync(file).isFile()) throw new Error('not a file')
        } catch {
          res.statusCode = 404
          return res.end()
        }
        res.setHeader('Content-Type', type)
        res.setHeader('Cache-Control', 'no-cache')
        if (req.method === 'HEAD') return res.end()
        createReadStream(file).pipe(res)
      })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), serveEvalDir()],
  // 규칙 찾기 서버(docs/server.md, 기본 포트 8000). 개발 서버에서만 쓴다.
  // 모의 서버(scripts/dev-mock.sh)는 API_PROXY_TARGET=http://127.0.0.1:8001로 다른 서버를 가리킨다.
  server: { proxy: { '/api': process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000' } },
})
