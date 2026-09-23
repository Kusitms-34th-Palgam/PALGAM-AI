# 001. 근거 역할을 분리한 분석 점수와 준비도

- **상태**: 승인
- **날짜**: 2026-09-13
- **관련**: `docs/specs/evidence-analysis-pipeline.md`, #9

## 배경

기존 실험에서 5축을 바로 0~100으로 환산하면, 결측 처리와 같은 출처의
Product·Commitment 중복이 순위를 좌우했다. 검색 결과와 제조사 페이지를
제3자 원문과 같은 독립 근거로 계상하면 근거 강도가 과대평가됐다. Attention은
단일 스냅샷만 있어 성장률을 만들 수 없었다.

## 결정

- 다섯 축을 각각 판정한다. 조사 우선순위 `overall`은 Pain 40% / Attention 20% /
  Product 15% / Technology 15% / Commitment 10%를 사용하되, Pain을 필수 게이트로
  하고 측정된 축만 재정규화한다. 산출값에는 측정 가중치 합 `coverage`를 반드시
  붙인다.
- 미측정 축은 0점으로 대체하지 않는다. Pain이 미측정이면 `overall`은 NULL이며,
  다른 축이 미측정이면 `coverage < 1.00`인 조사 우선순위로만 해석한다.
- Technology는 `PASS` / `HOLD` / `BLOCKED` 게이트를 유지한다. `BLOCKED`는 종합
  점수를 차단하고, 나머지 Technology 축 점수는 종합점수에 반영한다.
- Attention의 단일 관측은 성장률이 아니라 `SNAPSHOT_ONLY`지만, 검증된 현재 반응은
  Attention 축 점수에 반영한다.
- `discovery`, `interested`, `third_party` 출처 역할을 분리한다.
- 탐색 우선순위용 `overall`과 직접 원문 근거가 준비된 결과의 `direct_overall`을
  분리하고, `DIRECT_READY` / `PROVISIONAL` / `INSUFFICIENT` 준비도를 함께 기록한다.

## 검토한 대안

| 대안 | 장점 | 단점 | 선택하지 않은 이유 |
|---|---|---|---|
| Demand + Market 두 축 점수 | 수요·시장 구분이 단순 | Attention·Technology가 정렬에서 사라짐 | 파생 요약으로만 남기고 우선순위 산식에는 쓰지 않음 |
| 검색 결과를 독립 근거로 포함 | 초기 커버리지가 높음 | 발견 문서가 원문을 과대 대표 | 직접 근거와 탐색 신호를 혼동함 |
| Attention을 즉시 점수화 | 최신성 표현이 쉬움 | 단일 관측으로 성장률을 주장 | 측정되지 않은 변화를 숫자로 만듦 |

## 트레이드오프

직접 운영 점수 대상은 줄고, 많은 후보가 `PROVISIONAL` 또는 `INSUFFICIENT`로
남는다. 이는 데이터 부족을 숨기는 대신, 운영 결과가 탐색 가설보다 강한 사실처럼
보이는 위험을 줄인다.

## 되돌리는 비용

점수 축·가중치·출처 역할을 바꾸면 고정 평가 데이터의 결과, 분석 버전, 화면의
준비도 설명을 함께 재검증해야 한다. 특히 기존 `direct_overall`과 새 산식을 같은
순위로 비교해서는 안 된다.
