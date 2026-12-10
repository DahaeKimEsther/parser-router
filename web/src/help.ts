// 요약 화면 정보 항목 옆 (?)에 보일 설명. 개발을 모르는 사람도 읽을 수 있게 쓴다.
// 값의 뜻은 docs/output-format.md의 summary.json 설명을 따른다.

export const RUN_INFO_HELP = {
  dataset: '평가에 쓴 문서 모음입니다. 괄호 안은 프로그램 안에서 쓰는 이름입니다.',
  pages: '이 실행에 넣은 쪽수입니다. 괄호 안은 점수가 나온 쪽수이고, 아래 전략별 비용과 정답률은 이 쪽들로만 계산합니다.',
  source:
    '원본 데이터를 받은 곳 · 그중 사용한 부분(test 등) · 받은 시점의 버전입니다. @ 뒤의 글자는 버전(커밋)을 가리키는 짧은 표시입니다.',
  groundTruth: '채점 기준이 되는 정답을 어떻게 만들었는지 적은 메모입니다. 데이터셋마다 만든 방식이 다릅니다.',
  pagesList:
    '어떤 쪽을 돌렸는지 적어 둔 파일입니다. sha256은 파일의 지문 같은 값이라, 목록이 조금이라도 바뀌면 값이 달라집니다.',
  run: '이 결과 묶음의 이름과 결과 파일을 만든 시각입니다.',
} as const

/**
 * 설명 상자가 화면 밖으로 나가지 않도록 가로로 옮길 거리(px)를 구한다.
 * left, width는 옮기기 전 상자의 화면 기준 위치와 너비, viewport는 화면 너비.
 */
export function clampShift(left: number, width: number, viewport: number, margin = 8): number {
  const right = left + width
  if (width > viewport - margin * 2) return margin - left
  if (right > viewport - margin) return viewport - margin - right
  if (left < margin) return margin - left
  return 0
}
