# 블록 상세 프로토타입

> 블록 클릭 후 열리는 세로형 상세 모달의 사용자 노출 데이터 계약이다.
> 프로토타입 범위이며 PALGAM-BE의 DB 스키마나 운영 API를 직접 변경하지 않는다.

## 목적

블록을 클릭한 사용자가 `왜 조사할 가치가 있는가`를 한 화면에서 확인한다. 모달은
조사 우선순위 요약 뒤에 시장성, 고객 기회, LG 기회도를 세로 카드로 보여준다.
각 카드의 원문 링크는 사용자가 근거를 직접 확인할 수 있게 한다.

## 화면 순서

1. 사업 유형, 시드 이름, 핵심 키워드
2. 조사 우선순위와 잠정 평가 요약
3. 시장성 카드
4. 고객 기회 카드
5. LG 기회도 카드
6. 댓글

댓글은 기존 서비스가 소유하며 이 AI 응답 계약에는 포함하지 않는다.

## 단일 응답 계약

프로토타입은 블록 클릭 시 한 번의 상세 응답을 받고 카드의 펼침·접힘은 프론트에서
처리한다. 사용자 화면에 쓰지 않는 실행 ID, 해시, 산식 문자열, 중복 상태 라벨은
응답에 넣지 않는다.

| 영역 | 필드 |
|---|---|
| 기본 | `id`, `name`, `businessType`, `keywords` |
| 종합 | `overall.score`, `overall.status`, `overall.summary` |
| 고객 기회 | `customerEvidence.score`, 5개 `axes`, `channels`, `evidence` |
| 시장성 | `market.score`, `scoreStatus`, `name`, `scope`, `currentSize`, 과거/최근/전망 성장, `series`, `source` |
| LG 기회도 | `lgOpportunity.score`, `publicOpportunityScore`, `evidenceCoverage`, `scoreStatus`, `executionReadiness`, `competitorGap`, `competitorCapabilityCoverage`, `gapStatus`, `judgment`, 3개 접점, 사업·과업·공백·경쟁 활동, 관련 제품·기술, enum 객체형 `internalChecks` |

## 점수 의미

상세 모달의 `overall`은 **제품 종합 잠정평가**이며 기존 DB의
`block_analysis.overall_score`를 재정의하지 않는다. 기존 값은 **5축 조사 우선순위**라는
내부 지표다. 두 값을 같은 점수나 순위로 표현·저장·결합하지 않는다. 경쟁사 포지셔닝은
의도적으로 상대적인 좌표이므로 제품 종합 잠정평가와도 결합하지 않는다.

```text
E5 = mean(문제 경험, 관심 신호, 제품 등장, 해결 가능성, 구매·사용 행동)
M  = `absolute-v2` 시장 근거 작업이 계산·보존한 시드별 절대 점수
O  = 공개근거 기회도: LG 직접 일치면 0, 아니면 완결된 고정 경쟁사 기능 확인 비율(0·25·50·75·100), UNKNOWN=null
상세 Overall = mean(E5, M, O)
```

## 저장근거 E5 A/B 정책

저장 원문 E5 판독은 `strict-v2`, `context-v1`, `fallback-v1`,
`context-fallback-v1`, `counter-zero-v1` A/B 정책으로 별도 불변 실행에 기록할 수 있다.
정책은 출력 메타데이터와 판독 계보에 남고 결과를 비교한다. 선택된 정책만 후속 변경에서
기본값이 될 수 있으며, 이 프로토타입은 실험 결과를 섞어 하나의 화면 점수로 표시하지 않는다.

`counter-zero-v1`만 반증 전용 축을 측정된 0으로 계산한다. 지지와 반증이 모두 없는 축은
모든 정책에서 null이고, E5는 여전히 다섯 축 모두 점수가 있을 때만 계산한다. 정확한 인용,
원문 URL·해시, 후보 귀속은 정책과 무관하게 필수이며 다른 제품의 문제를 전이하지 않는다.

E5·M·O는 차등 가중치의 성과 근거가 없으므로 각각 1/3이다. M은 시드별 절대 시장성
점수이며, 시장 문맥과 제품별 외부 신호를 함께 갖춘 고정 루브릭 결과만 쓴다.

저장 고객근거 보고서의 `customer_evidence_score.score`는 `detail-e5-mean-v1`로,
다섯 축의 점수가 모두 null이 아닐 때만 위 E5의 산술평균을 기록한다. 일부 축만
평가됐거나 반증만 있어 축 점수가 null이면 E5도 null이며, coverage나 미평가 축을
0으로 대치해 평균내지 않는다. 보고서는 같은 객체에 `formula`와 `formula_version`을
기록하고, `emo_overall_ledger.v1`은 그 버전을 E5 버전으로 보존한다.

저장 고객근거 보고서는 strict E5를 바꾸지 않고 별도
`provisional_customer_evidence_score`를 기록한다. 이는
`mean(non-null Pain, Attention, Product, Technology, Commitment)` (`detail-e5-non-null-mean-v2`)이며,
non-null 축만 분모에 넣고 같은 소수 둘째 자리 반올림을 적용한다. 객체에는
`assessed_axes`, `total_axes=5`, `coverage`, 표준 축 순서의 `missing_axes`를 둔다.
5/5는 `CONFIRMED`, 1–4/5는 `UNCONFIRMED`, 0/5는 `UNASSESSED`이고, 0/5의 score는
null이다. `final_customer_evidence_score`는 화면용 공개 필드로, CONFIRMED일 때 strict E5,
그 외에는 provisional non-null 평균을 사용하며 같은 status/coverage/missing_axes를 보존한다.
`final_customer_evidence_score`는 화면·BE 적재용 E5다. E5·M·O 중 확인된 값만 평균내
잠정 Overall을 저장·표시한다. 누락된 구성요소는 0으로 대치하지 않으며, 세 값 모두
없을 때만 Overall은 null이다. 세 구성요소가 모두 있으면 `READY`, 하나 이상만 있으면
`PARTIAL` 상태로 구분한다.

상세 조립기는 M을 다시 계산하지 않고 저장된 `absolute-v2` 결과만 표시한다. 같은
카테고리 시장 원문을 여러 시드가 공유해도 시장 문맥만 공유할 뿐 M을 공유하지 않는다.
시장 규모·최근 성장·전망 성장 중 하나가 비면 M과 제품 종합 잠정평가는 `null`이다.
제품명 언급량은 관심도이며 M에 들어가지 않는다. 다른 시드의 추가·삭제는 기존 시드의
절대 M을 바꾸지 않는다.

서로 다른 M 산식 버전은 하나의 Overall 순위로 섞지 않는다. 이전 비교 세트 M으로
E5·공개 O를 다시 평균낸 값은 이관 확인용 `bridge_overall`로만 남기며, 화면의
`overall.score`와 제품 간 현재 순위에는 `absolute-v2` M을 가진 `current_overall`만 쓴다.
전체 시드의 이관·결측 상태는 `emo_overall_ledger.v1`로 재현한다.

시장성 M은 `provisional_automated` 상태로 사람 승인 없이 계산·표시할 수 있다. 화면은
출처 등급과 직접/인접 시장 범위를 함께 보이며, 사람 검토는 선택적으로 `reviewed` 라벨을
추가할 뿐 계산의 선행 조건이 아니다. 자세한 계약은
`docs/specs/market-evidence-scoring.md`를 따른다.

## 결측과 표시 규칙

- 과거 CAGR이 없으면 `historicalCagr = null`과 사유를 표시한다. 전망 CAGR이나 0으로 대치하지 않는다.
- 직접 경쟁 비교군 또는 LG 동일기능 관측이 완결되지 않으면 경쟁 공백과 O는 null이다.
  이때 `lgOpportunity.gapStatus = UNKNOWN`이다. LG 공개 사업 영역 밖 또는 제품 식별 불성립
  시드도 각각 `OUT_OF_SCOPE`, `INVALID_IDENTITY`로 O를 null로 남긴다. 둘은 누락이 아니다.
- O가 null이어도 E5 또는 M이 있으면 측정된 구성요소만으로 PARTIAL Overall을 표시한다.
  E5·M·O가 모두 null일 때만 Overall은 null이며 화면은 `평가 중`으로 표시한다.
- `lgAdjacency`와 `technologyFit`은 O의 가점이 아니다. 각각 LG 공개 범위 및 동일 기능의
  확인 문맥이며, 공개 O는 완결된 비교군의 동일 기능 확인 비율을 100점 척도로 표시한다.
- 시장이 시드의 정확한 기능보다 넓으면 `scope = 인접 시장`을 항상 표시한다.
- 최근 성장률은 두 시장규모 값으로 코드가 계산하며, 과거 CAGR이라고 부르지 않는다.
- 제조사 판매 발표는 구매·사용 행동의 약한 신호로만 사용하며 독립 거래로 표현하지 않는다.
- 내부 원가·개발기간·판매채널은 값이 없을 때 `internalChecks`의 `status=HOLD` 객체로 보인다.
- 공개 기회 점수는 내부 HOLD와 독립적으로 보이며 `scoreStatus`와 `evidenceCoverage`를 함께
  표시한다. `executionReadiness=HOLD`는 실행 승인 대기이지 공개 O의 결측 사유가 아니다.
  화면 라벨은 `type` enum을 기준으로 매핑하고 후보 특화 문구는 `note`를 보조 표기한다.
- 적격 출처를 전수 확인했지만 신호가 없으면 해당 고객 축은 `0`과 사유로 표시한다. 접근
  실패나 조사 미수행은 `null`로 남겨 0점과 구분한다.
- 경쟁 공백은 고정 비교군의 공개 제품·기능을 검토한 프로토타입 값이다. `100`은
  `gapStatus = PROVISIONAL_GAP`인 경우에만 허용하며, 경쟁자가 없다는 사실의 증명이 아니라
  완결된 공개 관측에서 LG 동일 기능이 확인되지 않았다는 뜻이다.

## 기존 Neakasa 입력의 전환 상태

| 값 | 기대 결과 |
|---|---:|
| 고객 기회 E5 | 38.33 |
| 시장성 M | null (절대 M 입력 미연결) |
| LG Fit F | null (내부 검토 미완료) |
| 경쟁 공백 G | null (`UNKNOWN`, LG/경쟁 조사 미완결) |
| LG 기회도 O | null |
| 상세 Overall | null |
| 최근 성장 | 6.96% |
| 과거 CAGR | null |

## Acceptance Criteria

- [ ] 응답 최상위에는 기본·종합·고객 기회·시장성·LG 기회도만 존재한다.
- [ ] 고객 기회에는 다섯 축과 각 축의 점수·이유가 모두 포함된다.
- [ ] 시장성에는 절대 M 상태와 시장규모, 과거 CAGR, 최근 성장, 전망 CAGR, 그래프 시계열, 출처가 포함된다.
- [ ] LG 기회도에는 세 접점 점수, 관련 제품·기술, 잠정 공백, 경쟁 활동, 내부 확인 항목이 포함된다.
- [ ] 결측값은 0으로 바뀌지 않는다.
- [ ] 모든 식별 제품·모델 입력에서 상태와 시드별 절대 M 계산 결과가 재현된다.
- [ ] 같은 카테고리 원문을 공유해도 제품별 외부 신호가 다른 시드는 다른 M 또는 결측 상태를 갖는다.
- [ ] 수집 실패는 다른 출처의 상세 응답 조립을 막지 않으며 실패 상태가 연구 결과에 남는다.
