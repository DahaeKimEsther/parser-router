import type { ParserList } from '../../api'

/** 서버가 모의 실행(engine: mock)일 때만 보이는 띠. 미리 정한 값을 실제 결과로 오해하지 않게 닫기 버튼 없이 늘 보여 준다. */
export function MockRunNotice({ engine }: { engine: ParserList['engine'] }) {
  if (engine !== 'mock') return null
  return (
    <p className="rule-mock" role="note">
      모의 실행 결과입니다. 파서 글, 영역 상자, 비용은 미리 정한 값이고 실제 파서를 부르지 않았습니다.
    </p>
  )
}
