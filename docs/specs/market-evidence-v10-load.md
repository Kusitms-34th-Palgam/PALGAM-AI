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

## V10+V11 통합 SQL bundle

BE Flyway V11이 적용된 뒤에는 아래 생성기만 V9 상세 부모·E5 자식·V10 시장 인용·V11 LG provenance를
하나의 불변 transaction으로 만든다. 운영 DB를 Python이 직접 실행하지 않으며, 이 저장소는 mapping을
추정하거나 생성하지 않는다.

```sh
uv run python -m palgam_ai.application.analysis.build_block_detail_v11_load_sql \
  <detail-bundle-v1.json> <block-market-v10-load-input.json> \
  <reviewed-lg-provenance.json> <candidate-id-to-block-id.json> <load-v10-v11.sql>
```

`detail-bundle-v1`의 schema는 `palgam_ai.block_detail_load_bundle.v1`이며 각 row는 V9 parent의
모든 컬럼과 선택 E5 axes/evidence/market series를 가진다. V10 파일은 기존
`palgam_ai.block_market_v10_load_input.v1`이고 생성 직전에 `validate_load_input()`으로 재검증된다.
LG file is canonical `{"reviews": [...]}` wrapper이며 각 item은 실제
`palgam_ai.lg_opportunity_review.v1` shape (`candidate_id`, `expected_competitor_keys`,
`observations`, `opportunity`, `scopeStatus`)를 가진다. 개별 reviewed file은 이 wrapper의
`reviews` 배열에 넣어 사용한다. 기존 `rows` projection은 loader compatibility input으로만
허용하며 canonical review로 정규화된다. mapping은
`{"candidate": {"block_id": "123", "companies": {"lg": {"role": "LG", "display_name": "LG"},
"competitor": {"role": "COMPETITOR", "slot": 1, "display_name": "Competitor"}}}}`처럼 **명시적** BE ID와 회사별 role/slot을
가져야 한다. 누락된 mapping은 생성 자체가 실패한다.

생성기는 formatting을 제외한 semantic input의 canonical JSON SHA-256을 `input_bundle_sha256`로,
의도한 parent와 모든 children의 canonical JSON SHA-256을 `canonical_content_sha256`로 쓴다. 같은
bundle은 DB 함수의 exact replay branch에서 insert하지 않고 parent hash와 child count를 확인한다. 같은
identity의 다른 content는 insert 전 BE 함수가 실패시킨다. 새 identity만 advisory lock 안에서
`max(version)+1`을 append한다. `--rollback`은 동일 SQL 끝을 `ROLLBACK`으로 만든다.

## #35 적재 완결 enrichment

V10+V11 detail bundle을 만들기 전에, 후보별로 한 번만 생성·배타적으로 publish한
`palgam_ai.block_load_enrichment.v1` artifact를 입력한다. artifact는 새 이름의
`data/<date>/load-enrichment-*/enrichment.json` 아래에만 만들며, 기존 artifact와 수집 원문은
수정하거나 덮어쓰지 않는다. 이 단계만 OpenCodex Luna로 네 문장
(`overall_summary`, `customer_task`, `product_gap`, `competitor_activity`)을 작성한다. SQL 생성과
검증은 네트워크 없이 artifact만 소비한다.

각 문장에는 같은 후보의 저장된 quote URL과 SHA-256을 가진 source ID가 하나 이상 있어야 한다.
키워드는 candidate identity alias, category, 저장된 category/feature/spec term만 순서 보존해
복사하며 빈 배열 또는 새 용어를 허용하지 않는다. 메가트렌드는 BE Flyway V1의 closed code list만
사용하고 최대 두 개를 display order 1·2로 만든다. category 또는 candidate-bound capability/use
evidence가 pet product를 가리키면 `PET`을 선택할 수 있다.

모든 V11 생성기는 네 텍스트가 비어 있으면 SQL을 만들지 않는다. 생성 SQL은 insert 또는 exact
replay 전 같은 block의 이전 snapshot에서 비어 있지 않은 네 텍스트를 새 `NULL`/공백으로 바꾸려는
경우 transaction을 실패시킨다. intentional removal은 이 load contract 범위 밖이며 별도의 BE
소유 절차 없이는 허용하지 않는다. 이 규칙은 V9의 nullable text column을 바꾸지 않고 append-only
V11 contract와 candidate→block explicit mapping을 유지한다.

V11 `UNKNOWN`은 gap/O를 NULL로 보존한다. `PROVISIONAL_GAP`은 정확히 gap/O=100이며 LG와 fixed
competitor 4개가 CONFIRMED provenance여야 한다. AI review `CONFIRMED`/`UNKNOWN`은 그대로 BE status로
전달하며 UNKNOWN capability match는 NULL이다. observation ID는 company, URL, document hash,
retrieved_at, review version, configured role/slot을 canonicalize하므로 같은 document hash라도 나중
retrieval은 별도 관측이다. SQL은 모든 child insert 뒤 `assert_block_detail_snapshot_complete()`,
`assert_block_market_research_complete()`, `assert_block_lg_opportunity_provenance_complete()` 순으로
호출하고 그 뒤에만 COMMIT/ROLLBACK한다. DDL이나 UPDATE/UPSERT를 생성하지 않는다.

`candidate-id-to-block-id.json`은 다음처럼 후보 ID를 이미 존재하는 BE block ID에
대응시키는 JSON 객체다.

```json
{"roborock-saros-z70": "123"}
```

V10+V11 loader mapping의 `block_id`는 양의 JSON 정수 또는 선행 0이 없는 양의
digit string이며, 생성 전에 canonical digit string으로 정규화된다. V10 row의
`block_id`는 이 mapping과 반드시 같아야 한다. detail, V10, LG, mapping은 모두
비어 있지 않은 동일한 후보 집합을 각각 한 번씩 가져야 하며, 누락·추가·중복은
적재 전에 실패한다.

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

## V11 provenance 사전 검증

관측 회사와 competitor slot은 후보 안에서 중복될 수 없다. AI `kind`의 lowercase
`product`/`technology`는 BE `PRODUCT`/`TECHNOLOGY`로 변환한다. 내부 검토 항목은
정확히 `{type, status, note}` 객체이며 현재 domain enum의 type/status와 null 또는
비어 있지 않은 note를 사용한다.

`UNKNOWN`은 gap/O 모두 null이고 관측은 CONFIRMED 또는 UNKNOWN일 수 있다.
`PROVISIONAL_GAP`은 gap/O가 100이고, 모든 관측이 CONFIRMED이며 LG는 false,
competitor slot 1–4는 각각 true여야 한다. `CONFIRMED`도 모든 관측이 CONFIRMED이고
slot 1–4를 정확히 가져야 하며, gap은 0, O는 LG true가 하나라도 있으면 0, 아니면
true competitor 수의 25배다. overall이 있으면 READY 상태의 E5/M/O 평균을 소수 둘째
자리로 반올림한 값과 같아야 하며, READY는 네 값을 모두 가져야 하고 PARTIAL은
overall을 가질 수 없다.

V10에 없는 기존 V9 스냅샷은 이 입력으로 채우지 않는다. 원본 데이터나 M 산식이
변경되면 이 변환 결과를 재생성할 수 있지만, 기존 결과를 제자리에서 덮어쓰지 않는다.

### Reviewed LG 정규화

관측 identity와 mapping key는 review artifact의 `company_key`다. BE `company`에는 mapping의
`display_name`이 있으면 그것을, 없으면 `company_key`를 기록한다. review의 lowercase
`kind`는 BE enum uppercase로 변환한다. `opportunity.gapStatus`, `competitorGap`,
`publicOpportunityScore`가 각각 `gap_status`, `competition_gap_score`,
`lg_opportunity_score`의 유일한 source of truth다. detail parent에 이 값이 non-null로
공급되면 reviewed 값과 일치해야 하며, 적재 parent는 reviewed 값으로 설정된다.

BE V11에는 원본 수집 `source_role` column이 없다. BE `source_role`은 mapping이 정한
`LG`/`COMPETITOR`만 기록한다. 원본 provenance는 URL, retrieval time, review version, quote,
document hash로 보존되고 original source role은 canonical input hash에 포함된다; role mapping은
명시적 load configuration이다. UNKNOWN observation은 collected document hash와 null quote를
가질 수 있다.
