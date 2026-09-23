# 내부 E5 점수 진화 계획

> 내부 AI 산출물의 의미·버전·검증 기준이다. 공개/BE 계약을 바꾸는 명세가 아니며,
> `coverageAdjustedE5` 구현 또는 런타임 기본 정책 변경을 승인하지 않는다.

## 목적과 범위

저장 근거 판독에서 다섯 축의 확인 범위를 숨기지 않고 보조 표시·조사 우선순위를
만들 수 있도록, E5 계열 점수의 의미를 분리한다. 대상 축은 `Pain`, `Attention`,
`Product`, `Technology`, `Commitment` 다섯 개다.

현재 구현은 엄격한 E5와 non-null 축 평균인 표시용 점수를 별도 산출한다.
이 문서는 그 위에 보수적인 근거-coverage 점수 `coverageAdjustedE5`를 **계획**으로
정의한다. 소스 코드, 기본 policy, SQL, BE 저장은 이 문서만으로 변경되지 않는다.

관련 실행·결과의 시간순 색인은
[`docs/research/e5-policy-all-seed-experiment-2026-09-22.md`](../research/e5-policy-all-seed-experiment-2026-09-22.md)를 따른다.

## 변경 불가 경계: 공개·PALGAM-BE 계약

PALGAM-BE 개발 팀이 소유한 현재 dev 스키마/API와 Flyway가 유일한 백엔드 계약이다.
PALGAM-AI는 다음을 임의로 바꾸지 않는다.

- BE enum, `null` 허용 여부, 필드 이름·형식·의미, 기존 E5/Overall의 의미
- persistence payload, canonical ranking, `currentOverall`, `overall_goal_met`의 계산·정렬 규칙
- DDL, migration, DB 직접 실행 또는 production DB 데이터

AI는 판독 알고리즘·policy·프롬프트 및 버전이 있는 결과 payload를 변경할 수 있다.
다만 BE가 소비하는 필드로 승격하기 전에는 아래 확인이 필요하다.

1. BE dev API/schema를 **읽기 전용**으로 확인해 현 enum, nullable, field semantics와
   응답/저장 payload를 기록한다. 이 저장소에서 DB에 쓰거나 DDL을 실행하지 않는다.
2. 그 API에 `status`, `assessedAxes`, `coverage`, `missingAxes`, strict/observed/coverage-adjusted
   점수 variant를 명시적으로 보낼 필드가 없으면, 임시 필드 재사용·문자열 인코딩·null 의미
   변경을 하지 않는다.
3. 필요한 필드와 소비 규칙은 BE 소유자의 명시적 contract 결정 뒤에만 추가한다. BE migration과
   API 변경은 PALGAM-BE가 수행하며, AI 변경은 그 계약 버전을 입력으로 검증한다.

## 점수 의미와 상태

축 점수는 검증된 판독에서만 오며, 누락·수집 실패·거절·반증만 존재는 0점으로 바꾸지 않고
`null`을 유지한다. `n`은 non-null 축 수, `coverage = n / 5`다.

| 이름 | 산식 | 유효 범위와 의미 |
|---|---|---|
| `strictE5` | `mean(다섯 축)` | `n = 5`일 때만 값, 그 외 `null`. 확인된 E5의 유일한 의미다. |
| `observedE5` / 현재 최종 표시 점수 | `mean(non-null 축)` | `n = 1..5`일 때 값, `n = 0`이면 `null`. 관측된 축만의 평균이며 누락 축을 추정하지 않는다. |
| 계획 `coverageAdjustedE5` | `sum(non-null 축 점수) / 5 = observedE5 × coverage` | `n = 1..5`일 때 값, `n = 0`이면 `null`. 누락 축을 0으로 대입한 것과 수학적으로 동치인 **보수적 근거-coverage 점수**다. 확인된 E5로 부르거나 표시하지 않는다. |

상태는 모든 점수 variant와 함께 운반한다.

| 상태 | 조건 | 표시/해석 |
|---|---|---|
| `CONFIRMED` | `n = 5` | `strictE5 = observedE5 = coverageAdjustedE5`; 확인된 E5다. |
| `UNCONFIRMED` | `n = 1..4` | `strictE5 = null`; observed와 coverage-adjusted는 보조 값일 뿐이다. |
| `UNASSESSED` | `n = 0` | 세 점수 모두 `null`; 축을 0으로 만들지 않는다. |

모든 표시·정렬 후보 payload는 `assessedAxes`, `totalAxes: 5`, `coverage`, `missingAxes`,
`status`, 각 formula와 `formulaVersion`을 반드시 함께 가진다.

## 36시드 attention-signal-v2 예시

2026-09-22 전체 36시드 immutable replay의 축 점수를 사용한 예시다. 반올림은 최종
표시 단계에서 소수 둘째 자리로 한다.

| 후보 | 확인 축 | observedE5 | coverageAdjustedE5 (계획) | strictE5 | 상태 |
|---|---:|---:|---:|---:|---|
| Dyson 360 Vis Nav | 5/5 | 58.75 | 58.75 | 58.75 | `CONFIRMED` |
| Apple TV | 4/5 | 96.35 | 77.08 | null | `UNCONFIRMED` |
| Roborock Saros 10R | 3/5 | 69.45 | 41.67 | null | `UNCONFIRMED` |
| Apple Vision Air | 1/5 | 16.67 | 3.33 | null | `UNCONFIRMED` |
| Amazon Echo Show 8 | 0/5 | null | null | null | `UNASSESSED` |

따라서 Apple TV의 높은 observed 평균은 네 축에만 근거가 있다는 사실과 함께 보이고,
coverage-adjusted 값은 이를 확인된 77.08 E5로 주장하지 않는다.

## 승인 전 제안된 사용 범위

- `coverageAdjustedE5`는 화면의 보조 표시 또는 내부의 보수적 2차 정렬에만 쓴다.
- 잠정 순위 후보의 최소 요건은 `assessedAxes >= 3`이며, 같은 화면/결과에 coverage와 누락 축을
  항상 표시한다. 이는 canonical ranking 승격 요건이 아니다.
- `strictE5`, `currentOverall`, BE persistence, canonical ranking, SQL 및 런타임 기본 policy는
  별도 승인 전까지 변하지 않는다.
- 기본 policy는 계속 `strict-v2`다. `attention-signal-v2`는 precision fixture에서 동률 정책 중
  더 좁은 의미 변화를 가진 다음 기본값 **후보**일 뿐이다.

## 구현 상태

`coverageAdjustedE5`는 2026-09-22 기준 AI 보고서에 **추가 필드로 구현됐다**.

- 보고서 필드: `coverage_adjusted_customer_evidence_score`
- formula version: `detail-e5-coverage-adjusted-v1`
- `customer_evidence_score`(strict), `provisional_customer_evidence_score`,
  `final_customer_evidence_score`의 의미와 값은 바뀌지 않았다.
- `currentOverall`, BE persistence, canonical ranking, SQL, 런타임 기본 policy는 그대로다.
- 정책 비교에는 `candidate_coverage_adjusted_e5_values`와 `measured_axis_total`이 함께 기록된다.

## 버전·이행 원칙

1. 현재 엄격 점수는 `detail-e5-mean-v1`, 현재 non-null 표시 평균은
   `detail-e5-non-null-mean-v2`, coverage 가중 보조 점수는 `detail-e5-coverage-adjusted-v1`이다.
2. 계획 점수가 구현되면 새 formula/version과 별도 필드로 append한다. 기존 strict 필드를
   덮어쓰거나 `final`이라는 이름으로 coverage-adjusted 값을 대체하지 않는다.
3. 정책·프롬프트·축 의미·formula가 바뀌면 새 `run-version`과 append-only output namespace를
   사용한다. source run, immutable proposal, 기존 체크포인트와 보고서는 수정하지 않는다.
4. 이전 결과를 비교할 때는 candidate manifest hash, source/output path, proposal SHA-256,
   policy, formula version을 같이 보존한다.

## 구현 승인 시 검증 기준

- 단위 테스트: 5/5, 4/5, 3/5, 1/5, 0/5에 대해 각 산식·상태·`missingAxes`·반올림을 검증한다.
  0/5은 어떤 점수도 0이 아닌 `null`이어야 한다.
- 불변성 테스트: strictE5와 현 `currentOverall` 입력은 새 variant가 있어도 변하지 않는다.
- 회귀 테스트: 36시드 고정 artifact에서 위 예시와 모든 `assessedAxes`/coverage가 재현된다.
- policy 테스트: `tests/fixtures/e5_policy_precision_cases.json`과
  `tests/test_stored_evidence_adjudication.py`가 precision, recall, hard guard를 네트워크 없이
  계속 검증한다.
- 계약 테스트: BE 읽기 전용 확인 결과의 nullable/enum/field meaning과 버전 payload 매핑을
  명시적으로 검증한다. 계약 결정 전에는 BE write test나 migration을 추가하지 않는다.
- 문서 검증: 사용자에게 노출되는 의미·순위·저장 계약이 바뀌면 이 문서, pipeline spec,
  BE contract 문서를 같은 변경에 갱신한다.

## 완료 조건

이 계획의 완료는 구현이 아니라 명시적 승인이다. 구현 변경은 위 BE contract 결정,
보조 표시/2차 정렬의 소비자, 고정 artifact 회귀 결과, 무네트워크 테스트를 갖춘 별도 변경으로
제출한다.
