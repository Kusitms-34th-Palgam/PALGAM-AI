# 시드별 시장 규모·CAGR 맥락 조사

> 조사일: 2026-09-13
>
> 목적: 발견 시드·후보에 시장 규모와 CAGR을 **시장 맥락**으로 연결할 수 있는지
> 확인한다. 이 문서의 수치는 제품 수요, 판매량, 후보의 사업성을 증명하거나
> `overall` / `direct_overall`에 직접 합산하는 값이 아니다.

## 결론

가능하다. 단, `후보 → 시장 taxonomy → 지역·기간이 명시된 리서치` 순서로
매핑해야 한다. 제품 모델, 생활 과업, 콘텐츠 표현을 같은 수준의 시장으로 취급하면
안 된다.

- **직접 시장 매핑 가능**: 로봇청소기, 스마트홈 허브·센서, 소형 주방가전처럼
  보고서의 제품 범위가 후보와 일치하는 경우
- **인접 시장만 가능**: 수납 개조, 숨김 수납, 모자 관리기처럼 독립 시장 정의가
  없거나 넓은 상위 카테고리만 있는 경우
- **시장 지표 비적용**: `cleaning vlog`, `sunday reset`처럼 행동·콘텐츠인 시드.
  이는 Attention 또는 Pain 탐색 신호이지 시장 규모가 아니다.

## 현재 시드군의 조사 결과

| 시드/후보군 | 매핑 시장 | 지역·기간 | 공개 요약에서 확인한 값 | 적용 수준 | 판정 |
|---|---|---|---|---|---|
| 물건을 집는 로봇청소기, Roborock Saros Z70 | South Korea robotic vacuum cleaner | 한국, 2025–2031 | CAGR **9.5%** | 제품군 직접 | `direct_category` |
| 스마트홈 허브·센서 | Smart home | 글로벌, 2026–2033 | 2025년 **USD 162.8B**, CAGR **23.1%** | 제품군 직접, 지역은 불일치 | `direct_category_global` |
| 냉동음료 메이커·주방 자동화 | Small kitchen appliances | 글로벌, 2026–2033 | 2025년 **USD 39.6B**, CAGR **5.6%** | 상위 제품군 | `adjacent_category` |
| 숨김 수납·IKEA 수납 개조 | Home organizers and storage | 미국, 2025–2030 | 2025년 **USD 12.05B**, CAGR **4.78%** | 인접 시장, 지역 불일치 | `adjacent_category` |
| 모자 전용 관리기 | Garment-care / small domestic appliances | 글로벌, 2026–2034 | 상위 소형가전 시장 CAGR **4.92%** | 지나치게 넓음 | `insufficient_specificity` |
| cleaning vlog, sunday reset | 해당 없음 | 해당 없음 | 해당 없음 | 시장이 아닌 콘텐츠/행동 | `not_applicable` |

### 한국 로봇청소기 시장 규모: 현재 채택 가능한 결론

**국내 판매 시장은 2025년 약 1조 원으로 보도된다.** MBC는 2026년 3월 국내
로봇청소기 연 매출을 약 1조 원으로 보도했고, 다수의 업계 보도도 2024년 약
8,500억 원, 2025년 약 1조 원 전망을 반복한다.

| 값 | 연도 | 범위·단위 | 출처 등급 | 파이프라인 처리 |
|---|---:|---|---|---|
| 약 8,500억 원 | 2024 | 국내 로봇청소기 시장, 업계 추정 | C | 과거 맥락. 단독 근거로 사용 금지 |
| 약 1조 원 | 2025 | 국내 로봇청소기 연 매출, 보도·업계 추정 | C | `market_size_estimate`; 화면에 “업계 추정” 표기 |
| CAGR 9.5% | 2025–2031 | 한국 로봇청소기 시장, 리서치사 공개 요약 | B | 성장 맥락. 1조 원과 산술 결합 금지 |
| USD 232.11M | 2025 | 한국 robot vacuum cleaner, 리서치사 공개 요약 | B | 정의가 충돌해 보조 레코드로만 보존 |

이 값들은 서로 같은 모집단인지 확인되지 않았다. 특히 USD 232.11M 공개 추정치는
국내 1조 원 보도와 큰 차이가 난다. 판매 채널, 부가세 포함 여부, 로봇청소기/로봇
클리너의 제품 범위, 소비자 판매액·출하액의 차이가 원인일 수 있지만 현재 공개
요약만으로는 조정할 수 없다.

따라서 운영 데이터에는 다음처럼 **분리**해 저장한다.

```text
market_taxonomy: robotic_vacuum_cleaner
geography: KR
base_year: 2025
market_size: 1000000000000
currency: KRW
source_tier: C
mapping_level: direct_category
limitations: "업계·언론 추정; 공개 산정 방법 미확인"

# 별도 레코드 — 같은 값으로 합산하거나 CAGR을 역산하지 않음
market_taxonomy: robotic_vacuum_cleaner
geography: KR
forecast_start_year: 2025
forecast_end_year: 2031
cagr_percent: 9.5
source_tier: B
limitations: "유료 리서치 공개 요약; 시장 규모 레코드와 정의 일치 미확인"
```

공개 보도 근거:

- [MBC: 국내 로봇청소기 연 매출 약 1조 원](https://imnews.imbc.com/replay/2026/nwtoday/article/6804240_37012.html)
- [데일리안: 2024년 약 8,500억 원, 2025년 1조 원 전망](https://www.dailian.co.kr/news/view/1619073/1%EC%A1%B0-%EB%A1%9C%EC%B2%AD-%EC%8B%9C%EC%9E%A5-%EB%B3%B4%EC%95%88-%EC%A0%84%EC%9F%81-%EB%8F%8C%EC%9E%85%ED%96%88%EC%A7%80%EB%A7%8C-2026)
- [Expert Market Research: 2025년 USD 232.11M, 2026–2035 CAGR 14.3%](https://www.expertmarketresearch.com/reports/south-korea-robot-vacuum-cleaner-market)
- [Grand View Research: 2021년 USD 96.3M, 2030년 USD 696.6M 전망](https://www.grandviewresearch.com/horizon/outlook/robotic-vacuum-cleaner-market/south-korea)

Expert Market Research와 Grand View Research의 수치는 공개 리서치 요약이며,
국내 매출 보도의 대체값이 아니다. Grand View Research의 경우 기준연도가 2021년이라
현재 시장 규모로 표시하지 않는다.

### 출처와 해석 한계

- [6Wresearch의 한국 로봇청소기 시장 요약](https://www.6wresearch.com/industry-report/south-korea-robotic-vacuum-cleaner-market-outlook)은
  2025–2031 CAGR 9.5%를 제시한다. 공개 요약값이며, 유료 리서치의 상세 시장 정의와
  추정 방법은 별도로 확보하기 전까지 재현 가능한 사실값으로 취급하지 않는다. 국내
  1조 원 판매 추정치와 같은 레코드로 합산하거나 CAGR을 역산하지 않는다.
- [Grand View Research의 Smart Home 요약](https://www.grandviewresearch.com/industry-analysis/smart-homes-industry)은
  글로벌 2025년 USD 162.8B 및 2026–2033 CAGR 23.1%를 제시한다. 한국 후보에
  연결할 때는 `global` 범위를 명시하고 한국 TAM처럼 표현하지 않는다.
- [Grand View Research의 Small Kitchen Appliances 요약](https://www.grandviewresearch.com/industry-analysis/small-kitchen-appliances-market-report)은
  글로벌 2025년 USD 39.6B 및 2026–2033 CAGR 5.6%를 제시한다. 냉동음료 메이커
  단독 시장이 아니므로 제품 단독 TAM으로 쓰지 않는다.
- [Mordor Intelligence의 미국 수납·정리 시장 요약](https://www.mordorintelligence.com/industry-reports/united-states-home-organizers-and-storage-market)은
  2025년 USD 12.05B 및 2025–2030 CAGR 4.78%를 제시한다. 미국 시장이므로 한국
  수납 후보의 규모를 대체할 수 없고, taxonomy가 존재한다는 보조 근거로만 쓴다.
- [Fortune Business Insights의 소형 생활가전 요약](https://www.fortunebusinessinsights.com/small-domestic-appliances-market-104613)은
  글로벌 2025년 USD 212.3B 및 2026–2034 CAGR 4.92%를 제시한다. 모자 관리기처럼
  특이한 후보의 TAM으로 쓰기에는 범위가 너무 넓다.

서로 다른 발행사의 홈 수납 시장 수치가 크게 다른 것은 오류를 자동으로 뜻하지
않는다. 제품 포함 범위, B2C/B2B, 국가, 유통 매출/출하액, 기준연도가 다를 수 있다.
따라서 숫자만 비교하거나 평균내지 않는다.

## 권장 데이터 계약

시장 맥락 레코드는 후보 또는 후보 군집에 연결하되, 검증 판독·직접 점수와는 별도
보관한다.

| 필드 | 의미 |
|---|---|
| `candidate_id` / `cluster_id` | 어느 후보 또는 군집에 연결되는지 |
| `market_taxonomy` | 예: `robotic_vacuum_cleaner`, `smart_home` |
| `mapping_level` | `direct_category`, `adjacent_category`, `not_applicable`, `insufficient_specificity` |
| `geography` | 국가·권역·글로벌을 원문 그대로 명시 |
| `base_year`, `forecast_start_year`, `forecast_end_year` | 수치가 적용되는 기간 |
| `market_size`, `currency`, `cagr_percent` | 원문이 제시한 값. 없는 값은 `null` |
| `publisher`, `source_url`, `published_at`, `retrieved_at` | 재검증 가능한 출처 정보 |
| `source_tier` | 아래 출처 등급 |
| `definition_quote` | 시장 범위·세그먼트 정의의 짧은 인용 |
| `limitations` | 지역 불일치, 인접 시장, 유료 요약 등 제한 |
| `collection_status` | 외부 수집 상태. 공통 수집 상태값을 사용 |

## 출처 등급과 채택 규칙

| 등급 | 예 | 허용 용도 |
|---|---|---|
| A | 정부·통계청·거래소 공시·산업협회 원자료 | 규모 추세의 우선 근거 |
| B | 발행처·기준연도·지역·시장 정의가 공개된 리서치사 요약 | 시장 맥락. 출처와 정의를 함께 표시 |
| C | 기사·2차 인용·정의가 빠진 리서치 재게시 | 탐색 단서만. 수치 저장/표시 전 원출처 확인 필요 |

현재 표의 공개 리서치사 요약은 **B 등급**이다. 유료 보고서를 구매하거나 원자료를
확보하지 않은 상태에서는 모델이 이 값을 다시 계산하거나 다른 보고서와 평균내지
않는다.

## 파이프라인 적용 규칙

1. 후보 추출 후 일반 코드가 taxonomy 후보를 만든다. AI는 분류 제안을 할 수 있지만
   저장 전 허용 taxonomy 목록과 사람이 검토한다.
2. 시장 검색은 후보명보다 taxonomy와 지역을 우선해 수행한다. 예:
   `South Korea robotic vacuum cleaner market CAGR`.
3. 수집 시 지역·통화·기준연도·전망기간·정의 중 하나라도 없으면 수치 필드는 `null`로
   남기고 `partial` 또는 `failed` 상태와 제한 사유를 보존한다.
4. `adjacent_category`와 `insufficient_specificity`는 후보의 TAM·시장성 주장 또는
   직접 운영 점수에 사용하지 않는다. 화면에서는 “인접 시장 참고”로만 표시한다.
5. 시장 규모·CAGR은 Pain, Product, Commitment의 직접 원문 근거나 Attention 성장률을
   대체하지 않는다. 특히 단일 시장 리포트로 후보가 성장 중이라고 결론내리지 않는다.
6. 동일 taxonomy·지역·기간의 수치가 둘 이상이면 임의 평균 대신 각각을 보존하고
   정의 차이를 검토한다.

## 다음 조사 우선순위

1. 한국 로봇청소기: 한국 기준 시장 정의와 2025년 기준 규모가 공개된 A 또는 B 출처를
   하나 더 확보해 6Wresearch 수치를 교차 확인한다.
2. 스마트홈: 한국 시장 또는 한국 세부 세그먼트(허브·보안·센서)로 좁힌 출처를 찾는다.
3. 수납: 한국의 수납·정리 시장이라는 독립 taxonomy가 실제로 존재하는지 확인한다.
   없으면 글로벌/미국 수치를 한국 후보에 붙이지 않는다.
4. 특이 제품: 독립 시장이 없으면 무리하게 CAGR을 만들지 않고 인접 시장과 직접 증거를
   분리한다.
