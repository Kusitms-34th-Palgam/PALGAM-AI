# 블록 상세 패널 데이터 현실성 검토

작성: 2026-09-18
상태: 제품·데이터 설계 제안. 운영 Spec과 승인 산식을 대체하지 않는다.

## 결론

상세 패널은 `고객 기회 근거 → 시장성 → LG 기회도 → 재현성` 순서로 보여준다.
다만 세 영역을 하나의 점수로 합치지 않는다.

- 현재 `overall_score`는 사업 성공 확률이나 시장성 점수가 아니라 **후속 조사 우선순위**다.
- 현재 코드로 즉시 설명 가능한 것은 5축 판정, coverage, 축별 rationale, 대표 원문 URL이다.
- 시장 규모와 CAGR은 현재 수집·저장하지 않는다. 출처가 정의된 별도 시장 관측 계약이 필요하다.
- 현재 Commitment는 실제 거래량이 아니라 구매·사용을 말하는 판독 근거다. 화면 명칭은 `지불 의향`이 아니라 `구매·사용 행동 근거`로 제한한다.
- `lg_connection`은 JSONB 자리와 조회 경로만 있고 산출 파이프라인이 없다. 공개 자료 기반 접점은 만들 수 있지만 원가·개발기간·채널 활용 가능성은 LG 내부 입력 없이는 미확인이다.

## 패널 정보 구조

패널 기본 화면에는 대표값과 상태만 놓고 원문 목록은 드릴다운한다.

1. 헤더
   - 사업 유형, 제목, 키워드
   - `overallScore`, `scoreStatus`, `coverage`
   - `조사 우선순위` 라벨과 "사업 성공 확률이 아님" 안내
   - 분석 시각과 산식 버전
2. 고객 기회 근거
   - `문제 경험(PAIN)`, `해결 검증(TECHNOLOGY)`, `구매·사용 행동(COMMITMENT)`
   - 각 행에 상태, 독립 출처 수, 반증 수, 대표 rationale 한 줄
3. 시장성
   - 시장 정의, 지역, 기준 연도, 통화, 실적/전망 구분, 시장 범위 일치도
   - 시장 규모와 CAGR이 검증됐을 때만 그래프 표시
   - 그 전에는 검색·쇼핑 관심 추이를 `관심도 추이`로 별도 표시하며 금액 시장규모로 부르지 않음
4. LG 기회도
   - 단일 점수 대신 `판단 가능 / 판단 보류`
   - 기술 접점, 제품 공백, 고객·채널 접점, 경쟁 활동, 내부 실행 확인 상태
   - 공개 근거만으로 쓴 기회 가설과 추가 확인 항목
5. 신뢰도 푸터
   - 독립 출처 수, 반증 수, 미확인 항목 수
   - 원문 스냅샷/해시, 질의 버전, 판독 규칙 버전, 산식 버전, 분석 시각
   - `산출 근거 전체 보기`

## 필드별 현실성

| 화면 항목 | 현재 제공 | 판정 | 현재 근거/한계 | 확보 방법 |
|---|---:|---|---|---|
| 조사 우선순위 | 가능 | 현재 API | `overallScore`, `coverage`, `scoreStatus`가 상세 응답에 있음 | 기존 값 사용. 성공 확률로 표현하지 않음 |
| 분석일·산식 버전 | 가능 | 현재 API | `analysis.analyzedAt`, `analysis.version` | 기존 값 사용. 화면에는 `산식 v{version}` 표기 |
| 축별 상태·루브릭 점수 | 가능 | 현재 API | 5개 `axes`의 `axis/score/status/rationale` | 고객용 3행에는 Pain/Technology/Commitment를 매핑하고 전체 5축은 근거 화면에서 표시 |
| 대표 원문 링크 | 일부 가능 | 현재 API | `whyTrending`이 판정 축마다 대표 URL 최대 1개를 반환 | 현행 대표 링크 사용 |
| 근거 전체 목록 | DB에는 있음, API 없음 | API 확장 | `block_evidence`에 URL·발췌·수집시각이 있으나 상세 서비스가 조회하지 않음 | evidence repository와 전용 조회 응답 추가 |
| 독립 출처 수 | 실행 파일에 있음, DB/API 없음 | 스키마 필요 | assessment에는 `independent_groups`, judgments에는 source role/independence가 있음. 적재 시 유실 | 판독-근거 연결 테이블 또는 분석 evidence JSON 계약 추가 |
| 반증 수 | 실행 파일에 있음, DB/API 없음 | 스키마 필요 | 축 status는 MIXED를 표현하지만 반증 건수·원문 연결은 없음 | stance와 axis를 보존하는 분석 근거 계약 추가 |
| 직접 사용·시험 여부 | 실행 파일에 있음, DB/API 없음 | 스키마 필요 | judgments의 `first_hand`가 적재 시 유실 | 채택 판독 속성으로 저장 |
| 문제 빈도·대표성 | 불가 | 신규 조사 | 검색 문장 수는 모집단 빈도가 아님 | 고객 인터뷰/설문 또는 패널 조사. 표본·질문지·기간을 함께 저장 |
| 구매·사용 행동 | 제한적 | 명칭 주의 | Commitment는 구매 후기/내돈내산/반품·중단 문장을 판독할 수 있으나 현재 17개 실행은 관측 0건 | 커뮤니티·검증구매 후기·크라우드펀딩 원문을 별도 수집. `실제 결제 확인/구매 자기보고/사용 지속/반품`을 구분 |
| 지불금액·구매전환·판매량 | 불가 | 신규 데이터 | 현 수집기는 거래 데이터가 없음. 가격은 판매량이 아님 | 사내 POS/리테일 패널/제휴 거래 데이터 또는 사전등록형 유료 실험. 없으면 미확인 유지 |
| 판매가격·상품 존재 | 현재 경로 사용 불가 | 소스 교체 | 현재 `naver_shopping` 어댑터는 종료된 `openapi.naver.com/v1/search/shop.json`을 호출한다. 네이버 쇼핑 검색 API는 2026-07-31 종료됐고 대체 API가 없다. 기존 코드는 가격만 정규화했으며 판매량은 원래도 제공하지 않았다 | 공식 제조사 카탈로그로 제품 존재를 확인하고, 가격은 제휴 리테일러 피드·라이선스형 커머스 데이터·사내 유통 데이터 중 하나를 계약한다. 가격은 지불행동으로 승격하지 않음 |
| 검색 관심도 추이 | 현재 어댑터 없음 | 신규 어댑터 | 운영 수집기에 Search Trend/Shopping Insight 어댑터가 없음. 두 API는 절대 검색량·매출이 아니라 기간 내 최대값 100의 상대지수다 | NAVER API HUB의 Search Trend와 Shopping Insight를 새 소스로 등록하고 동일 키워드 묶음·카테고리·기간·인구통계 조건을 버전과 함께 저장 |
| 시장 규모·CAGR | 불가 | 신규 시장 계약 | 현재 스키마/수집기 없음 | 시장보고서, KOSIS/무역통계, 기업 공시 등에서 시장 정의·지역·단위·통화·실적/전망·출처를 구조화. 특정 시드와 범위 일치도 판정 |
| 경쟁사 활동 | 별도 파이프라인에 있음 | 조회 결합 필요 | 제품·뉴스·특허 기반 X/Y 좌표가 있으나 블록 상세 응답과 분리 | 최신 동일 formula version의 positioning run을 block과 연결해 활동·결핍·basis·상태를 조회 |
| LG 기술 접점 | 수동 연구만 일부 | 신규 파이프라인 | 공개 LG 제품/보도자료·특허 근거는 일부 연구 파일에 존재 | 공식 제품 카탈로그, LG 보도자료, 특허를 기술 taxonomy에 매핑. URL·발행일·claim scope·한계 저장 |
| LG 제품 공백 | 부분 가능 | 보수적 표현 | 공식 라인업에서 정확 제품 부재를 확인할 수 있으나 사이트 미발견은 부재 증명이 아님 | 공식 카탈로그 범위와 수집 상태를 고정하고 `미확인/잠정 공백/제품 존재` 3상태 사용 |
| LG 고객·채널 접점 | 불가 | 내부 입력 필요 | 공개 정보만으로 실제 채널 활용 가능성 판단 불가 | 사업부 CRM/유통채널/서비스망 owner가 입력하고 검토일·담당 조직·근거 문서 기록 |
| 양산원가·개발기간·내부 우선순위 | 불가 | 내부 검증 | 외부 웹 수집으로 만들 수 없음 | LG 담당자 평가/게이트 리뷰. 공개 신호와 섞지 않음 |
| 탈락 사유 | 부분 가능 | 이력 계약 필요 | 현재 점수 null 사유와 축 미판정은 있으나 후보 비교·탈락 결정 이력은 없음 | decision log에 후보, 기준 버전, 탈락/보류 이유, 근거 참조, 결정자를 저장 |
| 재실행 동일성 | 로컬 연구 가능, 운영 API 부족 | 실행 계보 필요 | 원문 해시와 버전은 연구 파일에 있으나 DB 상세 응답에는 없음 | run id, query/config/model/prompt/rule/formula version, input manifest hash, output hash를 저장하고 rerun delta 제공 |

## 시장성의 표현 규칙

시장성은 하나의 숫자가 아니라 다음 두 층으로 나눈다.

### 1. 운영 초기에 바로 가능한 `관심도 추이`

- 같은 키워드 묶음, 지역, 기간, 기기/연령 조건으로 수집한 검색 또는 쇼핑 클릭 상대지수
- 상품 검색 결과 수와 가격 분포
- 경쟁사 제품 존재와 뉴스 활동

이 값은 관심과 공급 신호다. 매출, 시장 크기, CAGR로 바꾸지 않는다.

### 2. 출처 확보 후 표시하는 `금액 시장성`

필수 필드:

```text
market_definition
geography
segment_scope
currency
base_year
actual_points[]
forecast_points[]
cagr_value
cagr_period
source_name
source_url
published_at
retrieved_at
scope_match = EXACT | ADJACENT | LOW
limitations[]
```

그래프는 `scope_match`, 실적/전망, 출처가 모두 있을 때만 노출한다. 인접 시장이면
금액 옆에 `인접 시장 참고`를 항상 붙인다.

## 구매·사용 행동의 단계

`지불 행동`을 한 칸으로 두지 않고 증거 강도를 구분한다.

| 단계 | 예 | 화면 표현 |
|---|---|---|
| 0 미확인 | 검색·관심만 있음 | 미확인 |
| 1 구매 의도 자기보고 | "사고 싶다", 대기목록 | 구매 의도 흔적 |
| 2 구매 자기보고 | 내돈내산 문장, 영수증 없는 후기 | 구매 자기보고 |
| 3 거래 대리신호 | 크라우드펀딩 후원자·금액, 품절/예약판매 | 거래 대리신호 |
| 4 검증 거래 | 제휴 판매 데이터, 검증 구매 | 실제 결제 확인 |
| 5 반복·유지 | 재구매, 지속사용, 낮은 반품 | 유지 행동 확인 |

현재 Commitment 판독은 주로 2와 반품/중단 문장을 찾는 수준이다. 3 이상을 주장하려면
별도 소스 계약이 필요하다.

## LG 기회도의 표현 규칙

현재는 숫자 점수를 만들지 않는다. 공개 근거로 가능한 부분과 내부 확인이 필요한 부분을
각각 상태로 보여준다.

```text
technology_adjacency: CONFIRMED | PROVISIONAL | UNKNOWN
portfolio_gap: PRESENT | PROVISIONAL_GAP | UNKNOWN
customer_channel_adjacency: CONFIRMED | PROVISIONAL | UNKNOWN
competitive_activity: READY | PARTIAL | LOW_ACTIVITY | UNKNOWN
internal_execution: CONFIRMED | UNKNOWN
opportunity_status: ASSESSABLE | HOLD
opportunity_hypothesis
required_checks[]
```

`internal_execution = UNKNOWN`이면 기회도 단일 점수를 내지 않고 `판단 보류`로 표시한다.
공개 기술 접점과 제품 공백만으로 원가·사업성까지 추정하지 않는다.

## API/저장 계약 제안

현행 `GET /api/blocks/{blockId}`는 유지하고 다음을 추가한다.

```json
{
  "analysis": {
    "scoreMeaning": "RESEARCH_PRIORITY",
    "formulaVersion": "axis-score-v4",
    "customerOpportunity": {
      "problem": {"status":"CONFIRMED","independentSourceCount":1,"counterCount":1,"summary":"..."},
      "solution": {"status":"CONFIRMED","firstHandCount":1,"summary":"..."},
      "purchaseUsage": {"status":"UNKNOWN","behaviorLevel":0,"summary":"..."}
    },
    "marketEvidence": null,
    "lgOpportunity": {
      "status":"HOLD",
      "technologyAdjacency":"PROVISIONAL",
      "portfolioGap":"PROVISIONAL_GAP",
      "customerChannelAdjacency":"UNKNOWN",
      "hypothesis":"...",
      "requiredChecks":["양산원가","개발기간","사업부 검토"]
    },
    "provenance": {
      "runId":"...",
      "queryVersion":"...",
      "adjudicationVersion":"...",
      "formulaVersion":"...",
      "inputManifestSha256":"...",
      "reproducibilityStatus":"NOT_TESTED"
    }
  }
}
```

근거 전문은 상세 본문에 모두 넣지 않고 별도 페이지 응답을 둔다.

```text
GET /api/blocks/{blockId}/evidence?section=customer|market|lg&page=0&size=20
```

응답은 claim/axis, stance, source role, independence, first-hand, disclosure, quote,
source URL, published/collected time, content hash, 채택/기각 이유를 포함한다.

## 구현 순서

1. 현행 패널: 점수 의미, coverage, 5축 상태, 분석 버전/시각을 정확히 표시한다.
2. 근거 API: `block_evidence` 조회와 판독-근거 연결 계약을 추가해 출처 수·반증·원문 드릴다운을 만든다.
3. 검색/쇼핑 관심도: NAVER API HUB 상대지수 시계열 수집기를 추가하고 시장규모와 다른 카드로 노출한다.
4. 시장 관측: 시장 정의가 고정된 소스만 수동 검수 후 구조화한다.
5. LG 공개 근거: 제품·기술 taxonomy와 공식 원문 매핑을 만든다.
6. LG 내부 검토: 채널·원가·개발기간 입력 없이는 기회도 점수를 열지 않는다.
7. 재현성: 동일 입력 재계산과 새 원문 재수집을 분리하고 결과 delta를 저장한다.

## 확인한 현재 상태

- 2026-09-17 평가 파일은 17개 중 5축 완결 0개, Commitment 관측 0개,
  Attention 관측 1개다.
- 신발 세척 시드는 Pain과 Technology만 판정됐고 coverage는 0.55다.
- 상세 API는 분석 버전·시각·coverage·축 평가·대표 근거·`lgConnection`을 반환한다.
- `block_evidence`에는 원문 URL·발췌·수집 시각이 저장되지만 상세 API에서 조회하지 않는다.
- 적재 스크립트는 `lg_connection = NULL`, `competitor_startup = []`로 저장한다.
- 네이버 쇼핑 어댑터는 종료된 쇼핑 검색 API를 호출하므로 현재 시점에는 사용할 수 없다. Search Trend/Shopping Insight는 API HUB에서 별도 신규 어댑터로 구현해야 한다.
- 경쟁 제품·뉴스·특허 관측과 좌표는 별도 3C 계약에 존재하며 상세 API에는 결합되지 않는다.

## 없는 데이터를 얻는 구체적인 방법

### 고객 기회 근거

| 필요한 값 | 1차 확보 경로 | 수집/검증 방식 | 허용되는 화면 주장 |
|---|---|---|---|
| 문제 경험 | 현재 Naver 블로그·카페 검색 발견 경로, 독립 리뷰 원문, 고객 인터뷰 | 검색 결과 자체가 아니라 원문을 스냅샷으로 보존하고 candidate identity·quote·stance를 판독한다. 같은 도메인/재전재는 한 출처 그룹으로 묶는다 | `독립 출처 N곳에서 문제 경험 확인` |
| 문제 빈도·대표성 | 별도 고객 설문·리서치 패널 | 모집단, 표본 수, 질문지 버전, 조사 기간, 응답 원자료 식별자를 저장한다 | 표본과 신뢰구간이 있을 때만 `N% 경험` |
| 해결 가능성 | 독립 리뷰의 직접 사용·시험, 공인 시험, 프로토타입 사용성 시험 | `first_hand`, 시험 조건, 대상 제품·기술, 실패·한계를 근거 속성으로 보존한다 | `직접 시험 N건`, `공개 기술 근거 있음` |
| 구매 의도·구매 자기보고 | 커뮤니티·인터뷰·검증 리뷰 | 의도, 자기보고 구매, 반품·중단을 서로 다른 behavior level로 판독한다 | `구매 의도 흔적`, `구매 자기보고` |
| 실제 결제·판매·반품 | LG/제휴사 POS·커머스 주문·리테일 패널, 또는 예치금이 있는 사전판매 실험 | 익명 집계만 반입하고 기간·채널·통화·주문·취소·반품 정의를 고정한다 | 거래 원장이 있을 때만 `실제 결제`, `구매전환`, `반품률` |
| 크라우드펀딩 | 플랫폼 제휴 export/API 또는 검토된 캠페인 스냅샷 | 목표액 대비 달성률·후원자 수·수집 시점을 보존하되 배송·반품과 다른 대리신호로 분리한다 | `거래 대리신호`; 판매량이라고 표현하지 않음 |

현재 코드의 Commitment cue는 구매 후기·내돈내산·반품·사용중단 문장을 찾는다. 따라서
행동 단계 1~2를 찾는 출발점은 되지만, 3~5를 자동으로 증명하지 못한다. 특히 Naver
Shopping Search와 Shopping Insight에는 주문·구매전환·판매량이 없다.

### 시장성

1. `관심도 추이`
   - 신규 소스 ID: `naver_search_trend`, `naver_shopping_insight`.
   - Search Trend는 `POST /search-trend/v1/search`, Shopping Insight는
     `POST /shopping/v1/category/keywords` 계열을 사용한다.
   - `keyword_groups`, 쇼핑 `category`, `start/end`, `time_unit`, device/gender/ages,
     API 응답의 `period/ratio`, 수집 시각을 원형대로 저장한다.
   - ratio는 요청 구간 최대값을 100으로 둔 상대지수이므로, 서로 다른 요청 창의 값을
     절대량처럼 이어 붙이지 않는다.
2. `상품 공급·가격`
   - 쇼핑 검색 API 대체재가 없으므로 현재 어댑터를 연장하지 않는다.
   - 제품 존재는 이미 있는 공식 카탈로그 수집기를 우선 사용한다. 가격 분포가 필요하면
     리테일러 feed/제휴 API/사내 유통 데이터 계약을 별도로 맺는다.
   - 검색 결과 건수, 상품 수, 가격은 매출이나 구매전환이 아니다.
3. `금액 시장 규모·CAGR`
   - KOSIS·무역통계처럼 정의가 공개된 실적 시계열을 먼저 찾고, 세부 시드와 직접
     일치하지 않으면 `ADJACENT`로만 사용한다.
   - 기업 공시는 회사·사업부 매출의 보조 근거다. 전체 시장 규모로 환산하지 않는다.
   - 전망값은 방법론과 라이선스를 확인한 시장보고서를 사람이 검수해 구조화한다.
   - exact market definition을 찾지 못하면 금액 그래프를 숨기고 관심도 그래프만 표시한다.

공식 참고:

- [NAVER API HUB Search Trend](https://api.ncloud-docs.com/docs/naver-api-hub-search-trend)
- [NAVER API HUB Shopping Insight](https://api.ncloud-docs.com/docs/naver-api-hub-shopping-insight-keywords)
- [쇼핑 검색 API 종료 및 API HUB 이관 공지](https://developers.naver.com/notice/article/32530)
- [KOSIS OpenAPI 가이드](https://kosis.kr/serviceInfo/openAPIGuide.do)
- [OpenDART 개발가이드](https://opendart.fss.or.kr/guide/main.do)

### LG 기회도

| 필드 | 공개 데이터로 가능한가 | 현재 재사용할 것 | 추가 확보/검토 |
|---|---|---|---|
| 경쟁 활동 | 가능 | `competitive_positioning_run`, `competitive_observation`, `competitive_positioning_coordinate`의 특허·제품·뉴스 관측 | 상세 API가 최신 동일 실행의 `status`, `basis`, 원시 지표와 근거 URL을 반환하도록 연결 |
| 기술 접점 | 부분 가능 | KIPRIS 특허 관측, LG 공식 제품·뉴스 수집 | seed feature와 LG capability taxonomy의 연결을 사람이 승인하고 claim/URL/날짜/한계를 저장 |
| 제품 공백 | 잠정 판단만 가능 | 공식 카탈로그 product presence와 evidence URL | 조사한 국가·제품군·페이지 범위와 crawl completeness를 저장. 미발견은 `PROVISIONAL_GAP`, 수집 실패는 `UNKNOWN` |
| 고객·채널 접점 | 공개 자료만으로 부족 | 없음 | CRM 고객군, 유통 채널 master, 서비스망 owner 입력. 담당 조직·검토일·근거 문서가 없으면 `UNKNOWN` |
| 제조·원가·개발기간 | 공개 자료로 불가 | 없음 | 사업부 gate review에서 BOM 범위, 예상 원가 구간, 인증, 개발 기간, 제조/서비스 owner를 입력 |
| 전략 우선순위 | 공개 자료로 불가 | business division 수동 분류만 존재 | 사업부 sponsor와 검토 상태를 별도 내부 필드로 저장. 외부 근거 점수와 합산하지 않음 |

특허는 `기술 활동` 또는 `기술 인접성`의 근거일 뿐, 제품화 능력이나 독점권을 자동으로
증명하지 않는다. KIPRIS Plus는 REST API를 제공하지만 호출량·상품별 이용 조건이 있으므로
현재 `KIPRIS_SERVICE_KEY`가 실제 신청 상품에 허용되는지 운영 전 확인한다.

### 재현성과 산출 근거

재실행은 두 종류로 나눈다.

1. `REPLAY`: 같은 원문 스냅샷과 같은 버전으로 다시 계산한다. output hash가 같아야
   `REPRODUCED`다.
2. `REFRESH`: 외부 소스를 현재 시점에 다시 수집한다. 웹 내용이 바뀔 수 있으므로 결과가
   달라도 재현 실패가 아니다. 이전 실행과 evidence/score delta를 보여준다.

운영 저장에 필요한 최소 계보:

```text
analysis_run_id
collection_run_id
query_version / config_version
model_version / prompt_version / adjudication_version
formula_version
input_manifest_sha256 / output_sha256
evidence_url / content_sha256 / captured_at
rerun_of / rerun_mode / reproducibility_status
```

현재 Python의 `AnalysisResultRecord`와 로컬 원문 hash는 이 방향의 골격을 갖고 있지만,
BE의 `block_analysis`에는 분석 version과 analyzed_at만 남는다. 또한 `block_evidence`는
Block에만 연결되어 어떤 분석 version·축·stance를 만들었는지 알 수 없다. 따라서 먼저
`analysis_run`과 `analysis_evidence_judgment` 성격의 연결 계약을 BE Spec/Flyway에 추가해야
화면의 독립 출처 수·반증 수·재현성 상태가 운영 데이터가 된다.
