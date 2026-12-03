# 의도: 페이지 단위 파서 라우터

작성: 2026-12-03

- **결과물:** 문서 한 페이지 → 파서 결정기 → 파서 → `.md`
- **목적:** 라우팅 효과 검증
- **성공:** r-1만 쓸 때보다 비용이 줄고 점수 하락은 작다(예: 2~3점. 정확한 선은 미확정)
- **파서:** Reducto r-1-mini(1,000페이지당 $1, ParseBench-2 종합 73.0), r-1($10, 86.7). LiteParse는 파서로 쓰지 않는다.
- **순서:** 파이프라인부터 만든다. 결정기는 규칙 먼저, Jev는 다음 단계다.
- **하지 않는 것:** 페이지 병렬처리(나중에), 첫 버전의 Jev, 청킹·임베딩·검색

점수와 가격은 2026-12-02에 공개 자료를 조사한 값이며 직접 측정하지 않았다. 출처: ParseBench 저장소의 [leaderboard-v2.csv](https://raw.githubusercontent.com/run-llama/ParseBench/refs/heads/main/leaderboard-v2.csv).
