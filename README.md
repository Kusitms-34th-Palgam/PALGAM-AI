# PALGAM-AI

PALGAM의 외부 신호 수집·분석·트렌드 산출 배치 워커다.

## 요구 환경

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL 16+ (PALGAM-BE가 Flyway로 관리)

## 로컬 실행

```sh
# 환경변수 준비 (.env는 커밋하지 않는다)
cp .env.example .env

# 의존성 설치
uv sync --group dev

# 사용 가능한 명령 확인
uv run palgam-ai --help
```

## 검증

```sh
uv run ruff check .
uv run pytest
```

필수 CI는 실제 외부 API 호출이나 유료 AI 호출 없이 통과해야 한다.
실제 연동 확인과 모델 품질 평가는 별도 통합 테스트로 분리한다.

## AI 이미지 배포 (#40)

배포 계약은 [`AI 워커 배포 Spec`](docs/specs/ai-worker-deployment.md)을 따른다.
`main` 반영은 서버에 자동 배포하지 않는다. 운영자가 `Deploy AI worker`
GitHub Actions 워크플로에서 `deploy=true`를 명시적으로 실행하면 검증 후 GHCR SHA 이미지를 게시하고
`/opt/palgam/ai/`에 AI 전용 Compose와 배포 스크립트를 설치해 `--help` smoke를
실행한다. BE의 Compose 프로젝트·DB는 조작하지 않는다. 자동 스케줄은 없다.

서버 운영자는 `deploy/ai.env.example`을 `/opt/palgam/env/ai.env`에 복사해
실제 값을 채우고 권한을 600으로 제한한다. 승인된 어댑터는
`/opt/palgam/ai/adapter`에 별도 공급한다. 전용 98G 볼륨
`/srv/palgam-data`가 마운트됐는지 확인한 뒤 `/srv/palgam-data/raw/ai`를
생성하고 워커 UID 10001이 쓰도록 권한을 부여한다. 스크립트는 마운트나
디렉터리가 없으면 중단한다. 현재 `/opt/palgam/ai`, `env/ai.env`, 어댑터는
서버에 아직 준비되지 않았다. GHCR에 대한 서버 pull 권한도
운영자가 제공해야 한다. SSH 배포에는 `DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS`,
`DEPLOY_SSH_PRIVATE_KEY` GitHub Secrets가 필요하다.

```sh
# 서버에서 SHA 고정 이미지 수동 재배포 또는 롤백 (기존 SHA는 deployed-tag에서 확인)
AI_IMAGE_TAG=sha-<40자-커밋-SHA> bash /opt/palgam/ai/deploy-ai.sh
# 실제 수집 없이 단발 실행 상태 확인
docker compose -p palgam-ai --env-file /opt/palgam/env/ai.env \
  -f /opt/palgam/ai/ai-compose.yaml --profile manual run --rm --no-deps worker --help
```

스크립트는 pull과 smoke 성공 후에만 `deployed-tag`를 갱신한다.
수집·분석·DB 적재 검증 전에는 `run-daily`나 00:00 스케줄을 운영하지 않는다.

## 수집 런타임

등록 공개 API는 `palgam-ai collect --query <질의> --source <소스>`로 명시적으로
선택해 실행한다. YouTube를 선택할 때는 실행 환경에 `YOUTUBE_API_KEY`를 주입한다.
키가 없으면 네트워크 요청 없이 `auth_required` 상태로 끝난다. 프론티어는
`palgam-ai collect-frontier --run-date YYYY-MM-DD --run-id <실행ID> --page-budget <상한>`으로
실행하며, 실행 요약만 표준 출력에 남긴다.

Instagram 프론티어와 검색으로 발견한 연결 원문은 `insane-search` 호환 fetch 어댑터를
배치 조립부에서 주입할 때만 실행한다. 승인된 엔진 패키지를 설치한 환경에서
`PALGAM_INSANE_SEARCH_FETCHER=패키지.모듈:호출가능객체`를 설정한다. 이 저장소는 엔진
경로나 브라우저 fallback을 고정하지 않는다. 수동 smoke는 승인된 엔진 환경에서만
수행하고, 키·쿠키·원문 전문은 출력하거나 커밋하지 않는다. 엔진이 차단·인증·호출 제한을
보고하면 우회하지 않고 각각 `access_blocked`, `auth_required`, `rate_limited`로 기록한다.

`palgam-ai collect-daily-discovery --run-date YYYY-MM-DD --data-root data`는
날짜별 프론티어를 체크포인트에서 재개하고 큐가 비었을 때 저장된 관측값의 발견 후보 ID를
`daily-discovery.json`에 한 번만 기록한다. 미방문 큐가 있으면 같은 날짜로
재실행해 이어가며, 확정된 날짜의 중복 실행은 거절한다.
이는 **수동 발견 명령**이며 분석이나 BE 적재를 하지 않는다. `run-daily`는
전체 자동 적재 경로가 연결되기 전까지 실패한다. 00:00 스케줄을 이 수동 명령에
연결해서는 안 된다. 승인된 fetch 어댑터와 영속 `data/` 볼륨이 필요하다.

발견 후보는 먼저 검토해 `{"schema":"palgam_ai.daily_candidate_selection.v1",
"candidate_ids":["선택한 후보 ID"],"discovery_sha256":"daily-discovery.json의 SHA-256"}`
형식의 파일로 선택한다. 발견 파일이 바뀌면 선택 파일도 새로 검토해야 한다.
`palgam-ai collect-daily-evidence --run-date YYYY-MM-DD --selection selection.json
--data-root data --query-budget 50`는 이 목록에만 검색·연결 원문을 수집한다.
`data/<date>/daily-candidate-evidence/`의 `entities.json`과 `original/` 원문은
저장 근거 분석기의 입력이며, 분석기는 파일 해시·후보 식별을 확인하고 외부 URL을
다시 요청하지 않는다. 날짜별 발견 후보 전체를 자동 점수화하거나 LG/시장 점수를
만들지는 않는다.

선택된 후보의 원문 체크포인트가 있으면 `palgam-ai analyze-daily-evidence
--run-date YYYY-MM-DD --data-root data`로 저장 근거 기반 E5 판독을 실행한다.
OpenRouter 모델 자격증명이 없으면 판독은 안전한 실패 상태로 남고, 판독이 없으면
점수는 null이다. 같은 원문·후보·모델·정책에서만 체크포인트를 재개한다. 모델
호출은 수집·DB 트랜잭션과 분리되며, 시장 M/LG O 및 상세 승인 입력은 이 명령이
생성하지 않는다.

검토된 상세 입력을 BE에 수동 적재할 때만 `load-reviewed-detail`을 사용한다.
`--detail`, `--market`, `--lg`, `--mapping`, `--enrichment`, `--approval` 파일을
모두 지정한다. 승인 JSON은 `schema=palgam_ai.reviewed_detail_approval.v1`,
`decision=approved`, `reviewer`, 그리고 앞의 다섯 입력 파일 바이트의 SHA-256을
이름별(`detail`, `market`, `lg`, `mapping`, `enrichment`)로 담는다. `PALGAM_DB_URL`은
BE Flyway가 아닌 DML 전용 DB 계정의 비밀 환경변수로 주입한다. 미승인·불완전
snapshot은 거부하고 V13 이상 계약의 완결 READY만 원자적으로 적재한다.
새 날짜 수집을 분석·검토 입력으로 자동 변환하는 기능은 아직 없으므로 이 명령이
`run-daily` 전체를 대신하지 않는다.

운영 채택 소스와 이관 보류·연구 보관 모듈의 분류는
[`Decision 002`](docs/decisions/002-collection-runtime-and-source-adoption.md)를 따른다.

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/PRD.md`](docs/PRD.md) | AI 워커가 담당하는 제품 범위 |
| [`docs/GROUND_RULES.md`](docs/GROUND_RULES.md) | 팀 공통 개발 원칙 |
| [`docs/specs/`](docs/specs) | 기능별 동작과 완료 조건 |
| [`docs/decisions/`](docs/decisions) | 기술적 의사결정과 근거 |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | 브랜치, 이슈, 커밋, PR 절차 |
| [`AGENTS.md`](AGENTS.md) | AI 개발 도구 작업 규칙 |

## 패키지 구조

```
palgam_ai
├── application/    수집·분석·트렌드 유스케이스와 배치 실행
│   ├── collection/
│   ├── analysis/
│   └── trend/
├── domain/         모델, 상태 전이, 점수·판정 규칙
│   ├── collection/
│   ├── analysis/
│   └── trend/
├── infrastructure/ 외부 소스, AI 모델, DB 접근, 설정
│   ├── collection/
│   ├── analysis/
│   └── persistence/
└── shared/         공통 설정, 로깅, 오류 타입
```

`application`은 유스케이스를 조립하고, `domain`은 외부 시스템을 알지 않는다.
`infrastructure`은 외부 API와 DB 접근을 구현한다. 상세 경계는
[`docs/GROUND_RULES.md`](docs/GROUND_RULES.md) 5절을 따른다.
