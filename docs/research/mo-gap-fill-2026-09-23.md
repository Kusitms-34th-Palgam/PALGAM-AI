# M/O 결측 점검 및 E/M/O 원장 — 2026-09-23

## 범위와 재현성

원문·실패 체크포인트와 검토 JSON은 `data/2026-09-23/mo-gap-fill-market-20260923-01/`에,
새 불변 원장은 `data/2026-09-23/emo-mo-gap-fill-20260923-06/`에 보존했다.
두 디렉터리는 Git 제외 운영 데이터다. 원장 입력 manifest의 10개 입력 경로와 SHA-256을
발행 시 검증했고, 이 작업에서는 BE 코드·DDL·운영 DB를 변경하거나 실행하지 않았다.
33개 시장 발행처 원문 시도(30 collected, 3 failed)와 10개 신규 LG/경쟁 공식
원문은 모두 `insane-search`를 거쳤다. 저장된 텍스트 43개의 해시는 43개 모두 일치했다.
단, 검색 결과는 발견에만 사용했다.

## M — absolute-v2

| 후보 | taxonomy / 매핑 | 확인된 규모, 과거 성장, 전망 | M 판정 |
|---|---|---|---|
| Amazon Echo Show 8 | 스마트 스피커 / ADJACENT: 디스플레이가 있는 Echo의 상위시장이지 동일 제품 시장이 아님 | Grand View Research 글로벌 USD 15.8bn(2025, estimated), USD 18.1bn(2026 forecast), USD 48.6bn(2033 forecast), CAGR 15.1%; 동일 정의의 **실적 두 점 없음** | **null/partial**; 규모·전망은 유지하고 최근 성장 누락 |
| Dyson Spot+Scrub Ai | 로봇청소기 / DIRECT: Dyson [공식 제품](https://www.dyson.com/vacuum-cleaners/robot/spot-scrub-ai)은 패브릭 spot cleaner가 아닌 물걸레·진공 겸용 로봇이라고 명시 | Fortune Business Insights 글로벌 USD 7.12bn(2025), USD 8.16bn(2026 projected), USD 24.31bn(2034 projected), CAGR 14.62%; 2025→2026은 **실적 성장 아님** | **null/partial**; 원문은 보존됐지만 동일 정의의 실적 두 점 없음 |
| Kärcher SC 2 EasyFix | 스팀 클리너 / DIRECT: SC 2는 가정용 스팀 청소기 | Fortune Business Insights 글로벌 USD 3,670.00m(2025), USD 3,862.31m(2026 projected), USD 6,505.07m(2034 projected), CAGR 6.73%; 실적 두 점 없음 | **null/partial**; 최근 성장 누락 |

세 보고서의 미래 값을 현재 실적으로 간주하여 M을 만들거나 서로 다른 발행처·지역의
연도를 섞지 않았다. 기존 pipeline은 HTML에서 원문 수치를 놓치거나 forecast를 최근
성장으로 읽는 오류가 있었으며 수집·정규화 규칙을 수정하고 회귀 테스트를 추가했다.
스팀 클리너 Fortune 원문은 `USD million`으로 쓰여 현재 정규화기가 `USD billion`만
지원하므로 그대로는 관측 JSON에 포함되지 않는다. 이 한계를 시장 원문에서 별도로
확인했으며 이 실행의 채점 입력으로 환산해 넣지 않았다.

참조 원문(모두 해당 디렉터리 `market-context-pages/`에 URL·수집시각·SHA-256 기록):
- [스마트 스피커 / Grand View Research](https://www.grandviewresearch.com/industry-analysis/smart-speakers-market)
- [로봇청소기 / Fortune Business Insights](https://www.fortunebusinessinsights.com/industry-reports/robotic-vacuum-cleaners-market-100645)
- [스팀 청소기 / Fortune Business Insights](https://www.fortunebusinessinsights.com/steam-cleaners-market-116662)

## O — LG + 고정 경쟁사

| 후보 | 판정 | 고정 4사 | 사유 |
|---|---|---|---|
| Instant Pot Duo | **50 / CONFIRMED**, gap 0 | 삼성, SharkNinja, Philips, Instant Brands | LG 공식 조리제품 카탈로그와 4사 공식 페이지 5개를 다시 수집. LG·삼성·Philips에는 압력 멀티쿠커 직접 일치가 확인되지 않았고 Ninja MultiPot과 Instant Pot 공식 카탈로그에서 확인됨. |
| Dreame L20 Ultra | **0 / CONFIRMED**, gap 0 | 삼성, Roborock, ECOVACS, Dreame | LG 공식 CordZero ThinQ 로봇청소기 제품 페이지에 자동 로봇청소 기능 확인. 다른 4사 공식 카탈로그 및 Dreame L20 모델 원문 수집; 동일 광의 로봇청소 기능을 비교하므로 LG 직접 일치. |
| SwitchBot Curtain 3 | **75 / CONFIRMED**, gap 0 | 삼성, SwitchBot, Aqara, Xiaomi | 저장된 LG ThinQ 및 4사 공식 원문(2026-09-21 수집)을 해시 확인해 재판독. 설치형 커튼 드라이버는 SwitchBot·Aqara·Xiaomi에서 확인, LG/삼성은 확인되지 않음. 3/4 비율은 `competitorGap=100`이 아님. |
| Roborock Saros Z70 | **null / UNKNOWN**, gap null | 삼성, Roborock, Dreame, ECOVACS | 기계팔(집기) 비교: 최신 저장 검토에서 Roborock 1사만 CONFIRMED, LG와 나머지 3사 UNKNOWN. 카탈로그에서 단어를 찾지 못했다는 이유만으로 기능 부재를 확정하지 않음. |

새 Instant/Dreame 관측의 URL·수집시각·SHA-256은 `o-collection.json`,
판정은 각 `*-reviewed.json`에 있다. SwitchBot은 `data-source/2026-09-21/lg-opportunity-evidence-20260921-13/collection-checkpoint.json`,
Z70은 `...-04/roborock-saros-z70-reviewed.json`을 해시 결속해 사용했다.
100점 PROVISIONAL_GAP을 만들 만큼 LG 조사와 네 경쟁사 모두의 기능 확인이
완결된 사례는 없다.

## 기존 O=0 감사 (12행)

전체 행별 회사·관측 URL·시각·SHA-256·기능 일치 및 원문 해시 대조는
`data/2026-09-23/mo-gap-fill-market-20260923-01/o-zero-audit.json`에 있다.
검토 당시 12행 모두 5/5 원문 해시가 맞았지만, 확인된 기능 범위와 후보 자체 기능을
구분해야 한다.

| 후보 | 판정 | 판정 근거 |
|---|---|---|
| apple tv | UNKNOWN/null (기존 0 철회) | LG webOS는 TV 내장 스트리밍이며 Apple TV 4K 전용 셋톱 하드웨어 직접 비교가 아님. |
| dyson 360 vis nav | 0 유지 (LG 동일 기능 확인) | LG 공식 [robot-vacuum/automated-cleaning](https://www.lg.com/us/business/floor-care/lg-r975gm1) 관측 `36210204ba86` 해시 일치; 고정 4사 모두 CONFIRMED. |
| dyson v15 detect | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/cordless-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |
| ecovacs deebot n50 pro omni | 0 유지 (LG 동일 기능 확인) | LG 공식 [robot-vacuum/automated-cleaning](https://www.lg.com/us/business/floor-care/lg-r975gm1) 관측 `36210204ba86` 해시 일치; 고정 4사 모두 CONFIRMED. |
| hat-care-device | 0 유지 (고정 경쟁사 기능 미확인) | LG Styler 및 고정 4사 카테고리 검토에서 모자 전용 관리 기능 확인 없음. 시장 전무 증명은 아님. |
| roborock saros 10r | 0 유지 (LG 동일 기능 확인) | LG 공식 [robot-vacuum/automated-cleaning](https://www.lg.com/us/business/floor-care/lg-r975gm1) 관측 `36210204ba86` 해시 일치; 고정 4사 모두 CONFIRMED. |
| shark hv302 rocket pet | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/pet-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |
| shark powerdetect cordless stick vacuum | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/cordless-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |
| shark powerpro pet | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/pet-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |
| shark rocket pet corded stick vacuum | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/pet-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |
| shark rotator powered lift-away truepet nv752 | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/pet-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |
| shark wandvac | 0 유지 (LG 동일 기능 확인) | LG 공식 [vacuum/handheld-floor-care](https://www.lg.com/us/vacuum-cleaners) 관측 `cedac13b7213` 해시 일치; 고정 4사 모두 CONFIRMED. |

이 감사의 지정 목록은 Apple TV·Dyson 360·Dyson V15·Saros 10R·ECOVACS N50·
Shark 6종과 저장 원장 내 모자 전용 관리 기기를 포함한다. 이외 legacy O=0
행은 별도 범위로 이 감사의 12행에 포함하지 않았다.

## 최신 E5 결합 불변 원장

입력 해시: `data/2026-09-23/mo-gap-fill-market-20260923-01/ledger-input-manifest-v4.json`.
출력: `data/2026-09-23/emo-mo-gap-fill-20260923-06/{ledger.json,metadata.json,findings.md}`.
51개 시드(범위 내 37개)의 `current_overall`은 strict E5 5/5가 있는 Dyson 360
**49.58**과 Philips Hue **83.89** 두 건뿐이다. 나머지는 E5 또는 M/O 결측으로
null이다. 관측 E5의 누락 축 제외 평균을 사용한 **참조 Overall 13건**은 별도 필드
`reference_overall`이며 현재 순위/점수로 쓰지 않는다. 예: Instant Pot 54.17,
SwitchBot 77.08, Dreame 30.00. Z70·Apple TV·M 결측 3종은 참조 Overall도 null이다.
이전 비교 상세 E5나 이전 M을 새 strict E5·absolute-v2 M으로 섞지 않았다.

## Dreame Product=0.00 해석 및 제안 (미적용)

최신 E5에서 Dreame L20 Ultra의 Product는 지지 판독 2건이지만 동일
`global.dreametech.com` 공식 원문(`document_sha256=a6f13da4e3c8129f22946b5eeb28f9abf11f9c77463990bf49c82dc2f81a338b`)
한 곳에 속하며 독립 출처 0개, 이해관계자 출처 magnitude 1이다.
`docs/specs/block-analysis-scoring.md`의 `g(1)=0` 규칙에 **따르는** 값이므로
현재 산식 결과는 올바르다. 다만 0은 제품 부재와 혼동되기 쉽다. 별도
`official_product_existence=CONFIRMED` 근거 필드와 `Product`의 독립 검증 준비도
(`UNCONFIRMED_INDEPENDENT`)를 구분하고, E5 점수 변경은 고정 평가 데이터 재검증
및 새 산식 버전 합의 후 진행하는 규칙 변경을 제안한다. 이 실행에서는 E5 점수·
정책·기본 모델을 변경하지 않았다.
