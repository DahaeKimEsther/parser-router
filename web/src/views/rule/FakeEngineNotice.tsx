import type { ParserList } from '../../api'

/** 서버가 가짜 엔진일 때만 보이는 띠. 시험용 값을 진짜 결과로 오해하지 않게 닫기 버튼 없이 늘 보여 준다. */
export function FakeEngineNotice({ engine }: { engine: ParserList['engine'] }) {
  if (engine !== 'fake') return null
  return (
    <p className="rule-fake" role="note">
      시험용 가짜 결과입니다. 파서 글, 영역 상자, 비용은 미리 정한 값이고 실제 파서를 부르지 않았습니다.
    </p>
  )
}
