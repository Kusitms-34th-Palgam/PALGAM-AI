# 시장 근거 V10 적재 입력

> #35의 기능 수준 Source of Truth. PALGAM-BE Flyway V10을 변경하지 않으며,
> 이 저장소는 외부 원문을 다시 수집하거나 시장성 M을 재산정하지 않는다.

## 목적

`frontier-market-observations-v2.json`와
`frontier-market-provisional-scores-v2.json`의 저장된 사실을
`block_detail_snapshot` 및 `block_market_citation`에 적재할 수 있는 안정된 입력으로
변환한다. 변환은 후보와 BE `block_id`를 연결한 명시적 mapping 파일을 받아야 한다.
블록 식별자를 추측하거나 기존 V9 행을 backfill하지 않는다.

## 실행

```sh
uv run python -m palgam_ai.application.analysis.build_block_market_v10_load \
  <frontier-market-observations-v2.json> \
  <frontier-market-provisional-scores-v2.json> \
  <candidate-id-to-block-id.json> \
  <block-market-v10-load-input.json>
```

`candidate-id-to-block-id.json`은 다음처럼 후보 ID를 이미 존재하는 BE block ID에
대응시키는 JSON 객체다.

```json
{"roborock-saros-z70": "123"}
```

생성된 JSON은 BE의 적재 절차 직전에도 `validate_load_input()`으로 검증한다. 이는
AI 쪽의 사전 차단 장치이며, BE 적재 트랜잭션은 `COMPLETE` 또는 `PARTIAL` 행을
반영하기 직전에 `assert_block_market_research_complete()`를 계속 호출해야 한다.

## 변환 계약

| 원본 | V10 입력 | 규칙 |
|---|---|---|
| `mapping_level=direct/adjacent/unresolved` | `mapping_level`, `scope_type` | 각각 `DIRECT`, `ADJACENT`, `UNRESOLVED`로 명시 변환 |
| `limitations` | `mapping_rationale` | 범위와 한계를 그대로 보존 |
| `collection_status` + M `score_status` | `research_status` | `COMPLETE`, `PARTIAL`, `FAILED`로 정규화. URL 수집 상태를 점수 상태로 덮어쓰지 않음 |
| 원시 규모·연도·CAGR | `values` | 숫자를 재추정·대치하지 않음 |
| 이전·현재 규모 | `recent_growth` | 같은 관측의 두 값·연도에서만 코드로 계산; `historical_cagr`로 표기하지 않음 |
| 원문 인용·발행처·URL·수집 시각 | `citations` | 수치가 있으면 해당 metric 인용이 필수 |

필수 citation metric은 `SCOPE_MAPPING`, `PREVIOUS_SIZE`, `CURRENT_SIZE`,
`RECENT_GROWTH`, `HISTORICAL_CAGR`, `FORECAST_CAGR`다. 값이 있는 metric은
`publisher`, `source_url`, `retrieved_at`, `quote`를 모두 가진 인용을 반드시 하나
이상 가진다. 값이 없으면 `values.missing_reasons`에 metric별 사유를 남긴다.

## 상태와 결측

- `COMPLETE`: 수집된 시장 관측과 절대 M 결과가 모두 준비됐다.
- `PARTIAL`: 시장 관측은 보존됐지만 M 입력이나 일부 시장 값이 불완전하다. null과
  사유를 유지한다.
- `FAILED`: 수집된 시장 관측이 없어 숫자·점수·인용을 만들 수 없다.
- `UNRESOLVED`는 `mapping_level`/`scope_type`이며, 연구 상태와 혼용하지 않는다.

V10에 없는 기존 V9 스냅샷은 이 입력으로 채우지 않는다. 원본 데이터나 M 산식이
변경되면 이 변환 결과를 재생성할 수 있지만, 기존 결과를 제자리에서 덮어쓰지 않는다.
