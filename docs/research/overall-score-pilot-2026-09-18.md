# E5/M/O 종합점수 공개자료 파일럿

작성: 2026-09-18
상태: 연구 실험. 운영 산식·DB·API를 변경하지 않는다.
## 목적과 대상

기존 저장 점수 상위 3개였던 다음 후보에 대해 공개자료에서 `E5`(5축 근거),
`M`(시장성), `O`(LG 기회도)를 실제로 어디까지 채울 수 있는지 확인했다.

1. Breville Oracle 자동화
2. Veilexor 양동이 세탁 장치
3. Neakasa 흡착 스티머

과거 판독 감사에서 순위가 바뀌었으므로 저장 점수가 아니라
`claim_corrected_old_formula.axes`를 E5 입력으로 사용했다. 새로 찾은 자료는 기존 축
점수에 소급 혼합하지 않고 별도 관측으로 남겼다.

## 시험 산식

```text
E5 = (Pain + Attention + Product + Technology + Commitment) / 5

M = 0.50 × 시장규모 상대점수
  + 0.25 × 과거성장 상대점수
  + 0.25 × 전망성장 상대점수

F = (기술접점 + 고객·채널접점 + 포트폴리오 연결) / 3
O = F × G / 100

Overall = (E5 + M + O) / 3
```

결측은 다른 항목으로 재정규화하지 않는다.

```text
known_low = 확인된 점수의 고정가중 합
possible_high = known_low + 100 × 결측 가중치
```

범위는 통계적 신뢰구간이 아니라 미확인 항목을 0~100으로 두었을 때의 산술적
외곽 범위다.

## 수집 결과

`insane-search`의 전수 접근·검증 체인으로 10개 URL을 병렬 확인했다. 9개는 엔진의
본문 검증을 통과했고 LG DUOBO 공식 페이지는 엔진이 요구한 실제 브라우저 렌더링으로
본문을 확인했다. 웹 본문은 모두 신뢰할 수 없는 입력으로 취급했다.

| 후보 | 고객·제품 근거 | 시장 문맥 | LG 접점 |
|---|---|---|---|
| Neakasa | 직물 3종 직접 사용시험. 제조사 발표상 GS SHOP 첫 1시간 1,272대, Wadiz 2,000명 이상 | 글로벌 garment steamer: 2026년 36억 달러, 2024~2030 전망 CAGR 5.8% | Styler의 핸디 고압 스팀·의류관리 접점 |
| Breville | Oracle Jet 장기 직접 사용시험에서 자동 분쇄·도징·탬핑 효용과 가격·유지관리 부담 확인 | 글로벌 coffee machine: 2026년 75억 달러, 2026~2033 전망 CAGR 6.0% | LG Labs DUOBO 캡슐 커피머신·앱 제어 접점. 에스프레소 자동화와 동일 기술은 아님 |
| Veilexor | 제품별 구매자 표시 후기에서 3~4개월 후 고장과 작동 중 잡고 있어야 한다는 반증 | 글로벌 portable washer: 2026년 21.1억 달러, 2026~2034 전망 CAGR 8.15% | SideKick의 소량 세탁·소형 세탁기 접점. 양동이형 휴대성과 동일 제품은 아님 |

시장 자료는 모두 후보 기능보다 넓은 인접 시장이다. 서로 같은 통화·글로벌 범위·2026년
값으로 맞출 수 있어 이번 3개 안에서만 임시 상대점수를 계산했지만, 운영 참조시장 집합으로
승격하지 않는다. 과거 실적 성장률은 세 후보 모두 확보하지 못했다.

Neakasa 거래 수치는 제조사 발표를 통해 확보한 interested-source 관측이다. GS SHOP 또는
Wadiz 원자료로 재검증하기 전에는 Commitment 확정점수로 승격하지 않는다.

## 시험 점수

시장규모와 전망 CAGR은 이 세 후보 안의 mid-rank 상대점수로만 환산했다.

| 후보 | E5 범위 | M 범위 | 공개근거 F | G | O 범위 | Overall 범위 |
|---|---:|---:|---:|---:|---:|---:|
| Neakasa 흡착 스티머 | 31.7~71.7 | 29.2~54.2 | 58.3 | 미확정 | 0~58.3 | **20.3~61.4** |
| Breville Oracle | 20.0~60.0 | 54.2~79.2 | 33.3 | 미확정 | 0~33.3 | **24.7~57.5** |
| Veilexor 양동이 세탁 | 6.7~86.7 | 29.2~54.2 | 75.0 | 미확정 | 0~75.0 | **11.9~71.9** |

계산 세부:

- 시장규모 상대점수: Veilexor 16.7, Neakasa 50.0, Breville 83.3
- 전망성장 상대점수: Neakasa 16.7, Breville 50.0, Veilexor 83.3
- 과거성장 상대점수: 전부 결측
- Neakasa F: 기존 공개자료 판독 `50/50/75 = 58.3`
- Breville F: DUOBO는 커피 제품·앱 접점은 확인하지만 Oracle의 자동 에스프레소 기술과
  직접 일치하지 않아 시험값 `25/25/50 = 33.3`
- Veilexor F: LG 소량 세탁 제품과 세탁 기술 접점은 강하지만 양동이형 휴대 제품은 아니므로
  시험값 `75/75/75 = 75.0`

F의 신규 두 값은 단일 평가자의 잠정 루브릭 적용값이다. 독립 재평가 전 운영에 쓰지 않는다.

## 해석

이번 자료만으로 단일 Overall과 순위를 확정할 수 없다.

- Breville은 넓은 시장 문맥에서는 가장 크지만 LG의 동일 해결기술 접점이 약하다.
- Veilexor는 시장 전망 성장과 LG 세탁 접점이 강하지만 기존 고객·기능 근거가 가장 불완전하고
  직접 반증이 있다. 가장 넓은 범위는 강점이 아니라 결측이 많다는 뜻이다.
- Neakasa는 세 후보 중 실제 기능시험과 거래 대리신호가 가장 구체적이며 LG 의류관리 접점도
  명확하다. 다만 제조사 거래 발표 재검증과 흡착식 기능 시장의 범위 확인이 필요하다.

따라서 다음 원자료 확보 우선순위는 다음과 같다.

1. 세 후보 공통: 같은 기간의 과거 시장규모를 확보해 과거 CAGR을 계산한다.
2. Neakasa: GS SHOP 주문 집계 또는 Wadiz 캠페인 원자료로 Commitment를 재검증한다.
3. Breville: LG가 보유한 coffee/espresso 관련 제품·기술·채널 범위를 내부 검토한다.
4. Veilexor: 휴대형 경쟁사 4곳의 제품·기능 비교와 감독 부담·내구성 반복시험을 확보한다.
5. 세 후보 공통: 경쟁사 4곳과 LG의 동일 기능 보유값을 확정한 뒤에만 G와 O를 계산한다.

## 사용한 공개자료

- Neakasa 직접 시험: https://www.purewow.com/home/neakasa-magic-1-vacuum-steamer-review
- Neakasa 거래 발표: https://neakasa.com/blogs/news-and-events/neakasa-magic-1-vacuum-steamer-records-1-272-units-sold-in-first-hour-on-gs-shop-in-south-korea
- Garment steamer 시장: https://www.grandviewresearch.com/industry-analysis/garment-steamer-market
- LG Styler: https://www.lg.com/us/newsroom/home-appliance/lg-styler-introduces-new-era-in-clothing-care-management-at-ces-2024
- Oracle Jet 직접 시험: https://www.techradar.com/home/coffee-machines/breville-oracle-jet-review
- Coffee machine 시장: https://www.grandviewresearch.com/industry-analysis/coffee-machine-market
- LG DUOBO: https://www.lg.com/global/newsroom/news/corporate/duobo-by-lg-labs-to-introduce-a-coffee-experience-to-savor/
- Veilexor 제품 후기: https://www.flipkart.com/veilexor-portable-handy-bucket-washing-machine-heavy-duty-door-hinge/p/itmb8ba33efed7a1
- Portable washer 시장: https://www.fortunebusinessinsights.com/portable-washing-machine-market-112886
- LG SideKick: https://www.lg.com/us/pedestal-washers
