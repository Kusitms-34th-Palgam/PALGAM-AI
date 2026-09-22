# E5 축 coverage 확장 결과 (2026-09-23)

## 결론

전체 36시드에서 **측정된 축 수를 늘리는 것**을 목표로 네 가지를 함께 적용했다.

1. 구조화 Product·Technology의 결정론적 판독
2. 검증된 리뷰 레코드 신원 결속을 통한 Pain·Commitment 판독
3. 보조 점수 `coverageAdjustedE5` 추가
4. wave 기반 정확 모델 원문 추가 수집

precision 1.0, hard-guard 실패 0, strict E5 의미, PALGAM-BE dev 계약은 모두 유지했다.

- 최종 실행: `data/2026-09-23/emo-e5-policy-wave-all-36-20260923-02`
- 원문 run: `data/2026-09-23/emo-e5-wave-originals-20260923-02`
- shared contexts/proposals: 1,326
- proposal SHA-256: `60415970c20d2a9fd0dd0ecdb12845e9934383931f5331ef2b23f872a223194c`
- production DB 실행·BE 변경·runtime 기본 policy 변경: 없음

## 정책 지표 변화

비교 기준은 2026-09-22 `emo-e5-policy-insane-search-paired-20260922-01`이다.

| 정책 | 채택 판단 | 측정 축 합계 | 점수 보유 시드 | complete E5 | precision | recall | hard guard |
|---|---:|---:|---:|---:|---:|---:|---:|
| strict-v2 | 92 → **131** | 49 | 7 → **19** | 1 | 1.0 | 0.7692 | 0 |
| document-fallback-v2 | 183 → **222** | 58 | 13 → **22** | 1 | 1.0 | 0.8462 | 0 |
| attention-signal-v2 | 185 → **224** | 59 | 13 → **22** | 2 | 1.0 | 0.8462 | 0 |
| broad-evidence-v2 | 185 → **224** | 61 | 15 → **22** | 2 | 1.0 | 0.8462 | 0 |

`attention-signal-v2` 축별 평가 시드는 다음과 같이 늘었다.

```text
Pain 7 → 7
Attention 3 → 14
Product 9 → 20
Technology 12 → 14
Commitment 4 → 4
```

평가된 시드 수는 13개에서 **22개**가 됐다. strict complete E5는 2개로 변함이 없다. Pain과 Commitment는 거의 늘지 않았는데, 이는 구조화 리뷰 본문이 있는 문서가 아직 소수이기 때문이다.

## attention-signal-v2 최종 점수

`obs`는 확인된 축 평균, `cov`는 `sum(확인 축)/5`다. `cov`는 보조 비교용이며 확인된 E5가 아니다.

| 후보 | strict | obs | 확인 | cov | 누락 축 |
|---|---:|---:|---:|---:|---|
| Apple TV | — | 96.35 | 4/5 | 77.08 | Attention |
| Philips Hue | **76.67** | 76.67 | 5/5 | 76.67 | — |
| Dyson 360 Vis Nav | **58.75** | 58.75 | 5/5 | 58.75 | — |
| Dyson V15 Detect | — | 65.11 | 4/5 | 52.09 | Pain |
| SwitchBot Curtain 3 | — | 56.25 | 4/5 | 45.00 | Commitment |
| Roborock Saros 10R | — | 69.45 | 3/5 | 41.67 | Attention, Commitment |
| Shark WANDVAC | — | 56.94 | 3/5 | 34.16 | Attention, Commitment |
| Dyson Spot+Scrub | — | 50.00 | 3/5 | 30.00 | Pain, Commitment |
| Ninja Foodi 6-in-1 | — | 50.00 | 3/5 | 30.00 | Pain, Commitment |
| Shark PowerDetect Cordless | — | 50.00 | 3/5 | 30.00 | Pain, Commitment |
| Oura Ring 4 | — | 38.89 | 3/5 | 23.33 | Pain, Commitment |
| Xiaomi Dust Mite Vacuum | — | 58.33 | 2/5 | 23.33 | Pain, Attention, Commitment |
| Amazon Echo Show 8 | — | 50.00 | 2/5 | 20.00 | Pain, Technology, Commitment |
| Anker Prime 300W | — | 50.00 | 2/5 | 20.00 | Pain, Technology, Commitment |
| Instant Pot Duo | — | 50.00 | 2/5 | 20.00 | Pain, Technology, Commitment |
| Roborock Saros Z70 | — | 50.00 | 2/5 | 20.00 | Pain, Technology, Commitment |
| Shark Rotator TruePet NV752 | — | 50.00 | 2/5 | 20.00 | Pain, Technology, Commitment |
| Kärcher SC 2 EasyFix | — | 33.33 | 2/5 | 13.33 | Pain, Attention, Commitment |
| Shark HV302 Rocket Pet | — | 33.33 | 2/5 | 13.33 | Pain, Technology, Commitment |
| IKEA HAVSTA | — | 33.33 | 1/5 | 6.67 | Pain, Attention, Product, Commitment |
| Apple Vision Air | — | 16.67 | 1/5 | 3.33 | Attention, Product, Technology, Commitment |
| Dreame L20 Ultra | — | 0.00 | 1/5 | 0.00 | Pain, Attention, Technology, Commitment |

나머지 14개 시드는 채택된 축이 없어 `UNASSESSED/null`이다. Dreame L20 Ultra의 Product `0.00`은 근거가 없다는 뜻이 아니라, 공식 브랜드 페이지 한 곳만 지지 근거여서 독립 출처 요건에서 0점이 된 결과다.

## 구현 변경

| 커밋 | 내용 |
|---|---|
| `1885881` | 구조화 Product·Technology 결정론 판독 |
| `f9c4605` | 교체부품·호환 액세서리 listing 제품 귀속 차단 |
| `96aaf87` | 검증된 리뷰 레코드 신원 결속 및 현재·진행형 사용 표현 인식 |
| `11ba8e6` | 동일 identity의 모든 반복 레코드에서 fact 판독 |
| `feab97d` | `coverage_adjusted_customer_evidence_score` 추가 |
| `b75f51e` | `TruePet` / `True Pet` 같은 구분자 표기 차이 허용 |
| `afa2eec` | pipeline spec에 결정론 축과 리뷰 결속 규칙 기록 |
| `8eb0834` | 구조화 재생 추출 memoize |
| `d27b69d` | 문서 크기 상한과 payload 상한 분리 |

### 유지된 fail-closed 규칙

- 정확한 후보 identity와 단일 제품 레코드만 귀속
- 양수·유한 review count만 Attention, rating-only는 거절
- 빈 값·null·홍보 문구만 있는 availability/spec은 근거 아님
- 서로 충돌하는 review count는 거절
- provenance 누락·변조, hash/path/excerpt 불일치는 거절
- Apple TV 서비스/하드웨어 분리, 모호 모델, 인접 제품 전이 차단
- 리뷰 판독은 계속 Luna와 policy가 의미를 소유

## 신규 수집 원문

| 후보 | 출처 | 확인된 정량 신호 |
|---|---|---:|
| Shark PowerDetect Cordless | Best Buy | 623 reviews |
| Ninja Foodi 6-in-1 | Best Buy | 917 reviews |
| SwitchBot Curtain 3 | SwitchBot US | 219 reviews, 4.78 |
| Oura Ring 4 | Oura | 4,680 reviews, 4.7 |
| Shark Rotator NV752 | Walmart | 84 reviews |
| Anker Prime 300W | Best Buy | 11 reviews |
| Dreame L20 Ultra | Dreame Global | 제품 레코드만 |

Philips AC0920, ECOVACS DEEBOT N50 Pro Omni, Dyson V12s Detect Slim은 원문 fetch가 실패했고, Xiaomi Mijia, Apple Watch Series 11, Roborock Q7B는 정확 모델 구조화 레코드를 찾지 못했다. 인접 모델로 대체하지 않았다.

## 검증

- `uv run pytest` — **531 passed**
- `uv run ruff check src scripts/run_issue_31_policy_experiment.py tests` — 통과
- `git diff --check` — 통과
- precision fixture — precision 1.0, hard-guard 실패 0
- BE 저장소는 `b91e3b6` 이후 변경 없음

## 남은 한계

- Pain과 Commitment는 구조화 리뷰 본문이 있는 문서에서만 늘어난다. 현재 그런 문서는 소수다.
- IKEA 가구, LG 세정제처럼 축 적용 자체가 애매한 후보는 수집으로 해결되지 않는다. 축 적용 가능성 계약이 별도로 필요하다.
- `coverageAdjustedE5`는 보조 지표이며 strict E5, `currentOverall`, BE 적재, canonical ranking을 바꾸지 않는다.
