# LG 공개 기회도 O v2 — 2026-09-21

## 결론

이전 공개 O는 `경쟁 공백 70% + LG 인접성 30%`였다. 그래서 LG에 동일 기능이 이미
확인된 후보도 인접성만으로 15·30점을 받고, 완결된 공백도 85점에서 멈췄다. 이 값은
100점 척도의 사업 기회도로 해석하기 어려워 폐기한다.

v2는 LG 직접 일치가 없고 LG·고정 경쟁사 4개의 공개 검토가 모두 끝난 경우에만,
동일 기능이 확인된 경쟁사 비율을 O로 쓴다.

```text
O = competitorCapabilityCoverage
  = 같은 capability가 확인된 고정 경쟁사 수 / 4 × 100

LG 직접 일치 확인 = O 0
LG 또는 비교군 조사 미완결 = O null
```

`competitorGap=100`은 네 경쟁사 모두에 확인된 별도 이진 표식이고, 이때 O도 100이다.
`lgAdjacency`는 LG의 카테고리 인접성을 설명하는 문맥일 뿐 O에 가산하지 않는다.

## 저장된 검토 31건 재산정

- 점수 산출: 28건
- 조사 미완결로 null: 3건
- O=75: Philips Hue, SwitchBot Curtain
- O=50: Amazon Echo Show 8, Breville Oracle, Kärcher SC 2 EasyFix, Luffu Link
- O=25: Dyson Spot+Scrub, Ninja Foodi, Ninja SLUSHi, Ome Smart Knob, Xiaomi Dust Mite Vacuum Cleaner
- O=0: LG 직접 일치 또는 비교군 기능 미확인 17건
- O=100: 0건

O=100이 아직 없는 것은 상한선 문제가 아니라, 현재 저장된 검토에서 “LG에 동일 기능은
없고 고정 경쟁사 네 곳 모두에 해당 기능이 있다”는 조건을 충족한 사례가 없다는 의미다.

상세 결과는 [results.json](/Users/wingwogus/.codex/worktrees/80b1/PALGAM-AI/docs/research/lg-opportunity-o-v2-2026-09-21/results.json)에 보존한다. 이전 70:30 결과물은 provenance 스냅샷으로 유지하되, v2 Overall에는 사용하지 않는다.
