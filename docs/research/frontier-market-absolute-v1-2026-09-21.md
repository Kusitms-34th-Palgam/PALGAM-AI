# 프론티어 시드 절대 시장성 M 결과 — 2026-09-21

## 실행 범위와 재현 입력

- 입력: 2026-09-20 동결 프론티어의 식별 제품·모델 36개
- 원문 체크포인트: `data/2026-09-20/frontier-product-evidence-20260920-02/`
- 결과: `frontier-market-provisional-scores-v2.json`
- 산식 버전: `absolute-v1`
- 외부 원문 수집: `insane-search` 엔진만 사용

원문 체크포인트에는 공개 원문이 포함되므로 Git에는 저장하지 않는다. 이 기록은 해당
체크포인트를 재생성·감사할 수 있는 결과 요약이다.

## 산식

```text
M = 0.30 × market_size_score
  + 0.20 × recent_growth_score
  + 0.20 × forecast_growth_score
  + 0.30 × product_signal_score
```

시장의 규모·성장 관측은 제품 taxonomy의 공개 시장 문맥이고, `product_signal_score`는
제품명을 직접 언급하는 독립 원문 출처 수의 고정 신호다. 이는 판매량·수요 추정이 아니다.
필수 입력 하나라도 없으면 점수를 대치하지 않고 `partial` 또는 `unresolved`로 보존한다.

## 자동 잠정 결과

| 시드 | M | 범위 | 제품별 독립 출처 수 | 시장 문맥 원문 |
|---|---:|---|---:|---|
| Philips Hue | 100.0 | 인접 | 25 | Fortune Business Insights — Smart Home Market |
| Apple Watch Series 11 | 92.0 | 인접 | 20 | Grand View Research — Wearable Technology Market |
| Dreame L20 Ultra | 86.5 | 직접 | 19 | Grand View Research — Robotic Vacuum Cleaner Market |
| Dyson 360 Vis Nav | 86.5 | 직접 | 12 | Grand View Research — Robotic Vacuum Cleaner Market |
| Roborock Saros 10R | 86.5 | 직접 | 8 | Grand View Research — Robotic Vacuum Cleaner Market |
| Roborock Saros Z70 | 86.5 | 직접 | 17 | Grand View Research — Robotic Vacuum Cleaner Market |
| Apple TV | 86.0 | 인접 | 48 | Fortune Business Insights — Streaming Media Devices Market |
| SwitchBot Curtain 3 | 85.0 | 인접 | 6 | Fortune Business Insights — Smart Home Market |
| Oura Ring 4 | 84.5 | 인접 | 16 | Grand View Research — Wearable Technology Market |
| Dyson V12s Detect Slim | 72.5 | 직접 | 10 | Grand View Research — Vacuum Cleaner Market |
| Dyson V15 Detect | 72.5 | 직접 | 16 | Grand View Research — Vacuum Cleaner Market |
| Apple Vision Air | 71.5 | 직접 | 1 | Grand View Research — Augmented Reality Headsets Market |
| Roborock Q7B | 71.5 | 직접 | 1 | Grand View Research — Robotic Vacuum Cleaner Market |
| Shark Wandvac | 65.0 | 직접 | 5 | Grand View Research — Vacuum Cleaner Market |
| Xiaomi Dust Mite Vacuum Cleaner | 65.0 | 인접 | 3 | Grand View Research — Vacuum Cleaner Market |
| Instant Pot Duo | 64.5 | 인접 | 12 | Grand View Research — Small Kitchen Appliances Market |
| Dreame Pocket Neo | 53.0 | 직접 | 1 | Grand View Research — Hair Dryer Market |

## 결측 상태

- `partial` 11개: 시장 문맥은 있지만 제품별 독립 신호, 최근 성장 또는 A/B 출처가 부족하다.
- `unresolved` 8개: 수집된 원문만으로 신뢰 가능한 시장 관측을 정규화하지 못했다.
- 이 19개는 0점·50점·동일 카테고리 점수로 대치하지 않았다.

## 해석 경계

- 이 M은 제품 종합 잠정평가(E·M·O)의 한 구성요소다. E와 O가 없으면 제품 Overall은 null이다.
- `block_analysis.overall_score`는 기존 5축 조사 우선순위 내부 지표로 유지한다.
- 경쟁사 포지셔닝은 상대 좌표로 별도 표시하며 M 또는 제품 Overall에 합산하지 않는다.
