# LG·경쟁 공개근거 체크포인트 — 2026-09-21

## 범위

비교 가능한 14개 시드를 대상으로, LG와 고정 경쟁사 4개 비교군의 공식 원문을
`insane-search` 경로로 수집하고 URL·수집 시각·문서 해시·검토 버전을 보존했다.
원문 전체와 검토 산출물은 Git 제외 데이터 디렉터리에 저장했다.

## 수집 결과

| 후보 | 배치 | 공식 원문 | 기회도 검토 상태 |
|---|---:|---:|---|
| Roborock Saros Z70 기계팔 청소기 | 02 | 5/5 수집 | `UNKNOWN`, gap null |
| Haier/Leader 3드럼 세탁기 | 05 | 5/5 수집 | `UNKNOWN`, gap null |
| Ome Smart Knob 2.0 교체형 노브 안전 기능 | 07 | 5/5 수집 | `PROVISIONAL_GAP`, gap 100, 공개 O 85 |
| 모자 전용 관리 기기 | 20 | 5/5 수집 | `CONFIRMED`, gap 0 |
| 상업용 운동화 세척 기기 | 09 | 5/5 수집 | `CONFIRMED`, gap 0 |
| 가상 창문용 침실 프로젝터 | 21 | 5/5 수집 | `CONFIRMED`, gap 0 |
| Veilexor 양동이 세탁 장치 | 25 | 5/5 수집 | `CONFIRMED`, gap 0 |
| Neakasa 흡입 스티머 | 22 | 4/5 수집, 1 접근 차단 | `UNKNOWN`, gap null |
| SwitchBot 기존 커튼 자동화 | 13 | 5/5 수집 | `PROVISIONAL_GAP`, gap 100, O null |
| Ninja SLUSHi 계열 냉동 음료 | 23 | 5/5 수집 | `PROVISIONAL_GAP`, gap 100, O null |
| Breville Oracle 커피 자동화 | 24 | 5/5 수집 | `PROVISIONAL_GAP`, gap 100, O null |
| Luffu Link 돌봄 웨어러블 | 17 | 6/6 수집 | `PROVISIONAL_GAP`, gap 100, O null |
| TECH CYBOT 무한거울 키 보관대 | 18 | 5/5 수집 | `CONFIRMED`, gap 0 |
| Womp 3D 취향 물건 제작 | 19 | 6/6 수집 | `CONFIRMED`, gap 0 |

체크포인트 경로:

- `data/2026-09-21/lg-opportunity-evidence-20260921-02/collection-checkpoint.json`
- `data/2026-09-21/lg-opportunity-evidence-20260921-05/collection-checkpoint.json`
- `data/2026-09-21/lg-opportunity-evidence-20260921-07/collection-checkpoint.json`

그 외 체크포인트는 `data/2026-09-21/lg-opportunity-evidence-20260921-<batch>/collection-checkpoint.json`에
있고, batch는 위 표의 두 번째 열을 따른다. 총 72개 공식 원문 중 71개를 `collected`로
보존했다. Neakasa의 Tineco 원문 1개는 `access_blocked`다. 이는 기능 부재나 점수 0을
뜻하지 않으며, 재시도 대상이다.

## 판정 근거와 경계

- Saros Z70 원문은 접이식 5축 기계팔을 직접 확인한다. 그러나 LG·Samsung·Dreame·ECOVACS
  카탈로그는 수집됐어도 전체 제품 범위에서 동일 기능이 없다는 결론을 뒷받침하지 않으므로
  공백 100을 만들지 않았다.
- Leader 후보는 핵심 capability를 `three-independent-drums`로 좁혔다. 일반 복수 세탁
  제품이나 카탈로그 존재를 동등한 3드럼 기능으로 대치하지 않았다.
- 두 후보 모두 `competitorGap`과 O는 null이다. 이는 부정적 점수나 기능 부재 주장이 아니라,
  현재 공개 관측으로는 완결된 비교군 판정이 없다는 뜻이다.
- Ome 후보는 공식 제품 원문에서 기존 스토브 노브를 Ome 노브로 교체하는 기능을 직접
  확인했다. 같은 배치에서 LG·Samsung·GE·Bosch의 지정 공식 카탈로그 범위를 확인했으나
  동일한 교체형 스마트 노브 기능을 찾지 못했다. 따라서 계약에 따라
  `competitorGap=100`, `gapStatus=PROVISIONAL_GAP`으로 남겼다. 이는 LG 제품 전체에
  기능이 없다는 확정 주장이 아니며, 현재 고정 비교군과 공식 조사 범위에 한정된 잠정 결론이다.
- Ome의 고객·채널·원가·개발 기간·전략 우선순위는 공개 원문만으로 확정하지 않아
  `internalChecks`의 `HOLD`를 유지한다. 그 결과 O 점수는 null이다.

## 다음 단계

수집과 1차 공개근거 판정은 완료했다. 공개 O는 경쟁 공백과 LG 카테고리 인접 역량을
결합한 잠정 우선순위다. 공백 100의 다섯 후보는 85, 공백 0의 여섯 후보는 15이며,
공백 UNKNOWN의 세 후보는 null이다. 고객·채널·원가·개발 기간·전략 우선순위는 공개
원문으로 확정하지 않아 `internalChecks`와 `executionReadiness=HOLD`를 유지한다.
Tineco 접근 차단은 수집을 성공한 것으로 바꾸지 않고, 대체 공식 URL 또는 접근 가능
상태가 확인된 새 배치에서만 재시도한다.
