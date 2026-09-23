# LG·경쟁 공개근거와 기회도

> 기능 수준 Source of Truth. 제품 상세의 LG 기회도 입력을 공개 원문으로 보존하고,
> 수집 실패·미발견·내부 판단 보류를 점수로 위장하지 않는 계약이다.

## 범위와 경계

- 대상은 #31·#32에 저장된 식별 제품·모델 시드와 비교 세트 시드의 합집합이다. 각 시드는
  `IN_SCOPE`, `OUT_OF_SCOPE`, `INVALID_IDENTITY` 중 하나의 scope 상태를 먼저 가진다.
- `OUT_OF_SCOPE`(LG 공개 사업 영역 밖), `INVALID_IDENTITY`(공식 원문으로 제품·모델 식별
  불성립), `NOT_COMPARABLE`(제품·모델 기능 비교 불성립)는 누락이 아니다. 공개 O·공백을 null로
  보존하고 제외 사유를 남긴다.
- `IN_SCOPE` 대상은 LG 공식 제품·기술 원문과 고정 경쟁 비교군의 공개 관측을 수집한다.
- 일반 웹 원문 수집은 `insane-search` 엔진만 사용한다. 검색 발췌와 판매처는 근거가 아니다.
- 경쟁 포지셔닝 X/Y는 별도 상대 좌표다. 제품 Overall(E·M·O)이나 LG 기회도 점수에
  합산하지 않는다.
- 고객·채널 적합성, 원가, 개발 기간, 전략 우선순위는 공개 원문으로 확정하지 않는다.
  값이 없으면 `HOLD`와 `internalChecks`로 남긴다.

## 내부 확인 항목 계약

`internalChecks`는 화면 문구 배열이 아니라 백엔드 enum 기반 객체 배열이다.

```json
[
  {"type": "TARGET_CUSTOMER", "status": "HOLD", "note": null},
  {"type": "SAFETY", "status": "HOLD", "note": "로봇팔 안전성"}
]
```

| 필드 | 타입 | 의미 |
|---|---|---|
| `type` | `InternalCheckType` enum | 확인 대상의 정규화된 분류 |
| `status` | `InternalCheckStatus` enum | `HOLD`, `CONFIRMED`, `NOT_APPLICABLE` |
| `note` | nullable string | 후보 특화 확인사항. 표준 항목이면 null |

`InternalCheckType`은 `TARGET_CUSTOMER`, `SALES_CHANNEL`, `COST_STRUCTURE`,
`DEVELOPMENT_EFFORT`, `STRATEGIC_PRIORITY`, `TECHNICAL_FEASIBILITY`,
`REGULATORY_COMPLIANCE`, `PRODUCT_COMPATIBILITY`, `SAFETY`, `CUSTOMER_VALUE`,
`PARTNERSHIP_MODEL`, `OTHER`를 사용한다. 새 분류가 필요하면 문자열을 추가하지 않고
enum을 확장한다.

## 공개 근거 계약

각 LG 또는 경쟁 관측은 다음을 보존한다.

```text
candidate_id, capability_taxonomy, company_key, name, status,
capability_match, url, retrieved_at, document_sha256, review_version, quote, source_role
```

`capability_match`는 원문 수집 성공 여부가 아니라, 검토한 원문이 해당 capability를
직접 뒷받침하는지를 나타내는 boolean이다. `CONFIRMED` 관측에는 반드시 있고,
`UNKNOWN` 관측에는 없다. 따라서 LG 공식 카탈로그 범위 검토가 완료됐지만 동일 기능이
없는 경우는 `CONFIRMED` + `capability_match=false`로 남긴다.
상위 카테고리 일치만으로 `capability_match=true`를 만들지 않는다. 예를 들어
TV 내장 스트리밍 OS의 존재는 별도 스트리밍 셋톱박스 기능의 직접 일치가 아니다.
이 범위 비교가 미완결이면 `UNKNOWN/null`을 유지한다. 제조사 공식 원문의
비일치 판정도 검토 범위를 명시해야 하며, 단일 제품 페이지에 특정 기능이 없다는
사실만으로 브랜드 전체에 기능이 없다고 확정하지 않는다.

수집 실패·접근 차단 관측은 `UNKNOWN`으로 남기며, 원문을 받지 못했으면
`document_sha256`은 null일 수 있다. 이 예외는 `UNKNOWN`에만 허용되고,
`CONFIRMED` 관측은 해시를 포함한 원문 provenance가 필수다.

`relatedProducts`, `relatedTechnologies`는 사용자 응답에서도 최소 `name`, `status`,
`url` 객체를 유지하며, 내부 산출물은 수집 시각·해시·검토 버전·정확 인용을 추가로
보존한다. DB 적재 과정에서 이 필드를 누락하지 않는다.

공개 O 산출물은 `publicOpportunityFormulaVersion`을 함께 보존한다. 현재 값은
`competitor-capability-coverage-v2`이며, 이전 70:30 가중 결과와 같은 Overall에 섞지 않는다.

## 수집·검토 경로

`scripts/collect_lg_opportunity_evidence.py`는 후보·capability·고정 회사·공식 URL을
담은 plan을 받아 `insane-search` 경로로 각 원문을 체크포인트화한다. 체크포인트는
URL·수집 시각·문서 해시·수집 상태·검토 버전을 남기되, 페이지 수집만으로 기능 일치를
추정하지 않는다. 수집 원문은 Git 제외 체크포인트에 함께 보존한다. 이후 검토 단계가
`CONFIRMED`/`UNKNOWN`과 `capability_match`를 추가한 관측을 만들고, 조립기는 그 관측만
읽는다. 외부 페이지 호출은 CI fixture와 분리한다.

`scripts/build_lg_opportunity_review.py`는 체크포인트와 명시적 검토 verdict를 결합한다.
검토자는 수집 실패 페이지를 `CONFIRMED`로 바꿀 수 없고, 고정 비교군·LG 관측이 모두
없으면 조립 결과는 자동으로 `UNKNOWN/null`이다.

## 상태

| 상태 | 의미 | fit/gap 입력 |
|---|---|---|
| `CONFIRMED` | 공식 LG 또는 검증된 경쟁 원문이 capability를 직접 뒷받침 | 해당 입력만 가능 |
| `PROVISIONAL_GAP` | 고정 비교군 전체와 LG 동일기능을 조사했고 경쟁 기능은 있으나 LG 동일기능은 확인되지 않음 | `competitorGap=100` 가능, 잠정 표기 필수 |
| `UNKNOWN` | URL 수집 실패, 비교군 미완결 또는 공식 원문이 기능을 직접 확인하지 못함 | null |
| `HOLD` | 공개 원문으로 확정할 수 없는 내부 판단 항목 | null |
| `OUT_OF_SCOPE` | LG 공개 사업 영역 밖이라 비교 자체가 성립하지 않음 | null |
| `INVALID_IDENTITY` | 공식 원문으로 제품·모델 식별이 성립하지 않음 | null |
| `NOT_COMPARABLE` | 제품·모델 기능 비교가 성립하지 않음 | null |

LG 관측 행 자체가 없거나 제품을 찾지 못한 것만으로 `PROVISIONAL_GAP`을 만들지 않는다.
LG의 공식 조사 범위가 `CONFIRMED`이고 `capability_match=false`이며, 설정에서 받은 고정
경쟁사 4개가 각각 `CONFIRMED` + `capability_match=true`여야 한다. 하나라도 `UNKNOWN`이거나
비교군이 누락되면 gap과 O는 null이다.

## 결정론적 조립

- `technologyFit`은 시드 capability와 직접 일치하는 `CONFIRMED` +
  `capability_match=true` LG 기술 또는 제품 근거가 하나 이상 있을 때만 계산 가능하다.
  현재 공개 근거 계약에서는 일치가 확인되면 100, 없으면 null이다.
- `customerChannelFit`, `portfolioFit`은 내부 검토 항목이다. 명시적으로 검토 완료한
  입력이 없으면 `HOLD`/null이다.
- `competitorGap`은 위 상태 규칙의 `PROVISIONAL_GAP`에서만 100을 쓴다. 경쟁 기능이
  없거나 비교군이 미완결이면 0이 아니라 null이다.
- `publicOpportunityScore`는 공개근거 기반의 사업 기회 점수이며 **100점 만점**이다. LG에
  동일 기능이 없고 고정 경쟁사 4개의 조사가 완결되면, 동일 기능이 확인된 경쟁사 비율을
  `competitorCapabilityCoverage`로 0·25·50·75·100으로 보존하고 그 값을 O로 쓴다.
  네 경쟁사 모두에 확인된 `PROVISIONAL_GAP`은 O=100이다. LG 동일 기능이 확인된
  `CONFIRMED`는 O=0이다. `UNKNOWN`이면 null이다. `lgAdjacency`(동일 기능이면 100,
  해당 카테고리의 LG 공식 범위만 확인되면 50)는 구현 가능성 문맥으로 별도 보존하며 O에
  가산하지 않는다. 따라서 확인된 공백이 85에서 멈추지 않고, 부분 경쟁 신호도 25점 단위로
  투명하게 구분된다.
- `evidenceCoverage`는 LG와 고정 비교군 4개의 CONFIRMED 비율이며, `scoreStatus`는
  gap 상태를 그대로 따른다. `executionReadiness`는 internalChecks가 모두 CONFIRMED
  또는 NOT_APPLICABLE일 때까지 HOLD다. HOLD는 공개 기회 점수를 null로 만들지 않는다.
- 기존 O는 내부 실행 승인 후에만 확정 점수로 승격한다. 상세 응답은 공개 O와 실행 준비도를
  함께 보여 주며, 둘을 하나의 숫자로 곱하지 않는다.
- scope가 `OUT_OF_SCOPE` 또는 `INVALID_IDENTITY`이면 조립기는 경쟁사 개수와 무관하게
  `competitorGap`, `publicOpportunityScore`, `evidenceCoverage`를 null로 고정한다. 이 상태는
  미수집(`UNKNOWN`)과 다르며, 내부 확인에는 `STRATEGIC_PRIORITY=NOT_APPLICABLE`와 사유를 남긴다.

## 완료 조건

- [ ] fixture가 URL·수집 시각·해시·검토 버전·기능 일치 판정을 포함한 LG/경쟁 관측을 보존한다.
- [ ] 관련 제품·기술 객체가 상세 응답·적재 입력에서 `name`, `status`, `url`을 유지한다.
- [ ] 비교군 또는 LG 동일기능 조사가 미완결이면 gap/O는 null이다.
- [ ] 완결된 경쟁 기능과 확인되지 않은 LG 동일기능만 `PROVISIONAL_GAP=100`으로 남긴다.
- [ ] 내부 검토 없는 고객·채널·원가·개발기간·전략 항목은 `HOLD`와 확인 목록으로 남는다.
