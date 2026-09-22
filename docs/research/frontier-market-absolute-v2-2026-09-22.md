# 시장성 M 결과 — absolute-v2 (2026-09-22)

## 왜 바꿨나

`absolute-v1`은 M에 `product_signal_score`를 0.30 비중으로 넣었다. 이 값은 모델명을 언급한
독립 원문 문서 수다. 문서 수는 시장 규모가 아니라 관심도이며, 고객 근거 E5의 `관심 신호`
축이 이미 같은 것을 측정한다. 같은 저장소가 뉴스 활동 공백을 폐기한 것과 같은 함정이다.
그래서 M에서 제거했다.

부수 효과로 결측이 크게 줄었다. v1에서 `partial`이던 프론티어 시드 11건 중 9건이 점수를
얻었다. 제품별 언급 문서가 적은 신제품이 시장 규모와 무관하게 벌점을 받던 문제가 사라졌다.

BE `docs/specs/blocks-api.md`는 이미 세 항목 0.50/0.25/0.25 배분을 계약으로 두고 있었다.
v2는 AI 쪽을 그 배분으로 되돌려 BE와 AI의 M 정의를 일치시킨다.

## 산식

```text
M = 0.50 × market_size_score
  + 0.25 × recent_growth_score
  + 0.25 × forecast_growth_score
```

구간표와 결측 규칙은 `docs/specs/market-evidence-scoring.md`에 있다. 세 입력 중 하나라도
없으면 M은 `null`이고 사유를 보존한다. 0이나 50으로 대치하지 않는다.

## 재현 입력

| 입력 | 경로 |
|---|---|
| 프론티어 시장 관측 원문 | `data/2026-09-20/frontier-product-evidence-20260920-02/market-context-pages/` |
| 프론티어 관측·점수 v3 | 같은 디렉터리 `frontier-market-observations-v3.json`, `frontier-market-provisional-scores-v3.json` |
| legacy 시장 원문 재수집 | `data/2026-09-22/legacy-market-recollect-20260922-01/` |
| legacy 관측·점수 v3 | `data/2026-09-22/legacy-market-provisional-scores-20260922-01/` |
| 생산기 | `scripts/build_frontier_market_provisional_scores.py`, `scripts/build_legacy_market_provisional_scores.py` |

원문 체크포인트는 공개 원문을 담으므로 Git에 저장하지 않는다. 이 문서는 그 체크포인트에서
재생성할 수 있는 결과 요약이다.

## 프론티어 결과 (26/36 채점)

| 시드 | M | 범위 | 규모점 | 최근성장점 | 전망성장점 | 시장 문맥 원문 |
|---|---:|---|---:|---:|---:|---|
| philips hue | 100.0 | ADJACENT | 100.0 | 100.0 | 100.0 | fortunebusinessinsights.com |
| switchbot curtain 3 | 100.0 | ADJACENT | 100.0 | 100.0 | 100.0 | fortunebusinessinsights.com |
| apple vision air | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| apple watch series 11 | 90.0 | ADJACENT | 100.0 | 80.0 | 80.0 | grandviewresearch.com |
| dreame l20 ultra | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| dyson 360 vis nav | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| ecovacs deebot n50 pro omni | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| oura ring 4 | 90.0 | ADJACENT | 100.0 | 80.0 | 80.0 | grandviewresearch.com |
| roborock q7b | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| roborock saros 10r | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| roborock saros z70 | 90.0 | DIRECT | 80.0 | 100.0 | 100.0 | grandviewresearch.com |
| apple tv | 80.0 | ADJACENT | 80.0 | 80.0 | 80.0 | fortunebusinessinsights.com |
| dyson v12s detect slim | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| dyson v15 detect | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| shark hv302 rocket pet | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| shark powerdetect cordless stick vacuum | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| shark powerpro pet | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| shark rocket pet corded stick vacuum | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| shark rotator powered lift-away truepet nv752 | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| shark wandvac | 72.5 | DIRECT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| xiaomi dust mite vacuum cleaner | 72.5 | ADJACENT | 80.0 | 65.0 | 65.0 | grandviewresearch.com |
| dreame pocket neo | 65.0 | DIRECT | 65.0 | 65.0 | 65.0 | grandviewresearch.com |
| instant pot duo | 62.5 | ADJACENT | 80.0 | 45.0 | 45.0 | grandviewresearch.com |
| ninja foodi 6-in-1 indoor | 62.5 | ADJACENT | 80.0 | 45.0 | 45.0 | grandviewresearch.com |
| philips ac0920 | 62.5 | DIRECT | 80.0 | 45.0 | 45.0 | grandviewresearch.com |
| xiaomi mijia smart air purifier 6 | 62.5 | DIRECT | 80.0 | 45.0 | 45.0 | grandviewresearch.com |

## legacy 결과 (8/14 채점)

| 시드 | M | 범위 | 규모점 | 최근성장점 | 전망성장점 |
|---|---:|---|---:|---:|---:|
| haier-leader-3drum | 67.5 | ADJACENT | 80.0 | 45.0 | 65.0 |
| roborock-saros-z70 | 65.0 | ADJACENT | 50.0 | 80.0 | 80.0 |
| hat-care-device | 62.5 | ADJACENT | 80.0 | 45.0 | 45.0 |
| tech-cybot-key-holder | 57.5 | ADJACENT | 35.0 | 80.0 | 80.0 |
| veilexor-bucket-washer | 50.0 | ADJACENT | 35.0 | 65.0 | 65.0 |
| breville-oracle | 47.5 | ADJACENT | 50.0 | 45.0 | 45.0 |
| neakasa-vacuum-steamer | 40.0 | ADJACENT | 35.0 | 45.0 | 45.0 |
| ninja-slushi | 40.0 | ADJACENT | 35.0 | 45.0 | 45.0 |

## 채점되지 않은 시드

| 시드 | 사유 |
|---|---|
| amazon echo show 8 | 같은 taxonomy 관측이 여러 출처로 갈려 한 정의에서 최근·전망 성장을 못 채웠다 |
| dyson spot+scrub, karcher sc 2 easyfix | 정규화 가능한 시장 관측이 없다 |
| anker prime 300w, ikea besta/billy/havsta/ivar/veddinge, lg scalgo O | 시장 문맥 미해결 |
| luffu-link, ome-smart-knob, sneaker-washer, switchbot-curtain, virtual-window-projector, womp-3d | 원문은 있으나 발행처가 B 등급 허용목록 밖이다 |

## 남은 결정

legacy 6건은 원문에 전역 정의·기준연도·금액이 인쇄돼 있는데도 발행처 이름 때문에 C로 분류돼
점수를 못 받았다. 스펙의 B 정의는 정의·지역·연도가 공개된 리서치 요약이므로, 판정 근거를
발행처가 아니라 원문의 공개 여부로 옮기는 것이 맞다. 이번 적재는 그 6건을 `partial`로 남기고
등급 판정 정비는 별도 변경으로 진행한다.

## 해석 경계

- M은 제품 종합 잠정평가(E5·M·O 평균)의 한 구성요소다. E5나 O가 없으면 Overall은 `null`이다.
- `block_analysis.overall_score`는 5축 조사 우선순위 내부 지표이며 이 값과 섞지 않는다.
- 서로 다른 지역·통화·기준연도·시장 정의는 비교하거나 환산하지 않는다.
- v1과 v2는 한 순위로 섞지 않는다. v2에서는 `current_overall`만 쓴다.

출처: `docs/specs/market-evidence-scoring.md`, `docs/research/scoring-method-bakeoff-2026-09-18/findings.md`

