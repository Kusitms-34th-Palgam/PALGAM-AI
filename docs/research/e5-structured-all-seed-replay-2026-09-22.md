# E5 구조화 원문 전체 시드 재실행 (2026-09-22)

## 결론

전체 36개 scoring-eligible 시드에 일반화된 구조화 제품·리뷰 추출을 적용했다. `insane-search`로 보존한 retailer 원문 다섯 건에서 exact product record와 positive review count를 결정론적으로 결속했고, 동일한 proposal replay로 모든 정책을 비교했다.

- 최종 실행: `data/2026-09-22/emo-e5-policy-structured-all-36-20260922-04`
- shared contexts/proposals: 1,235
- proposal SHA-256: `8e62b6386a12987e1afe39de5b713a826b4efbb00ce01eecd174cf97b4afcc82`
- 기존 원문·실행 덮어쓰기: 없음
- production DB/BE API/DB 변경: 없음

## 결정론적으로 확인한 Attention 원문

| 후보 | 원문에서 결속한 값 | Attention 결과 |
|---|---|---:|
| Amazon Echo Show 8 | averageRating 4.8, reviewCount 164 | 50.00 |
| Dyson Spot+Scrub | model 586179-01, averageRating 4.0, reviewCount 61 | 50.00 |
| Instant Pot Duo | averageRating 4.8, reviewCount 558 | 50.00 |
| Roborock Saros Z70 | averageRating 3.5, reviewCount 15 | 50.00 |
| Shark HV302 Rocket Pet | averageRating 4.3, ratingCount 391 | 33.33 |

평점 자체를 E5 점수로 변환하지 않았다. positive count는 Attention support 하나로만 처리하며, 기존 독립 출처·support scoring 규칙이 최종 축 점수를 만든다.

## 정책 변화

비교 기준은 구조화 추출 전 `emo-e5-policy-insane-search-paired-20260922-01`이다.

| 정책 | 채택 판단 | Attention 평가 시드 | provisional/final 점수 시드 | complete E5 | precision | recall | hard guard 실패 |
|---|---:|---:|---:|---:|---:|---:|---:|
| strict-v2 이전 → 이후 | 92 → 97 | 2 → 7 | 7 → 12 | 1 → 1 | 1.0 | 0.7692 | 0 |
| document-fallback-v2 이전 → 이후 | 183 → 188 | 2 → 7 | 13 → 18 | 1 → 1 | 1.0 | 0.8462 | 0 |
| attention-signal-v2 이전 → 이후 | 185 → 190 | 3 → 8 | 13 → 18 | 2 → 2 | 1.0 | 0.8462 | 0 |
| broad-evidence-v2 이전 → 이후 | 185 → 190 | 3 → 8 | 15 → 19 | 2 → 2 | 1.0 | 0.8462 | 0 |

권고 정책 `attention-signal-v2`에서 새 provisional 결과는 다음과 같다.

| 후보 | 이전 final E5 | 이후 final E5 | 확인 축 | 남은 축 |
|---|---:|---:|---:|---|
| Amazon Echo Show 8 | null | 50.00 | 1/5 | Pain, Product, Technology, Commitment |
| Dyson Spot+Scrub | null | 50.00 | 1/5 | Pain, Product, Technology, Commitment |
| Instant Pot Duo | null | 50.00 | 1/5 | Pain, Product, Technology, Commitment |
| Roborock Saros Z70 | null | 50.00 | 1/5 | Pain, Product, Technology, Commitment |
| Shark HV302 Rocket Pet | null | 33.33 | 1/5 | Pain, Product, Technology, Commitment |

모두 1/5 `UNCONFIRMED`이며 strict E5, currentOverall, BE persistence, canonical ranking에 넣지 않는다. strict complete E5는 기존 Dyson 360 Vis Nav와 Philips Hue 두 개로 유지된다.

## 구현 경계

일반 코드는 다음을 소유한다.

- JSON-LD, hydration/GraphQL JSON, Product microdata의 bounded parsing
- exact candidate product identity와 반복 PDP record 정규화
- positive finite review/rating count 결속
- recommendation/carousel, cross-product, syndicated unrelated total, conflicting counts 거절
- original URL/hash, JSON/metric path, object identity, normalized source fields 보존
- 동일 provenance의 report replay 재검증

Luna/policy는 Pain·Commitment 의미와 비정형 근거 판정을 계속 소유한다. structured Attention은 모델이 빈 proposal을 반환하더라도 검증된 정량 fact를 일반 코드가 판정한다.

## 검증

- 실제 다섯 불변 원문 integration: `164 / 61 / 558 / 15 / 391` 확인
- focused adjudication/extraction tests: 통과
- `uv run pytest`: 509 passed
- 변경 파일 Ruff: 통과
- `git diff --check`: 통과
- 전체 Ruff는 사용자 미추적 `scripts/build_frontier_block_detail_sql.py`의 기존 E501 때문에 저장소 전체 성공으로 주장하지 않는다.

관련 구현 커밋:

- `207b8cf` — 구조화 제품 근거 추출
- `49f3192` — 구조화 Attention 결정론적 판정
- `9d1edc9` — nested retailer review count 추출
- `ac670ce` — 반복 PDP product record 정규화 및 실제 원문 결속
