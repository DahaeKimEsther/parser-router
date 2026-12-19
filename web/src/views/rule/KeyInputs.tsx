import type { ParserList } from '../../api'
import type { DraftProps } from './RuleApp'

/**
 * API 키 입력칸. 값은 메모리(draft)에만 둔다.
 * type=password면 브라우저가 비밀번호로 저장하겠다고 물을 수 있어, 글자만 가린 일반 칸을 쓴다(맞춤법 검사도 끈다).
 */
export function KeyInputs({ list, required, draft, setDraft }: { list: ParserList; required: string[] } & DraftProps) {
  const fields = [...required.map((name) => ({ name, optional: false })), { name: list.anthropic_key_name, optional: true }]
  return (
    <div className="rule-fields">
      {fields.map(({ name, optional }) => (
        <label key={name}>
          <span>
            {name}
            {optional && ' (선택)'}
          </span>
          <input
            type="text"
            className="secret"
            autoComplete="off"
            spellCheck={false}
            value={draft.keys[name] ?? ''}
            onChange={(e) => {
              const value = e.target.value
              setDraft((d) => ({ ...d, keys: { ...d.keys, [name]: value } }))
            }}
          />
        </label>
      ))}
      <p className="note">
        키는 이 화면과 서버의 메모리에만 있고 저장하지 않습니다. 새로고침하면 다시 넣어야 합니다. {list.anthropic_key_name}는 새 질문을 만들 때
        씁니다. 비워 두면 기본 질문만으로 찾고, 새 질문이 필요해지면 거기서 끝납니다.
      </p>
    </div>
  )
}
