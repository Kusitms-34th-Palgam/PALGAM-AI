# 경쟁사 상대활동 조사 파일럿 — 2026-09-14

## 실행 범위

`frontier-results-20260911.md`의 17개 카드 전부를 대상으로
공식 제품 존재 여부와 비교군 적합성을 검토하고, 네이버 뉴스 활동량을 1차
수집했다. 특허와 공식 제품 존재값은 아직 모두 측정되지 않았으므로 이 문서의
뉴스 결과는 최종 3C 좌표가 아니라 단일축 파일럿이다.

## 비교군과 확인 결과

| 시드 | 고정 회사 세트 | 공식 제품/기능 확인 | 조사 상태 |
|---|---|---|---|
| Roborock Saros Z70 기계팔 청소기 | LG, Samsung, Roborock, Dreame | Roborock의 5축 기계팔 양산 제품 확인. LG R5는 로봇청소기 제품군 확인, 기계팔 동등 기능은 전체 카탈로그 재검토 전까지 미판정 | `PARTIAL` |
| Haier/Leader 3드럼 세탁기 | LG, Samsung, Haier/Leader, Midea | Leader 3드럼 세탁기 출시 확인. 나머지 3개사의 동등 기능은 전체 카탈로그 재검토 전까지 미판정 | `PARTIAL` |
| Neakasa 흡입 스티머 | LG, Samsung, Neakasa, Tineco | Neakasa Magic 1 출시와 LG Styler의 스팀 의류관리·핸디 스티머 확인 | `PARTIAL` |
| SwitchBot 기존 커튼 자동화 | LG, Samsung, SwitchBot, Aqara | SwitchBot Curtain 제품과 SmartThings 연동 확인. LG·Aqara의 물리 커튼 구동 제품은 전체 카탈로그 재검토 전까지 미판정 | `PARTIAL` |
| Ome Kitchen 스마트 손잡이 | LG, Samsung, Ome, GE Appliances | Ome Smart Knob 제품 확인. 나머지 회사의 동등한 조리기구 부착형 안전 자동화는 전체 카탈로그 재검토 전까지 미판정 | `PARTIAL` |

## 근거

- Roborock은 Saros Z70을 접이식 5축 기계팔이 탑재된 양산 로봇청소기로 소개한다. [Roborock 공식 제품](https://us.roborock.com/pages/roborock-saros-z70)
- Leader는 분리 세탁 수요를 겨냥한 3드럼 세탁기를 2025년 출시했다고 밝혔다. [Haier 공식 발표](https://www.haier.com/press-events/news/20250417_259930.shtml)
- Neakasa는 Magic 1 Vacuum Steamer를 CES 2025에서 공개했다. [Neakasa 공식 발표](https://neakasa.com/blogs/news-and-events/neakasa-debuts-the-revolutionary-neakasa-magic-1-vacuum-steamer-at-ces-2025)
- LG Styler는 스팀 의류관리와 일부 모델의 내장형 핸디 스티머를 제공한다. [LG Styler 공식 소개](https://www.lg.com/us/discover-lg-styler)
- SwitchBot Curtain은 SmartThings 연동을 문서화하고 있다. [SwitchBot 지원 문서](https://support.switch-bot.com/hc/en-us/articles/12881565557783-How-Does-SwitchBot-Work-with-SmartThings)
- Ome은 Smart Knob 제품을 판매한다. [Ome 공식 제품 목록](https://www.omekitchen.com/collections/all)

## insane-search 재검증 — 2026-09-14

설치된 `insane-search` 엔진의 일반 접근 체인을 세 공식 URL에 실행했다. 세 URL은
HTML 응답을 받았지만 자동 검증 셀렉터가 만족되지 않아 엔진은 정직하게
`must_invoke_playwright_mcp=true`를 반환했다. 스킬의 필수 브라우저 폴백으로 렌더된
공개 페이지 본문을 다시 확인했다.

- Roborock: Saros Z70이 2025년 1월 출시된 접이식 5축 기계팔 탑재 양산
  로봇청소기라는 제조사 설명을 확인했다.
- LG: Styler 제품군과 TrueSteam, 내장형 HandySteamer가 실제 공식 라인업에
  표시되는 것을 확인했다. 이는 흡입으로 옷감을 고정하는 Neakasa 기능과는
  동등 기능이 아니므로 해당 시드의 LG 제품값은 아직 확정하지 않는다.
- Neakasa: Magic 1 Vacuum Steamer의 2025년 1월 출시, 2300Pa 흡입으로 의류를
  고정하는 제조사 설명, 공식 제품 링크를 확인했다.

제조사 페이지는 제품 존재·기능 주장 확인에는 쓸 수 있지만 특허 수, 뉴스 수,
독립 성능 증거로 승격하지 않는다.

## 좌표 산출 결과

최종 3C `READY` 좌표는 여전히 **0개**다. 특허와 공식 제품 존재값이 없기
때문이다. 다만 뉴스 단일축 파일럿은 아래와 같이 계산했다.

## 네이버 뉴스 단일축 실행 — 2026-09-14

- 고정 비교군: LG전자·삼성전자·다이슨·샤오미.
- 질의: `회사명 + 시드 기능 키워드`.
- 기간: 실행 시점 기준 최근 365일.
- 수집: NAVER API HUB 뉴스 검색 API를 최신순으로 최대 500행까지 요청하고,
  원문 URL과 정규화 제목 쌍으로 중복을 제거했다.
- 한도: 뉴스 검색은 하루 25,000회, 이번 실행은 68개 회사-시드 질의를 사용했다.
- 결과 원본: git 제외 실행 파일
  `data/research/competitive-positioning/naver-news-pilot-20260914.json`.

뉴스 축 좌표는 아래처럼 해석한다. X는 경쟁사 3개 뉴스 합을 17개 배치의
P95(270건)로 로그 정규화한 `경쟁사 뉴스 활동도`, Y는 경쟁사 평균 대비 LG의
`뉴스 결핍`이다. X가 25 미만이면 시장 저활동으로 Y를 표시하지 않는다.

| 시드 | LG 뉴스 | 경쟁사 3사 뉴스 합 | 뉴스 X | 뉴스 Y | 판정 |
|---|---:|---:|---:|---:|---|
| Haier/Leader 3드럼 세탁기 | 363 | 213 | 95.78 | 0.00 | LG 결핍 아님 |
| 모자 전용 관리 기기 | 11 | 24 | 57.50 | 0.00 | LG 결핍 아님 |
| SwitchBot 기존 커튼 자동화 | 53 | 270 | 100.00 | 41.11 | 추가 검증 우선 |
| Ninja SLUSHi 계열 냉동 음료 | 4 | 6 | 34.76 | 0.00 | LG 결핍 아님 |
| Breville Oracle 커피 자동화 | 10 | 23 | 56.77 | 0.00 | LG 결핍 아님 |
| Luffu Link 돌봄 웨어러블 | 32 | 241 | 98.04 | 60.17 | 추가 검증 최우선 |
| Womp 3D 취향 물건 제작 | 7 | 54 | 71.53 | 61.11 | 비교군·가전 적합성 재정의 |
| 나머지 9개 | 0~134 | 0~3 | 0.00~24.75 | 미표시 | `LOW_ACTIVITY` |

`커튼 자동화`, `돌봄 웨어러블`의 Y는 “LG가 해당 제품을 만들지 않는다”는 결론이
아니다. 정해진 네이버 뉴스 질의에서 경쟁사 평균보다 LG 관련 보도가 적었다는
재현 가능한 관측값이다. 이어서 KIPRIS 특허와 공식 제품 관측이 모두 채워져야
최종 포지셔닝맵 화이트스페이스로 승격할 수 있다. 이 좌표를 서로 곱한 단일
순위 점수는 만들지 않는다. 시드의 `overall`/`direct_overall`은 근거 판독 기반
Demand·Market 산식으로 독립 계산하며, 경쟁사 활동은 그 점수에 합산하지 않는다.

다음 실행은 KIPRIS Plus 승인 후 각 회사별 별칭과 키워드로 최근 3년 특허를
수집하고, 공식 라인업 존재값을 채워 `competitive-positioning.md`의 최종 X/Y를
확정하는 것이다.
