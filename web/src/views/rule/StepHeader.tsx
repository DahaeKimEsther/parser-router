import { DOCS_HREF } from '../../route'

const STEPS = ['① 입력', '② 진행', '③ 결과']

/** 문서 하나의 화면 위: 내 문서로 돌아가는 링크와 지금 단계(1~3). step이 없으면 링크만 보인다. */
export function StepHeader({ step }: { step?: 1 | 2 | 3 }) {
  return (
    <>
      <p>
        <a href={DOCS_HREF}>← 내 문서</a>
      </p>
      {step && (
        <ol className="rule-steps" aria-label="단계">
          {STEPS.map((label, i) => (
            <li key={label} className={i + 1 === step ? 'now' : undefined} aria-current={i + 1 === step ? 'step' : undefined}>
              {label}
            </li>
          ))}
        </ol>
      )}
    </>
  )
}
