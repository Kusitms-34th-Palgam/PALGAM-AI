# 미해결 시드 병렬 수집 가능성 점검 — 2026-09-22

## 결론

Autoresearch 기반의 미해결 시드 보강은 **가능**하다. 다만 이번 패스는 결론을 낼 수 없었다. 스마트홈·웨어러블, 로봇·바닥청소, 가구·주방, Shark 정확 모델의 네 병렬 조사 워커가 모두 실패했고, 보존되어 재사용 가능한 조사 결과가 남지 않았다. 이는 해당 시드에 근거가 없다는 판정이 아니라 수집 실행 및 원문 접근 실패다.

직접 현재 웹 발견은 아래의 정확 모델별 소매점 리뷰 페이지와 Attention 정량 신호 후보를 찾았으나, 원문을 보존·검증하지 못한 **발견 리드**일 뿐이다. 특히 시험한 Best Buy 원본 페이지 네 개(Echo Show 8, Dyson Spot+Scrub Ai DR30, Roborock Saros Z70, Instant Pot Duo)는 직접 fetch에 실패했다. 따라서 아래 수치와 페이지는 채택 근거가 아니며, E5·Attention 또는 어떤 점수도 변경하지 않는다.

| 후보(정확 모델 주의) | 발견 리드(당시 검색 스니펫) | 원본 페이지 |
|---|---|---|
| Amazon Echo Show 8 newest model, 모델 `B0DC8ZMR1P`, Best Buy SKU `6642855` | Best Buy 4.8 / 160 | [Best Buy](https://www.bestbuy.com/product/amazon-echo-show-8-newest-model-vibrant-hd-8-7-display-with-spatial-audio-designed-for-alexa-graphite/6642855) |
| Dyson Spot+Scrub Ai DR30 — Best Buy 표기는 모델 `586179-01`, SKU `6671957` | Best Buy 3.9 / 58 | [Best Buy](https://www.bestbuy.com/product/dyson-spot-scrub-ai-wet-and-dry-robot-vacuum-matched-black-blue/J3ZCSY2QPG) |
| Roborock Saros Z70 — 기계팔(OmniGrip) 모델, 다른 Saros 계열과 혼합 금지 | Best Buy 3.5 / 15 | [Best Buy](https://www.bestbuy.com/product/roborock-saros-z70-robot-vacuum-with-omnigrip-mechanical-silver/6630910) |
| Shark Rocket Pet `HV302` (Orange) — 다른 Rocket/Wandvac 변형과 혼합 금지 | Walmart 4.3 / 391 | [Walmart](https://www.walmart.com/ip/47318299) |
| Instant Pot Duo `IP-DUO60` 계열 — Best Buy 표기는 SKU `5913200`; 정확한 용량·변형 확인 필요 | Best Buy 4.8 / 558 | [Best Buy](https://www.bestbuy.com/product/instant-pot-6-quart-duo-7-in-1-electric-pressure-cooker-silver-brushed-stainless-steel/J3RK3ZJ866) |

평점·리뷰 수는 검색 시점의 스니펫 값이라 변동 가능하며, 제품군·SKU·색상·세대가 일치한다는 원문 검증 전에는 정확 모델 귀속을 주장하지 않는다. 위 Best Buy 리드 네 개는 fetch 실패로 본문, 수집시각, 응답 상태, 콘텐츠 해시가 없다. Shark Walmart 리드도 이번 패스에서 저장·검증하지 않았으므로 동일하게 미채택이다.

## 재개 가능한 다음 수집 배치

1. 기존 candidate-axis manifest를 입력으로 고정하고, 후보 ID·축(우선 Attention)·정확 모델/SKU·원본 URL을 명시한 새 배치를 만든다. 기존 manifest를 넓히거나 후보를 추정으로 합치지 않는다.
2. 브라우저로 렌더링된 소매점 페이지를 확인하고, 가능하면 소매점의 공개 JSON/XHR 또는 다른 원본 endpoint를 찾아 응답 원문을 수집한다. 페이지 HTML fetch 실패를 근거 부재로 해석하지 않는다.
3. 각 응답에 원본 URL, 수집시각, 상태, 정확 모델 귀속 근거, 원문 SHA-256을 기록한다. 보존·hash 검증이 안 된 결과는 `failed` 또는 `partial`로 남기고 판독 입력에서 제외한다. 해시를 추정하거나 이 문서에 만들어 넣지 않는다.
4. append-only 새 output run으로만 저장하고, 기존 source run과 runtime artifact는 변경하지 않는다. 수집 뒤 저장 근거 판독과 policy replay를 별도 실행하며, 모델 불일치·축 귀속 불명확·정량값 부재는 `UNASSESSED`/미채택으로 유지한다.

이 계약은 [근거 기반 엔티티·트렌드 분석 파이프라인](../specs/evidence-analysis-pipeline.md)의 manifest, 원본 보존, append-only 실행 경계와 [내부 E5 점수 진화 계획](../specs/e5-internal-score-evolution.md)의 null/점수 경계를 따른다. 전체 실행의 입력·artifact 기준은 [E5 전체 36시드 재판독 결과](e5-policy-all-seed-experiment-2026-09-22.md)를 따른다.

## 변경 경계

이번 기록은 문서만 변경한다. 점수, runtime artifact, PALGAM-BE 계약, DB, SQL, API, 수집 실행 결과는 변경하지 않았다.
