# AI 워커 독립 배포 (#40)

## 목적과 경계

PALGAM-AI는 BE의 `/opt/palgam/compose/compose.yaml`, `palgam` Compose 프로젝트, PostgreSQL 컨테이너와 데이터 볼륨을 변경하지 않는다. AI 전용 `/opt/palgam/ai/` 구성과 `palgam-ai` 프로젝트를 사용한다. 이미지는 main 검증(`uv run ruff check .`, `uv run pytest`) 후 커밋 SHA 태그로 GHCR에 게시한다. CI는 외부 수집, 유료 모델 호출, 실 DB에 접속하지 않는다.

## 실행 계약

- 단발 작업만 `docker compose -f /opt/palgam/ai/ai-compose.yaml --env-file /opt/palgam/env/ai.env run --rm worker <명령>`으로 실행한다. 기본 명령은 `--help`이며 데몬과 자동 스케줄은 없다.
- 서버에서 확인한 마운트 지점은 `/srv/palgam-data`이며, 전용 98G 볼륨의 하위 디렉터리 `/srv/palgam-data/raw/ai`를 `/app/data`로 바인드 마운트한다. 원문과 실행 계보는 이 디렉터리에만 보존한다. 배포 전 운영자가 볼륨 마운트를 확인하고 `ai` 디렉터리를 워커 UID 10001이 쓰도록 준비한다. 배포 스크립트는 상위 볼륨 마운트 또는 디렉터리가 없으면 중단하며 루트 볼륨에 데이터 디렉터리를 생성하지 않는다. `/opt/palgam/env/ai.env`는 서버에서만 생성하며 이미지와 CI에 포함하지 않는다. Compose는 명시한 작업용 키만 컨테이너에 전달하고 GHCR 인증 토큰은 전달하지 않는다.
- 승인된 `insane-search` fetch 어댑터는 서버의 `/opt/palgam/ai/adapter`에 운영자가 별도로 공급한다. `/app/adapter` 읽기 전용 마운트와 `PYTHONPATH=/app/adapter`를 통해 `PALGAM_INSANE_SEARCH_FETCHER=패키지.모듈:호출가능객체`로 지정한다. 미설정 또는 로딩 실패는 기존 setup 오류로 끝나며 대체 수집을 시도하지 않는다. 배포는 엔진을 설치하거나 복사하지 않는다.
- 현재 `run-daily`는 전체 분석·DB 적재를 수행하지 않는다. #39와 BE 승인 조회 계약을 함께 검증하기 전에는 Asia/Seoul 00:00 스케줄을 설정하지 않으며, 수동 `run-daily`도 운영 완료 증거로 취급하지 않는다.
- 검토된 상세를 수동으로 적재할 때만 별도 BE DML 전용 계정의 `PALGAM_DB_URL`을 서버 비밀 설정으로 주입한다. AI Compose는 외부 BE 네트워크 `palgam_internal`에 접속해 `postgres` 호스트를 사용하며 BE Compose·DB 컨테이너를 변경하지 않는다. 자격증명은 환경 설정으로만 전달하고 로그/이미지에 남기지 않는다.

## 배포와 실패

- `main` 반영만으로 서버를 변경하지 않는다. 서버 자격증명·어댑터·데이터 볼륨을 공급하고 검증한 뒤 운영자가 `Deploy AI worker` 워크플로의 `workflow_dispatch`에서 `deploy=true`를 명시할 때만 현재 main SHA 이미지를 빌드·게시한다. 배포는 AI 전용 SSH 디렉터리에 Compose와 스크립트를 올리고 지정 SHA를 pull한 다음 단발 `--help` smoke를 실행한다. 실행 중인 BE/DB를 재시작하거나 `docker compose down` 하지 않는다.
- 배포 성공 시 SHA를 `/opt/palgam/ai/deployed-tag`에 기록한다. 실패하면 기록을 갱신하지 않는다. 기록된 이전 SHA 또는 운영자가 지정한 검증된 SHA를 동일 스크립트에 넘겨 재배포한다. 원문 데이터와 서버 비밀정보는 그대로 둔다.
- 현재 `/opt/palgam/ai`, `/opt/palgam/env/ai.env`, 어댑터는 미설치 상태다. 실제 서버 smoke, 이미지 pull, GHCR 인증, 롤백은 운영 자격증명과 서버 접근이 필요한 별도 검증이다. CI는 컨테이너 빌드와 구성 정적 검사까지만 한다.

## 완료 조건

- AI 이미지가 SHA로 고정되고 BE Compose, DB 볼륨, BE 컨테이너를 참조하거나 수정하지 않는다.
- CI lint/test는 외부 API·유료 AI·실 DB 없이 통과한다.
- 단발 smoke 및 이전 SHA 재배포 절차가 재현 가능하다. 00:00 자동 실행은 비활성이다.
