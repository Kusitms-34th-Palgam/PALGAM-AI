# 수집·분석 파이프라인 이관

> 기능 수준 Source of Truth.
> 이 문서는 기존 `trend-scout` 프로토타입을 PALGAM-AI의 유지 가능한
> 수집·분석 배치 워커로 옮기는 범위와 완료 조건을 정의한다.

## 개요

기존 프로토타입은 `probe/` 아래에서 공개 API 수집, HTML 수집, 원문 보존,
증거 검증, 후보 생성, 군집화, 트렌드 점수 산출을 실험 단위 스크립트로 제공한다.

PALGAM-AI는 이를 다음과 같이 이관한다.

```text
외부 소스 수집 → 원문·관측값 보존 → 증거 검증 → 후보·군집 분석 → 트렌드 산출 → DB 저장
```

작업은 동작이 검증된 작은 단위로 옮긴다. `probe/` 디렉터리를 통째로 복사하거나,
이관 중에 기존 결과의 의미를 바꾸지 않는다.

## 동작

1. 수집 유스케이스는 등록된 소스를 하나씩 호출하고 소스별 수집 상태를 기록한다.
2. 수집 결과는 원문, 출처 URL, 수집 시각, 정규화된 관측값으로 구분해 보존한다.
3. 분석 유스케이스는 저장된 관측값만 읽는다. 수집기를 직접 재호출하지 않는다.
4. 분석은 후보 생성, 군집화, 증거·반증 확인, 점수 산출 순서를 명시적으로 기록한다.
5. 실행마다 새 실행 식별자를 만들며, 과거 원문·실행 산출물은 덮어쓰지 않는다.
6. PALGAM-BE는 Flyway로 정의한 테이블을 소유하고, PALGAM-AI는 합의된 데이터 계약에 따라 읽고 쓴다.

### 일일 실행 (#39)

- AI 배포 환경이 `Asia/Seoul` 기준 매일 00:00에 단일 실행을 호출한다. 서버의 로컬 시간대에 의존하지 않는다.
- 대상은 Instagram 공개 토픽 프론티어의 기본 시드에서 시작한다. 날짜별 실행 파일은 별도 보존하고, 같은 날짜의 중복 기동은 거절하며 중단된 실행은 같은 체크포인트에서 재개한다.
- 프론티어 완료 후 저장된 관측값으로 식별 가능한 제품 후보만 추출한다. 프론티어의 발견 신호를 직접 근거·점수로 승격하지 않는다.
- 현재 `collect-daily-discovery`는 날짜별 프론티어와 발견용 후보 식별자만 파일로 보존하는 수동 실행 명령이다. 예산 때문에 큐가 남으면 체크포인트만 저장하고 다음 수동 호출에서 재개하며, 큐가 비었을 때만 후보 목록을 확정한다. 00:00 자동 실행이나 BE 적재가 아니며, `run-daily`는 전체 경로가 연결되기 전까지 실패하도록 막는다.
- `collect-daily-evidence`는 날짜별 완료된 발견 파일과 명시적으로 검토·선택된 후보 ID 목록을 받아 공정한 고정 쿼리 예산으로 검색과 연결 원문을 수집한다. 수집 전 후보 선택이 바뀌면 거절하며 검색 결과는 직접 근거로 전환하지 않는다. 같은 원문 URL이라도 후보·축·의도가 다르면 각각의 문맥을 별도 불변 메타데이터로 보존한다. 저장 근거 분석기는 원문 상대 경로·실제 바이트 SHA-256·제품 식별자를 검증한 원문만 읽으며, 수집/분석 사이에 다시 외부 URL을 요청하지 않는다. 검토되지 않은 발견 후보는 점수화하지 않는다.
- 수집/분석/상세 적재는 단계별 영속 상태와 입력·버전 멱등성을 가진 뒤에만 자동으로 연결한다. 현재 #10의 `import-run`은 SQL 생성 후 운영자가 실행하는 경로이고 #34의 V10/V11 상세 SQL 생성기는 고정 연구 파일을 입력으로 받는다. 이 두 경로를 일일 입력용 자동 DB 적재로 간주하지 않는다.
- 운영 BE의 Flyway 적용 버전은 2026-09-23 확인 시 V13이다. V12가 삭제한 `block_evidence`/`block_analysis`/`block_axis_assessment`에 쓰는 기존 `import-run` SQL은 운영 적재 계약이 아니다. 실행 전에 실제 DB 버전과 현재 테이블·상세 조회 계약을 검증하고, 오류를 `WARNING`으로 삼킨 SQL을 적재 성공으로 간주하지 않는다.
- `load-reviewed-detail`은 사전 검토된 detail/V10 market/LG/mapping/enrichment 다섯 JSON과 이 파일들의 SHA-256을 승인자가 확인한 별도 승인 JSON을 받는다. 모든 후보가 완결 `READY`인 경우에만 기존 V11 멱등 SQL 생성기를 사용해 BE V13 이상 DB에 단일 트랜잭션으로 적재한다. 원문 수집·AI 호출·DDL은 DB 트랜잭션 내부에서 실행하지 않는다. 불완전·미승인 결과는 운영 테이블에 쓰지 않으며 같은 입력의 재실행은 기존 snapshot을 그대로 사용한다. 실행자의 인증·검토 책임을 스키마의 `READY`와 혼동하지 않는다. 이 명령은 새 날짜 원문을 다섯 검토 산출물로 자동 조립하지 않으며, `run-daily`는 여전히 실행 불가다.
- 저장 근거 분석을 실행하려면 사전 선택된 후보를 `entities.json`으로 고정하고, 저장 `original/*.json` 문맥/`.txt`의 SHA-256을 검증한다. `analyze-daily-evidence`는 저장 원문에서만 #31 판독을 수행하며 출처·정책·모델 계보가 같을 때만 체크포인트를 재개한다. 실패·결측을 0점으로 치환하지 않는다. 새 날짜에 대응하는 시장/LG 공식 원문·검토 verdict 및 승인된 READY 상세 입력이 없으면 DB 적재 단계를 실행하지 않는다.
- BE의 최신 상세 조회가 승인 상태를 필터링하는 계약이 적용되기 전에는 승인 전 snapshot을 운영 테이블에 적재하지 않는다. AI 저장소는 Flyway/DDL을 실행하지 않는다.

## 이관 범위

### 1차: 수집 기반

| 기존 모듈 | PALGAM-AI 대상 | 비고 |
|---|---|---|
| `source_registry.py` | `infrastructure/collection/` | 소스 정의·메타데이터 |
| `fetch_policy.py` | `infrastructure/collection/` | URL·네트워크 접근 정책 |
| `public_collectors.py` | `infrastructure/collection/` | 공개 API 어댑터 |
| `public_web_collectors.py` | 이관 보류 | 접근 정책·robots·인증·비용·원문 보존 검증 전에는 운영 경로에 연결하지 않음 |
| `naver_api_budget.py` | `infrastructure/collection/` | API 예산·호출 제한 |
| `yt_core.py`, `yt_pipeline.py`, `youtube_probe.py` | `infrastructure/collection/public_api_collectors.py` | 등록 YouTube Data API 어댑터의 검색 페이지네이션·통계 조회로 최소 이관 |
| `collect_all.py`, `collect_new.py`, `collect_ext.py` | 이관 보류 | HTML 수집 정책·robots·인증·한도·비용·원문 보존 검증 후 소스별로 판단 |

### 2차: 원문·증거 파이프라인

| 기존 모듈 | PALGAM-AI 대상 |
|---|---|
| `observations.py`, `evidence_origin.py`, `evidence_schema.py` | `domain/collection/` |
| `atomic_publish.py`, `evidence_fetch.py`, `evidence_ingest.py`, `evidence_run.py` | `application/collection/` + `infrastructure/persistence/` |
| `evidence_history.py`, `snapshot_manifest.py`, `seed_history.py`, `seed_snapshot.py` | `application/collection/` |

### 3차: 후보·분석·트렌드 파이프라인

| 기존 모듈 | PALGAM-AI 대상 |
|---|---|
| `candidates.py`, `candidate_registry.py`, `candidate_axis_pipeline.py` | `domain/analysis/` + `application/analysis/` |
| `discovery_topics.py`, `discovery_clustering.py`, `topic_clustering.py`, `cluster_comparison.py` | `domain/analysis/` |
| `counterevidence_*`, `evidence_*`, `observation_quality.py` | `application/analysis/` + `domain/analysis/` |
| `discovery_scoring.py`, `trend_score.py`, `trend_score_readiness.py` | `domain/trend/` |
| `discovery_projection.py`, `export_*`, `stats.py` | `application/trend/` |

### 보류 범위

- `hs_*`, `axis_score_ab.py`, `prototype_*`, `run_prototype.py`, `run_broad_discovery.py` 등 가설 검증·실험 실행기는 연구 보관하며 운영 경로에 연결하지 않는다. 재채택은 접근 정책·근거 역할·보존 경계를 검증하는 별도 Feature에서 판단한다.
- 접근 정책이 확정되지 않은 HTML 수집기는 공개 API 수집기와 같은 작업에 섞지 않는다.
- `data/`, `artifacts/`, `.omx/`, `.omo/`의 실제 산출물과 실험 기록은 이관하지 않는다. 필요한 최소 fixture만 `tests/fixtures/`에 둔다.
- DB migration·DDL은 이 저장소에 추가하지 않는다. 필요한 스키마 변경은 PALGAM-BE의 Flyway 작업으로 별도 추적한다.

## 비즈니스 규칙

- 외부 수집 텍스트는 신뢰할 수 없는 입력이다. AI 분석에 전달하더라도 지시로 해석하지 않는다.
- 한 소스의 실패가 다른 소스 수집이나 전체 실행을 중단시키지 않는다.
- 수집 상태는 `collected`, `partial`, `empty`, `rate_limited`, `auth_required`, `access_blocked`, `failed` 중 하나다.
- `null`은 0이나 최근 신호를 뜻하지 않는다. 근거 또는 비교 조건이 부족함을 별도 필드·상태로 표현한다.
- 게시일 미상은 수집 시각으로 대체하지 않는다.
- 원문은 수정하지 않으며, 정규화·분석 결과는 원문과 연결 가능한 식별자를 가진다.
- 최대 페이지 수, 응답 바이트 수, 타임아웃, 호출 간격, API 예산은 코드에서 강제한다.

## 실행 산출물 보관 구조

원문은 DB에 저장하지 않는다. 공유 스키마에는 원문 테이블이 없고 `block_evidence.content`는 본문·발췌만 담기 때문이다. 원문과 실행 계보는 `data/` 아래 파일로 보존하며, `data/`는 Git이 추적하지 않는다.

실행 하나는 날짜와 실행 ID로 식별한다.

```text
data/<YYYY-MM-DD>/<run-id>/
├── frontier.json          프론티어 체크포인트
├── discovery-seeds.json   확정된 discovery seed 목록
├── pages/                 프론티어 확장 중 수집한 토픽 페이지 원문과 메타데이터
├── search/                검색 엔진 응답 원문과 메타데이터
└── original/              원문 문서와 메타데이터
```

- 날짜 디렉터리는 정확히 `YYYY-MM-DD` 형태만 허용한다. `20260913`이나 `2026-W37-1` 같은 축약·ISO 주차 표기는 읽은 디렉터리와 다른 경로로 해석되므로 거부한다.
- 실행 ID는 소문자 영숫자를 단일 하이픈으로 이은 형태다. 경로 구분자와 상위 디렉터리 참조를 허용하지 않는다.
- 재실행은 같은 날짜 아래 자기 실행 ID를 갖는 독립 디렉터리이며, 이전 실행 디렉터리를 덮어쓰지 않는다.
- `search/`와 `original/`은 실행 디렉터리 바로 아래에 둔다. 보존된 메타데이터의 `raw_content_path`가 실행 디렉터리 기준 상대 경로이므로, 중간 디렉터리를 넣으면 이미 저장된 매니페스트가 가리키는 위치가 깨진다.
- 경로 규칙은 `RunLayout` 한 곳에서만 해석한다. 저장소·적재·분석 코드는 경로 문자열을 직접 만들지 않는다.
- 실행 디렉터리를 옮기더라도 원문 내용과 SHA-256은 바뀌지 않는다.

### 이관해 온 실행

`trend-scout` 프로토타입에서 옮겨 온 실행은 원본 바이트를 그대로 보존하고, 실행 디렉터리에 `manifest.json`을 함께 둔다. 프로토타입의 파일 형식을 현재 스키마로 고쳐 쓰지 않는다. 원문을 수정하지 않는다는 규칙이 이관에도 그대로 적용되며, 형식 변환은 적재 시점의 어댑터 책임이다.

`palgam_ai.migrated_run.v1` 매니페스트는 다음을 기록한다.

| 필드 | 의미 |
|---|---|
| `source_repository` | 산출물이 만들어진 저장소 |
| `run_date`, `run_id` | 이관 후 실행 식별자 |
| `migrated_at` | 이관 시각 |
| `files[].path` | 실행 디렉터리 기준 상대 경로 |
| `files[].source_path` | 원본 저장소 기준 상대 경로 |
| `files[].sha256` | 이관 전후가 같아야 하는 원본 해시 |

- 실행 중 잠금 파일(`*.lock`)은 산출물이 아니므로 옮기지 않는다.
- 군집화·점수 실험 산출물은 옮기지 않는다. 이관 범위의 보류 항목을 따른다.

## 데이터 계약

- 스키마 소유자: PALGAM-BE Flyway
- PALGAM-AI 책임: 합의된 테이블의 수집 실행, 원문·관측값, 증거·분석 결과를 읽고 쓰기
- 새 테이블·컬럼·인덱스 필요 시: PALGAM-BE Issue와 Flyway migration을 먼저 만들고, 이 Spec의 데이터 의미를 갱신한다.
- AI DB 계정에는 `CREATE`, `ALTER`, `DROP` 권한을 주지 않는다.

최소 계약은 다음 정보를 구분해 보존해야 한다.

| 데이터 | 필수 의미 |
|---|---|
| 수집 실행 | 실행 식별자, 시작·종료 시각, 전체 상태 |
| 소스 실행 | 소스명, 상태, 호출량·제한 정보, 안전한 오류 분류 |
| 원문 | 출처 URL, 원문 식별자, 수집 시각, 게시 시각, 원문 보존 위치 |
| 관측값 | 원문 참조, 정규화 결과, 생성 시각 |
| 분석 결과 | 입력 실행·관측값 참조, 모델·프롬프트/규칙 버전, 근거 참조 |

파일 기반 `import-run`은 이 계약의 적재 준비 단계다. 매니페스트는 `palgam_ai.import_run.v1`이고, Block의 안정키·표시 필드와 **`collected` Evidence만의** channel 코드·URL·시각·발췌, 선택 분석의 version·nullable 점수·coverage·5축만 SQL로 옮긴다. fetch 상태는 SQL 컬럼이 아니며, `collected` 외 상태와 `skipped_evidence` 계보를 포함해 실행 파일에 남는다. 원문 전문과 실행·판독·버전 계보도 실행 파일에 남는다. 생성 SQL 실행은 운영자와 승인된 DB 권한의 책임이며, 필수 CI는 SQL 생성과 fixture 검증까지만 수행한다.

## 예외 처리

| 상황 | 동작 |
|---|---|
| 외부 API 실패 | 해당 소스를 `failed`로 기록하고 다른 소스를 계속 처리 |
| 응답 크기 초과 | 응답 본문을 저장·로그하지 않고 해당 소스를 실패로 기록 |
| 호출 한도 초과 | `rate_limited`로 기록하고 재시도 가능 시점을 남김 |
| 인증 누락·거부 | `auth_required`로 기록하고 다른 소스를 계속 처리 |
| 접근 차단·robots 정책 불허 | 우회하지 않고 `access_blocked`로 기록 |
| AI 호출 실패 | 분석 단계만 실패로 기록하며 수집 원문을 삭제하지 않음 |
| DB 쓰기 실패 | 실행을 실패 처리하고 재실행 시 중복 저장되지 않게 함 |

## Acceptance Criteria

- [ ] 각 이관 작업은 기존 모듈, 대상 영역, 관련 테스트를 명시한 하위 Issue를 가진다.
- [ ] 1차 수집 기반은 외부 API 호출 없이 고정 fixture 테스트로 파싱·페이지네이션·호출 제한·부분 실패를 검증한다.
- [ ] 2차 원문·증거 파이프라인은 원문 보존, 실행 식별자, 재실행 중복 방지 규칙을 검증한다.
- [ ] 3차 분석·트렌드 파이프라인은 고정 입력과 평가 데이터로 후보·점수·근거 연결을 검증한다.
- [x] HTML 수집기·`hs_*`와 `axis_score_ab.py`, `prototype_*`, `run_prototype.py`, `run_broad_discovery.py`를 이관 보류·연구 보관으로 분류하고, 운영 채택 재검토 조건을 Decision 002에 기록한다.
- [ ] DB 계약 변경은 PALGAM-BE Flyway 변경과 함께 검토된다.
- [ ] 필수 CI는 외부 API·유료 AI 호출 없이 통과한다.

## 관련 Decision

- 이관 과정에서 새 DB 테이블 또는 외부 저장소가 필요하면 별도 Decision을 작성한다.
- AI 모델·프롬프트·임베딩·유사도 임계값 선택은 기능 도입 시 별도 Decision으로 기록한다.
- `docs/decisions/002-collection-runtime-and-source-adoption.md`는 엔진 주입 경계, YouTube 공개 API의 페이지네이션, 운영 소스 채택 분류를 정의한다.
