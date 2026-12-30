import { type ReactNode, useEffect, useState } from 'react'

const isPdf = (file: File) => file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')

/** PDF를 끌어다 놓거나 눌러서 고르는 상자. 파일이 올라가 있으면 그 파일의 카드가 되고, remove는 카드 오른쪽 위에 둔다. */
export function DropZone({
  busy,
  disabled,
  file,
  remove,
  onFiles,
}: {
  busy: boolean
  disabled: boolean
  file?: { name: string; pages: number }
  remove?: ReactNode
  onFiles: (files: File[]) => void
}) {
  const [over, setOver] = useState(false)
  const [rejected, setRejected] = useState<string | null>(null)

  // 상자를 조금 벗어나 놓으면 브라우저가 PDF를 열어 입력이 사라지므로 막는다.
  useEffect(() => {
    const block = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes('Files')) e.preventDefault()
    }
    window.addEventListener('dragover', block)
    window.addEventListener('drop', block)
    return () => {
      window.removeEventListener('dragover', block)
      window.removeEventListener('drop', block)
    }
  }, [])

  const take = (files: File[]) => {
    if (disabled || !files.length) return
    const problem = files.length > 1 ? '파일은 하나만 올릴 수 있습니다.' : !isPdf(files[0]) ? 'PDF 파일만 올릴 수 있습니다.' : null
    setRejected(problem)
    if (!problem) onFiles(files)
  }

  return (
    <>
      {/* 지우기 단추는 label 밖에 둔다. 안에 두면 누를 때 파일 고르기 창도 열린다. */}
      <div className="rule-drop-wrap">
        <label
          className={`rule-drop${file ? ' done' : ''}${over ? ' over' : ''}${disabled ? ' disabled' : ''}`}
          onDragOver={(e) => {
            e.preventDefault()
            setOver(!disabled)
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false)
          }}
          onDrop={(e) => {
            e.preventDefault()
            setOver(false)
            take([...e.dataTransfer.files])
          }}
        >
          <input
            type="file"
            aria-label="샘플 PDF"
            accept="application/pdf,.pdf"
            disabled={disabled}
            onChange={(e) => {
              take([...(e.target.files ?? [])])
              e.target.value = '' // 같은 파일을 다시 골라도 동작하게 한다
            }}
          />
          {file && !busy ? (
            <>
              <strong>✅ {file.name}</strong>
              <span className="rule-done">업로드 완료 · {file.pages}페이지</span>
              {/* 카드 전체가 label이라 누르면 파일 고르기 창이 열린다. */}
            <span className="rule-replace">
              <span className="rule-btn">파일 교체</span>
              <span className="note">또는 파일을 드래그하여 넣기</span>
            </span>
            </>
          ) : (
            <>
              <strong>{busy ? '올리는 중…' : 'PDF 파일을 여기로 끌어다 놓으세요'}</strong>
              <span className="note">또는 눌러서 파일 고르기 (1개만 가능)</span>
            </>
          )}
        </label>
        {file && <div className="rule-drop-remove">{remove}</div>}
      </div>
      {rejected && <p className="error" role="alert">{rejected}</p>}
    </>
  )
}
