# 전체 E/M/O/Overall 원장 — 2026-09-21

> 이 원장은 2026-09-21 recall V11 시점의 51시드 결합 결과다. 다음 날 완료된 E5
> policy/표적 확장/36시드 replay의 시간순 색인과 제한은
> [`../e5-policy-all-seed-experiment-2026-09-22.md`](../e5-policy-all-seed-experiment-2026-09-22.md)를
> 따른다. 후속 observed/provisional E5는 이 원장의 strict `detail-e5-mean-v1` 또는
> `current_overall`을 소급 갱신하지 않는다.

## 결론

저장된 시드 **51개 전체**를 합쳤다. `current_overall`은 E5·`absolute-v1` M·공개 O가 모두 있는 경우에만 계산한다. 현재 조건을 모두 충족한 후보는 **3개**이며, 비교 세트의 이전 M을 사용한 산술값은 **10개**를 별도 `bridge_overall`로 보존했다.

`NOT_APPLICABLE`은 결측이 아니라 범위 제외 상태다. `WAITING_*`은 0점이 아니라 해당 축의 아직 산정되지 않은 상태다.

## 현재 버전 Overall

| 후보 | E5 | M (absolute-v1) | 공개 O | Overall |
|---|---:|---:|---:|---:|
| Dyson 360 Vis Nav | 62.08 | 86.50 | 0.00 | **49.53** |
| Philips Hue | 68.33 | 100.00 | 75.00 | **81.11** |
| SwitchBot 기존 커튼 자동화 | 26.66 | 85.00 | 75.00 | **62.22** |

## 이전 M 브리지값 (최종 순위 금지)

| 후보 | E5 | 이전 M | 공개 O | 브리지 Overall |
|---|---:|---:|---:|---:|
| Luffu Link 돌봄 웨어러블 | 33.33 | 75.00 | 50.00 | 52.78 |
| Ome Kitchen 스마트 손잡이 | 20.00 | 76.79 | 25.00 | 40.60 |
| Ninja SLUSHi 계열 냉동 음료 | 53.33 | 33.93 | 25.00 | 37.42 |
| Breville Oracle 커피 자동화 | 20.00 | 32.14 | 50.00 | 34.05 |
| Womp 3D 취향 물건 제작 | 20.00 | 48.21 | 0.00 | 22.74 |
| TECH CYBOT 무한거울 키 보관대 | 0.00 | 66.07 | 0.00 | 22.02 |
| Veilexor 양동이 세탁 장치 | 20.00 | 41.07 | 0.00 | 20.36 |
| 가상 창문용 침실 프로젝터 | 13.33 | 46.43 | 0.00 | 19.92 |
| 모자 전용 관리 기기 | 0.00 | 55.36 | 0.00 | 18.45 |
| 상업용 운동화 세척 기기 | 20.00 | 23.21 | 0.00 | 14.40 |

## 51개 전체 상태

| 후보 ID | 범위 | E5 | M | 공개 O | 산출 상태 | 현재 Overall | 브리지 Overall |
|---|---|---:|---:|---:|---|---:|---:|
| amazon echo show 8 | IN_SCOPE | — | — | 50.00 | WAITING_E5_M | — | — |
| anker prime 300w | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| apple tv | IN_SCOPE | — | 86.00 | 0.00 | WAITING_E5 | — | — |
| apple vision air | INVALID_IDENTITY | — | 71.50 | — | NOT_APPLICABLE | — | — |
| apple watch series 11 | OUT_OF_SCOPE | — | 92.00 | — | NOT_APPLICABLE | — | — |
| breville-oracle | IN_SCOPE | 20.00 | 32.14 | 50.00 | LEGACY_M_BRIDGE | — | 34.05 |
| dreame l20 ultra | IN_SCOPE | — | 86.50 | — | WAITING_E5_O | — | — |
| dreame pocket neo | OUT_OF_SCOPE | — | 53.00 | — | NOT_APPLICABLE | — | — |
| dyson 360 vis nav | IN_SCOPE | 62.08 | 86.50 | 0.00 | READY_PROVISIONAL | 49.53 | — |
| dyson spot+scrub | IN_SCOPE | — | — | 25.00 | WAITING_E5_M | — | — |
| dyson v12s detect slim | IN_SCOPE | — | 72.50 | — | WAITING_E5_O | — | — |
| dyson v15 detect | IN_SCOPE | — | 72.50 | 0.00 | WAITING_E5 | — | — |
| ecovacs deebot n50 pro omni | IN_SCOPE | — | — | 0.00 | WAITING_E5_M | — | — |
| haier-leader-3drum | IN_SCOPE | 6.67 | 71.43 | — | WAITING_O | — | — |
| hat-care-device | IN_SCOPE | 0.00 | 55.36 | 0.00 | LEGACY_M_BRIDGE | — | 18.45 |
| ikea besta | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| ikea billy | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| ikea havsta | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| ikea ivar | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| ikea veddinge | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| inciardi-art-vending | NOT_COMPARABLE | — | — | — | NOT_APPLICABLE | — | — |
| instant pot duo | IN_SCOPE | — | 64.50 | — | WAITING_E5_O | — | — |
| karcher sc 2 easyfix | IN_SCOPE | — | — | 50.00 | WAITING_E5_M | — | — |
| lg scalgo washing machine cleaner descaling | OUT_OF_SCOPE | — | — | — | NOT_APPLICABLE | — | — |
| luffu-link | IN_SCOPE | 33.33 | 75.00 | 50.00 | LEGACY_M_BRIDGE | — | 52.78 |
| media-wall-storage | NOT_COMPARABLE | — | — | — | NOT_APPLICABLE | — | — |
| neakasa-vacuum-steamer | IN_SCOPE | 38.33 | 48.21 | — | WAITING_O | — | — |
| ninja foodi 6-in-1 indoor | IN_SCOPE | — | — | 25.00 | WAITING_E5_M | — | — |
| ninja-slushi | IN_SCOPE | 53.33 | 33.93 | 25.00 | LEGACY_M_BRIDGE | — | 37.42 |
| ome-smart-knob | IN_SCOPE | 20.00 | 76.79 | 25.00 | LEGACY_M_BRIDGE | — | 40.60 |
| oura ring 4 | OUT_OF_SCOPE | — | 84.50 | — | NOT_APPLICABLE | — | — |
| philips ac0920 | IN_SCOPE | — | — | — | WAITING_E5_M_O | — | — |
| philips hue | IN_SCOPE | 68.33 | 100.00 | 75.00 | READY_PROVISIONAL | 81.11 | — |
| roborock q7b | IN_SCOPE | — | 71.50 | — | WAITING_E5_O | — | — |
| roborock saros 10r | IN_SCOPE | — | 86.50 | 0.00 | WAITING_E5 | — | — |
| roborock-saros-z70 | IN_SCOPE | 23.33 | 86.50 | — | WAITING_O | — | — |
| shark hv302 rocket pet | IN_SCOPE | — | — | 0.00 | WAITING_E5_M | — | — |
| shark powerdetect cordless stick vacuum | IN_SCOPE | — | — | 0.00 | WAITING_E5_M | — | — |
| shark powerpro pet | IN_SCOPE | — | — | 0.00 | WAITING_E5_M | — | — |
| shark rocket pet corded stick vacuum | IN_SCOPE | — | — | 0.00 | WAITING_E5_M | — | — |
| shark rotator powered lift-away truepet nv752 | IN_SCOPE | — | — | 0.00 | WAITING_E5_M | — | — |
| shark wandvac | IN_SCOPE | — | 65.00 | 0.00 | WAITING_E5 | — | — |
| sneaker-washer | IN_SCOPE | 20.00 | 23.21 | 0.00 | LEGACY_M_BRIDGE | — | 14.40 |
| sunday-reset-routine | NOT_COMPARABLE | — | — | — | NOT_APPLICABLE | — | — |
| switchbot-curtain | IN_SCOPE | 26.66 | 85.00 | 75.00 | READY_PROVISIONAL | 62.22 | — |
| tech-cybot-key-holder | IN_SCOPE | 0.00 | 66.07 | 0.00 | LEGACY_M_BRIDGE | — | 22.02 |
| veilexor-bucket-washer | IN_SCOPE | 20.00 | 41.07 | 0.00 | LEGACY_M_BRIDGE | — | 20.36 |
| virtual-window-projector | IN_SCOPE | 13.33 | 46.43 | 0.00 | LEGACY_M_BRIDGE | — | 19.92 |
| womp-3d | IN_SCOPE | 20.00 | 48.21 | 0.00 | LEGACY_M_BRIDGE | — | 22.74 |
| xiaomi dust mite vacuum cleaner | IN_SCOPE | — | 65.00 | 25.00 | WAITING_E5 | — | — |
| xiaomi mijia smart air purifier 6 | IN_SCOPE | — | — | — | WAITING_E5_M_O | — | — |
