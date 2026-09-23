# 시장 근거 수집·잠정 점수화

> 기능 수준 Source of Truth. 외부 시장 근거를 수집하고 시드별 절대 시장성 M을 계산하는
> 규칙을 정의한다. 이 명세는 사람의 사전 승인을 실행 게이트로 두지 않는다.

## 목적과 범위

현재 프론티어에서 식별된 모든 제품·모델 시드를 대상으로 시장 taxonomy를 정하고,
공개 원문에서 시장 규모·최근 성장·전망 성장을 수집한다. 시드 수를 14개로 고정하지 않는다.

시장성 M은 고객 근거 E5 및 LG 기회도 O와 독립된 잠정 평가다. 제품 자체의 판매량,
수요, 사업 성공을 직접 증명하지 않으며 운영 `block_analysis.overall_score`를 바꾸지
않는다.

## 자동 실행 규칙

- 실행 전 사람의 taxonomy·출처·점수 승인은 필요하지 않다.
- 일반 웹 원문은 `insane-search` 엔진의 검증된 수집 경로로만 가져온다. 검색 결과
  발췌는 발견용이며 시장 수치 근거가 아니다.
- 수집기는 후보명보다 후보의 제품 taxonomy와 지역을 우선해 질의한다. 자동 분류가
  직접 시장을 확정하지 못하면 `adjacent` 또는 `unresolved`로 남긴다.
- 아니라 관심도이며, 이미 고객 근거의 관심 신호 축이 맡는다. 같은 이유로 이 저장소는
  뉴스 활동량을 시장·기능 공백의 대리값으로 쓰는 방식을 폐기했다.
- 제품명 언급량은 시장성 입력이 아니다. 모델명을 언급하는 문서 수는 시장 규모가 아니라
  관심도이며, 이미 고객 근거의 관심 신호 축이 맡는다. 같은 이유로 이 저장소는 뉴스
  활동량을 시장·기능 공백의 대리값으로 쓰는 방식을 폐기했다.
- 출처의 발행처, URL, 수집시각, 정확 인용, 지역, 통화, 기준연도, 실적/전망 구분,
  시장 정의와 수집 상태를 원문과 함께 보존한다.
- A(공공 통계·공시·협회 원자료)와 B(정의·지역·연도가 공개된 리서치 요약) 출처는
  자동 잠정 점수 입력이 될 수 있다. C(2차 재게시·정의 불명 자료)는 탐색 문맥으로만
  보존하며 점수에 넣지 않는다.
- 사람의 사후 검토는 `reviewed` 라벨을 추가할 수 있지만, `provisional_automated`
  계산·표시·재실행을 막지 않는다.

## 시장 정의와 상태

각 시드는 다음 상태 중 하나를 가진다.

| 상태 | 의미 | M 입력 |
|---|---|---|
| `direct` | 제품군과 시장 정의가 일치 | 가능 |
| `adjacent` | 더 넓은 상위 제품군 시장 | 가능, 화면에 인접 시장 표기 |
| `unresolved` | 자동 분류·원문으로 시장 정의를 확인하지 못함 | null |
| `partial` | 시장은 확인했지만 필수 차원 또는 시계열 일부가 없음 | 확인된 값만 보존, M null |
| `failed` | 모든 엔진 경로를 시도했지만 수집하지 못함 | null |

`adjacent` 값은 직접 TAM이나 제품 판매 예측으로 표현하지 않는다. `unresolved`,
`partial`, `failed`는 0점이 아니며 결측 사유를 보존한다.

## 데이터 계약

### E/M/O 원장 발행

E/M/O 원장은 하드코드된 과거 산출물 경로를 읽지 않는다. 입력 manifest는 소비하는 각 JSON
경로와 SHA-256을 명시하며, 모든 해시를 검증한 뒤에만 새 출력 디렉터리에 원장·요약·입력
메타데이터를 원자적으로 발행한다. 출력 디렉터리는 반드시 없어야 하므로 이전 원장을
덮어쓰지 않는다.
동일 후보의 최신 E5 산출물에 strict E5가 null이면 과거 비교 상세의 E5로 메우지 않는다.
`current_overall`은 strict E5와 현재 버전 M·O가 모두 있을 때만 계산하며, 누락 축을
제외한 관측 E5 평균으로 계산한 값은 별도 `reference_overall`로만 표시한다. 검토 결과가
`UNKNOWN`이거나 M의 필수 차원이 결측이면 이전 숫자를 유지하지 않고 null로 덮는다.

발행 메타데이터는 manifest 해시와 실제 소비한 경로·해시를 기록한다. `data_integrity_passed`는
입력 계약 검증 및 원장 생성 성공을 뜻하고, `overall_goal_met`는 새 `current_overall > 1`이
하나 이상일 때만 참이다. `UNASSESSED`, `UNKNOWN`, null은 대치하지 않으며 무결성 통과와
overall 목표 미달을 별도로 보존한다.

시장 관측은 최소 다음 필드를 가진다.

```text
candidate_id, formula_version, market_taxonomy, mapping_level,
geography, currency, base_year,
market_size, previous_market_size, previous_year,
forecast_cagr, historical_cagr,
source_tier, source_url, publisher, retrieved_at,
definition_quote, value_quote, collection_status, review_status, limitations
```

`review_status`는 `provisional_automated` 또는 `reviewed`다. `reviewed`가 아니어도
유효한 A/B 자동 관측은 점수화할 수 있다. 서로 다른 지역·통화·기준연도·시장 정의는
각 시드의 원문 메타데이터로 보존하며, 서로 비교하거나 환산하지 않는다.

## 점수화

M은 다른 시드와 비교하지 않는 제품·모델별 절대 점수다. B 등급 이상의 시장 관측이
시장 규모·최근 성장·전망 성장을 모두 갖출 때, 아래 고정 루브릭으로 계산한다.

```text
M = 0.50 × market_size_score
  + 0.25 × recent_growth_score
  + 0.25 × forecast_growth_score
```

| 구성요소 | 절대 루브릭 |
|---|---|
| `market_size_score` | USD billion 기준 `>=100:100`, `>=25:80`, `>=10:65`, `>=5:50`, `>=1:35`, `<1:20` |
| `recent_growth_score` | 동일 시장 정의의 실적 두 점으로 계산한 연환산 성장률 기준 `>=20%:100`, `>=12%:80`, `>=8%:65`, `>=4%:45`, `>0%:25`, `<=0%:0` |
| `forecast_growth_score` | 출처가 제시한 전망 CAGR에 같은 성장 루브릭을 적용 |

- 최근 성장은 동일 정의의 `previous_market_size`와 `market_size`가 모두 있을 때만 계산한다.
- 실적 연도 두 점이어야 한다. 발행일이 현재 연도라고 해도 `projected`, `forecast`,
  `expected to grow from`으로 표현된 수치는 실적이 아니다. 미래 전망치를 최근 성장의
  끝점이나 시작점으로 쓰지 않는다. 같은 출처의 실제 과거 규모 두 점이 없으면 최근
  성장점 및 M은 null이다.
- 역사 CAGR은 세 개 이상 연도의 동일 범위 실적이 있을 때만 계산하며, 전망 CAGR으로 대치하지 않는다.
- 세 구성요소 중 하나라도 없으면 M은 `null`이고 `partial` 사유를 보존한다. 값 50이나
  집단 평균으로 대치하지 않는다.
- 가중치 0.50/0.25/0.25는 `docs/research/scoring-method-bakeoff-2026-09-18/findings.md`의
  운영 기본안 배분을 따른다. 규모는 한 점 관측으로 정해지지만 성장은 실적·전망 두 점에
  의존하므로 규모에 더 큰 고정 가중치를 둔다.
- 이 루브릭의 임계값·가중치가 바뀌면 새 `formula_version`으로만 재계산한다. 다른 시드의
  추가·삭제는 기존 시드 M을 바꾸지 않는다.

## 실패와 재개

각 URL은 `collected`, `partial`, `empty`, `rate_limited`, `auth_required`,
`access_blocked`, `failed` 중 하나로 기록한다. 한 URL의 실패는 다른 출처와 다른
시드의 수집을 중단하지 않는다. `rate_limited`는 종단 실패가 아니므로 백오프 후
재시도하거나 다른 엔진 경로를 사용한다. 저장된 원문과 이전 실행 결과는 덮어쓰지
않으며, 체크포인트에서 재개한다.

## 완료 조건

- [ ] 모든 식별 제품·모델 입력에서 시드별 절대 M 또는 결측 상태가 결정된다.
- [ ] 사람 승인 없이 fixture에서 taxonomy 상태, 고정 루브릭, 결측 상태 및 M이
      결정론적으로 재현된다.
- [ ] A/B 수치에는 정의·값·출처 인용과 지역·통화·연도가 보존된다.
- [ ] 직접·인접·미해결 시장과 수집 실패가 0으로 바뀌지 않는다.
- [ ] 다른 시드의 추가·삭제나 같은 카테고리 시장 원문 공유가 한 시드의 M을 바꾸거나
      자동으로 50점 동률을 만들지 않는다.
- [ ] 실제 URL 수집과 외부 호출 없는 fixture CI를 분리한다.
