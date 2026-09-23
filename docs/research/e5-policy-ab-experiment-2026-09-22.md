# E5 정책 A/B 실험 최종 결과 — 2026-09-22

> 이 문서는 원래 7개 대상의 집중 실험 기록이다. 전체 36시드 일반화와 E/M/O 원장을
> 포함한 시간순 색인·정확한 artifact hash는
> [`e5-policy-all-seed-experiment-2026-09-22.md`](e5-policy-all-seed-experiment-2026-09-22.md)를 따른다.
> 후속 전체 실행은 이 문서의 1,116 proposal이 아니라 1,222 shared proposal을 사용한다.

## 결론

`attention-signal-v2`를 다음 기본 정책 후보로 **권고**한다. `broad-evidence-v2`와 최종 지표가 정확히 같지만, 전자는 Attention의 후보 결속된 양적 신호만 추가로 다루므로 더 단순하다. 따라서 weak-signal 및 counter-zero 의미론을 운영 정책에 도입하지 않는다.

이 문서는 런타임 기본값 변경이 아니다. 제품의 명시적 결정이 있기 전까지 `strict-v2`가 기본값으로 남는다.

## 재현 가능한 최종 비교

최종 비교 산출물은 [`data/2026-09-22/emo-e5-policy-targeted-replay-20260922-04/comparison-v4.json`](../../data/2026-09-22/emo-e5-policy-targeted-replay-20260922-04/comparison-v4.json)이다.

paired proposal capture는 먼저 1,110개 문맥으로 실행했고, 표적 원문 확장 뒤 1,116개 문맥으로 재실행했다. 최종 shared proposal run은 1,116개 proposal/문맥이며, proposal SHA-256은 다음과 같다.

```text
bdfbe3bf3887219f1d4223891e807f1c93386d5a5a5ff7254892673b21dc2dc9
```

모든 정책은 이 동일한 immutable proposal capture를 replay했다. 따라서 모델 호출 차이가 아닌 policy adjudication 차이를 비교한다.

| 정책 | 채택 판독 | Pain | Attention | Product | Technology | Commitment | complete E5 | precision | recall | hard guards |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| strict-v2 | 93 | 4 | 2 | 7 | 6 | 3 | 1 | 1.0 | 0.7692 | 0 |
| document-fallback-v2 | 171 | 5 | 2 | 7 | 7 | 4 | 1 | 1.0 | 0.8462 | 0 |
| attention-signal-v2 | 173 | 5 | 3 | 7 | 7 | 4 | 2 | 1.0 | 0.8462 | 0 |
| broad-evidence-v2 | 173 | 5 | 3 | 7 | 7 | 4 | 2 | 1.0 | 0.8462 | 0 |

`broad-evidence-v2`는 위의 모든 비교 지표에서 `attention-signal-v2`와 정확히 동률이다. 따라서 더 넓은 weak-signal/counter-zero 점수 의미론을 유지할 근거가 없다.

## attention-signal-v2의 E5 결과

최종 보고서는 [`attention-signal-v2/issue-31-customer-evidence-immutable.json`](../../data/2026-09-22/emo-e5-policy-targeted-replay-20260922-04/attention-signal-v2/issue-31-customer-evidence-immutable.json) 및 동명 Markdown이다. E5는 다섯 축이 모두 non-null일 때만 산술평균한다.

| 후보 | Pain | Attention | Product | Technology | Commitment | E5 | 누락 축 |
|---|---:|---:|---:|---:|---:|---:|---|
| Apple TV | 97.92 | — | 95.83 | 95.83 | 95.83 | — | Attention |
| Dyson 360 Vis Nav | 33.33 | 16.67 | 95.83 | 97.92 | 50.00 | **58.75** | 없음 |
| Dyson V15 Detect | — | 50.00 | 97.92 | 95.83 | 16.67 | — | Pain |
| Philips Hue | 91.67 | 50.00 | 95.83 | 95.83 | 50.00 | **76.67** | 없음 |
| Roborock Saros 10R | 25.00 | — | 91.67 | 91.67 | — | — | Attention, Commitment |
| Shark Wandvac | 25.00 | — | 50.00 | 95.83 | — | — | Attention, Commitment |
| Xiaomi Dust Mite Vacuum Cleaner | — | — | 33.33 | 83.33 | — | — | Pain, Attention, Commitment |

## Provisional presentation aggregate

The replay contract now keeps the strict E5 column above unchanged and adds a separate provisional
presentation aggregate: the mean of non-null axes only. It is `CONFIRMED` at 5/5, `UNCONFIRMED` at
1–4/5, and `UNASSESSED` with a null score at 0/5. For the seven candidates above, the provisional/final
presentation scores are Apple TV 96.35, Dyson 360 Vis Nav 58.75, Dyson V15 Detect 65.11, Philips Hue
76.67, Roborock Saros 10R 69.45, Shark Wandvac 56.94, and Xiaomi Dust Mite Vacuum Cleaner 58.33.
These values do not change strict complete-E5 counts, policy selection, `currentOverall`, BE persistence,
ranking, SQL, or `overall_goal_met`; downstream inclusion requires its own contract.

표적 원문 확장 후 assessed coverage가 실제로 바뀐 것은 Dyson 360 Vis Nav의 Attention뿐이다. Dyson 공식 rating page의 원문 hash는 `e5094...`이며, 이 후보 결속된 양적 신호가 Attention 16.67을 만들었다. 나머지 표적 원문은 다음과 같다.

- Dyson V15 Reddit: `433d54...`
- Shark Best Buy: `0dd760...`
- Shark Woot: `1f3671...`

이 원문들은 보존·재판독했지만 채택 근거가 되지 않은 원문이 점수를 바꿨다고 주장하지 않는다. 표적 URL, 후보/축 귀속, 원문 hash와 수집 상태는 runtime-only [`targeted-evidence-extension-metadata.json`](../../data/2026-09-22/emo-e5-targeted-evidence-extension-20260922-01/targeted-evidence-extension-metadata.json)에 보존되어 있다.

## 정밀도 보호와 null의 의미

Apple TV 정밀도 감사에서 Apple TV+ 서비스, Apple TV 앱, iPhone remote, 과거 제품군/액세서리 이력의 Pain·Commitment 인용이 Apple TV 하드웨어 근거로 잘못 귀속될 수 있음을 확인했다. fixture와 gate를 수정해 confounder가 인용 또는 귀속 창에 있으면 거부하고, Apple TV 4K 또는 Siri Remote 같은 구체적 하드웨어/직접 사용 식별과 축 신호가 같은 인용 또는 창에 함께 있을 때만 허용한다. 최종 precision fixture의 precision은 1.0이고 hard guard failure는 0이다.

Attention의 `0 reviews`/`0 ratings`가 관측 관심으로 채택될 수 있던 zero-review 버그도 수정했다. 후보 결속 양적 Attention 신호는 양수여야 하며, zero quantity는 모든 정책에서 hard guard로 거부한다. 이 규칙은 `zero_reviews_never_support_attention` fixture로 회귀 검증한다.

남은 null은 새로운 null subtype status가 아니다. 현재 보존된 원문에서 후보 식별·출처·축 의미·정밀도 guard를 모두 통과한 accepted source signal이 없다는 뜻이다. 반증만 있음, 약한 신호, 수집 실패를 0 또는 다른 상태로 바꾸지 않았으며, 다섯 축을 억지로 채우지 않았다.

## 재현 절차와 데이터 보존

표적 확장은 source run을 읽기 전용으로 두고 새 output run의 `targeted-pages/`에만 append했다. A/B replay도 별도 output root에 append-only로 썼다. production DB는 사용하지 않았고, 기존 runtime data를 덮어쓰지 않았다. runtime 원문·manifest·실행 산출물은 Git에 추가하지 않는다.

현재 최종 replay를 기존 immutable proposal artifact로 재현하는 명령 형태는 다음과 같다. 실제 경로와 run version은 해당 runtime metadata를 사용한다.

```sh
uv run python scripts/run_issue_31_policy_experiment.py \
  --mode replay-existing \
  --source-run data/2026-09-22/emo-e5-targeted-evidence-extension-20260922-01 \
  --candidate-manifest tmp/e5-targeted-evidence-runtime-manifest.json \
  --proposal-artifact data/2026-09-22/emo-e5-policy-targeted-replay-20260922-04/proposal-run/paired-raw-proposals.json \
  --output-root data/2026-09-22/<new-append-only-replay-root> \
  --provider opencodex \
  --model gpt-5.6-luna
```

새 표적 원문 수집은 `scripts/extend_e5_targeted_evidence.py --source-run ... --output-run <absent-output-run> --manifest tmp/e5-targeted-evidence-runtime-manifest.json` 형태로 실행한다. output run은 반드시 없어야 하며 기존 원문을 변경하지 않는다.

관련 무네트워크 검증은 `tests/fixtures/e5_policy_precision_cases.json`과 `tests/test_stored_evidence_adjudication.py`가 담당한다.
