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
