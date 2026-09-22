# E5 전체 36시드 재판독 결과 (2026-09-22)

## 완료 작업 색인과 현재 경계

이 문서는 2026-09-22 E5/EMO 작업의 시간순 진입점이다. 큰 runtime 표와 원문은
Git에 넣지 않고 아래의 immutable artifact와 hash로 참조한다. 내부 점수 진화의
승인 전 계획은 [`../specs/e5-internal-score-evolution.md`](../specs/e5-internal-score-evolution.md)에
있다. 그 계획은 `coverageAdjustedE5` 구현이나 runtime 기본 policy 변경이 아니다.

| 순서 | 완료 작업 | 근거/결과 | 알려진 커밋 |
|---:|---|---|---|
| 1 | 7개 대상 저장 근거 policy A/B와 paired proposal capture | [`e5-policy-ab-experiment-2026-09-22.md`](e5-policy-ab-experiment-2026-09-22.md), 1,116개 final shared proposal | `3d66a86`, `6d3dc7f`, `693ee8d`, `b8cf867` |
| 2 | Apple TV hardware attribution 및 zero Attention quantity 정밀도 guard | fixture hard guard 0, precision 1.0 | `ac01834`, `f63c2aa`, `68dcd8e`, `066e0b3` |
| 3 | 표적 원문 확장 | Dyson Attention만 assessed coverage 증가; source run append-only | `953982a`, `7874c33` |
| 4 | strict E5와 provisional non-null 평균을 분리 | strict E5 의미·currentOverall·BE/순위는 불변 | `6b5bf2c` |
| 5 | 일반화된 candidate manifest와 전체 36시드 immutable union | 36개 명시 ID, union·proposal run 분리 | `21743e3`, `8baf141` |
| 6 | 전체 36시드 policy replay와 최종 결과 기록 | 1,222 shared proposal, 13개 observed/final 표시 점수, strict complete E5 2개 | 이 문서 및 runtime artifact |
| 7 | E/M/O current-overall recall V11 원장 | 51개 시드, current Overall 3개, legacy bridge 10개 | [`emo-overall-ledger-2026-09-21-recall-v11/`](emo-overall-ledger-2026-09-21-recall-v11/) |

모든 E5 replay는 `strict-v2`를 runtime 기본값으로 유지한다. `attention-signal-v2`는
동률 policy 중 더 좁은 의미 변화라 권고된 다음 기본값 후보지만, 아직 적용되지 않았다.
production DB 실행, V11 적재, BE schema/API 변경, `currentOverall` 및 canonical ranking 변경은
수행하지 않았다.

## 범위

전체 `scoring_eligible` 36개 시드를 명시한 불변 manifest로 동일 Luna proposal을 정책별로 재생했다. 기존 7개 집중 실행만 반복하지 않도록, 기존 전체 코호트 원문 실행과 표적 근거 확장 실행을 새 불변 union에 결합했다. 기존 실행과 원문은 덮어쓰지 않았다.

- 전체 시드: 36
- 저장 원문 union: `data/2026-09-22/emo-e5-all-36-evidence-union-20260922-01`
- 정책 실험: `data/2026-09-22/emo-e5-policy-all-36-paired-20260922-01`
- bounded contexts: 1,222
- contexts가 있는 시드: 25
- contexts가 없는 시드: 11
- shared proposal SHA-256: `2861c73f0649ff7f2808a2dc017eaa7618fade3bf842ff0ef0a043aeab574bc7`

### 정확한 runtime 경로와 hash

| 종류 | 경로 | SHA-256 |
|---|---|---|
| 36시드 manifest | `tmp/palgam-e5-all-36-manifest.json` | `5d0f2bf2fa6d1f068168ee2fb6f457f7305ed364d1f6239c5cd4115ca0e34aa4` |
| 표적 확장 manifest | `tmp/e5-targeted-evidence-runtime-manifest.json` | `867b6b43759f57b7361f2894430f57c4578ac146152a840971f889caac65e9f4` |
| 36시드 union metadata | `data/2026-09-22/emo-e5-all-36-evidence-union-20260922-01/all-seed-evidence-union-metadata.json` | `07d0b930ce73a96d92cea672fb54d736a753521fa510a1db69bd6b9bc334a981` |
| 36시드 policy comparison | `data/2026-09-22/emo-e5-policy-all-36-paired-20260922-01/comparison-v4.json` | `d46afa2053fdd0cd8cadeacbeddb36ae46311dc1240b973b68c53f5fac3e35f9` |
| 36시드 shared proposals | `data/2026-09-22/emo-e5-policy-all-36-paired-20260922-01/proposal-run/paired-raw-proposals.json` | `d8a252b98a6721d4e580e36effc6d07cd2844570292181ce13d324b79821c687` |
| 36시드 attention-signal-v2 결과 | `data/2026-09-22/emo-e5-policy-all-36-paired-20260922-01/attention-signal-v2/issue-31-customer-evidence-immutable.json` | `495969bdf22fab2e477307f5776e76a305f3377284c3e552a94f8cba2f5b8101` |
| 원래 7개 targeted comparison | `data/2026-09-22/emo-e5-policy-targeted-replay-20260922-04/comparison-v4.json` | `07734ed553acb43790c6c97411e0748d30ae16dba344492feaa1080026cd52a7` |
| 원래 7개 shared proposals | `data/2026-09-22/emo-e5-policy-targeted-replay-20260922-04/proposal-run/paired-raw-proposals.json` | `e5c45208fc9fe764841bae3634d9b0637eec7b4db2fe96c582a8a70c3dd492d0` |
| 표적 확장 metadata | `data/2026-09-22/emo-e5-targeted-evidence-extension-20260922-01/targeted-evidence-extension-metadata.json` | `574170d0a9f231ce8eb4f32964bb8b6085277f39730c83d2d187bfe6df5a3734` |

runtime artifact는 append-only이며 Git 관리 대상이 아니다. hash가 맞는 기존 artifact를
replay하고, 새 실행은 새 output root에만 쓴다.

manifest는 하나 이상의 명시적 후보 부분집합 또는 전체 코호트를 허용한다. 각 후보는 source run의 정확히 하나인 `scoring_eligible` 엔티티로 해석되어야 한다. 저장 context가 없는 알려진 적격 후보도 실행에는 포함되며 `UNASSESSED`로 남는다.

## 정책 비교

| 정책 | 채택 판단 | Pain/Attention/Product/Technology/Commitment 평가 시드 | complete E5 | provisional/final 점수 시드 | precision | recall | hard guard 실패 |
|---|---:|---|---:|---:|---:|---:|---:|
| strict-v2 | 92 | 4/2/7/6/3 | 1 | 7 | 1.0 | 0.7692 | 0 |
| document-fallback-v2 | 183 | 7/2/9/12/4 | 1 | 13 | 1.0 | 0.8462 | 0 |
| attention-signal-v2 | 185 | 7/3/9/12/4 | 2 | 13 | 1.0 | 0.8462 | 0 |
| broad-evidence-v2 | 185 | 7/3/9/14/4 | 2 | 15 | 1.0 | 0.8462 | 0 |

`attention-signal-v2` 권고는 유지한다. `broad-evidence-v2`는 Technology 두 시드를 추가 평가하지만 약한 근거와 counter-only→0 의미를 넓힌다. precision fixture가 동률인 상황에서는 더 좁은 의미 변화가 안전하다. 이 결과만으로 runtime 기본값 `strict-v2`를 자동 변경하지 않는다.

## attention-signal-v2 전체 결과

| 후보 | final customer evidence score | 상태 | 확인 축 | 누락 축 |
|---|---:|---|---:|---|
| Amazon Echo Show 8 | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Anker Prime 300W | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Apple TV | 96.35 | UNCONFIRMED | 4/5 | Attention |
| Apple Vision Air | 16.67 | UNCONFIRMED | 1/5 | Attention/Product/Technology/Commitment |
| Apple Watch Series 11 | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Dreame L20 Ultra | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Dreame Pocket Neo | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Dyson 360 Vis Nav | 58.75 | CONFIRMED | 5/5 | - |
| Dyson Spot+Scrub | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Dyson V12s Detect Slim | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Dyson V15 Detect | 65.11 | UNCONFIRMED | 4/5 | Pain |
| ECOVACS DEEBOT N50 Pro Omni | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| IKEA BESTÅ | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| IKEA BILLY | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| IKEA HAVSTA | 33.33 | UNCONFIRMED | 1/5 | Pain/Attention/Product/Commitment |
| IKEA IVAR | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| IKEA VEDDINGE | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Instant Pot Duo | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Kärcher SC 2 EasyFix | 33.33 | UNCONFIRMED | 2/5 | Pain/Attention/Commitment |
| LG Scalgo Washing Machine Cleaner Descaling | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Ninja Foodi 6-in-1 Indoor | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Oura Ring 4 | 83.33 | UNCONFIRMED | 1/5 | Pain/Attention/Product/Commitment |
| Philips AC0920 | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Philips Hue | 76.67 | CONFIRMED | 5/5 | - |
| Roborock Q7B | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Roborock Saros 10R | 69.45 | UNCONFIRMED | 3/5 | Attention/Commitment |
| Roborock Saros Z70 | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Shark HV302 Rocket Pet | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Shark PowerDetect Cordless Stick Vacuum | 16.67 | UNCONFIRMED | 2/5 | Pain/Attention/Commitment |
| Shark PowerPro Pet | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Shark Rocket Pet Corded Stick Vacuum | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Shark Rotator Powered Lift-Away TruePet NV752 | null | UNASSESSED | 0/5 | P/A/Pr/T/C |
| Shark WANDVAC | 56.94 | UNCONFIRMED | 3/5 | Attention/Commitment |
| SwitchBot Curtain 3 | 33.33 | UNCONFIRMED | 2/5 | Attention/Product/Commitment |
| Xiaomi Dust Mite Vacuum Cleaner | 58.33 | UNCONFIRMED | 2/5 | Pain/Attention/Commitment |
| Xiaomi Mijia Smart Air Purifier 6 | null | UNASSESSED | 0/5 | P/A/Pr/T/C |

전체 36개 중 13개가 하나 이상의 확인 축을 가져 final presentation score를 얻었고, 2개만 strict complete E5다. 23개는 채택된 축이 없어 `UNASSESSED/null`이다. `UNCONFIRMED` 점수는 확인된 축만 평균하며 누락 축을 0 또는 50으로 대체하지 않는다. 특히 1/5 또는 2/5 점수는 불확실성이 크며 strict E5, `currentOverall`, BE 적재 또는 순위 입력으로 사용하지 않는다.

## 재현성과 제한

- 전체 manifest와 source hashes는 proposal run metadata에 결합됐다.
- 기존 7개 proposal과 동일한 context identity만 재사용했고 새/변경 context만 Luna에 요청했다.
- 정책들은 동일한 1,222 proposal을 재생하므로 모델 변동이 정책 비교에 섞이지 않는다.
- 전체 코호트의 예전 원문은 축별로 생성된 원문과 source-coverage 원문을 포함하지만, context builder의 candidate/axis/identity/semantic 조건을 통과한 것은 25개 시드뿐이다.
- context가 있어도 proposal 또는 semantic guard를 통과한 축이 없으면 `UNASSESSED`다.
- production DB 실행, V11 적재, `currentOverall` 변경은 수행하지 않았다.
