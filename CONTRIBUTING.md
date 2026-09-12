# CONTRIBUTING

개발 원칙은 [`docs/GROUND_RULES.md`](docs/GROUND_RULES.md)에 있다.
이 문서는 **실제 작업 절차**만 다룬다.

---

## 브랜치 전략

```
main   실제 배포 기준 브랜치
dev    개발 통합 브랜치
```

```
Issue → Branch → PR → dev → 통합 테스트 → main
```

- `main`, `dev`는 보호 브랜치다. 직접 Push와 Force Push를 금지한다.
- `dev` → `main` Merge는 릴리즈 시점에 진행한다.

### 브랜치 이름

```
prefix/이슈번호-description-with-dash
```

```
feat/21-trend-collection
fix/32-duplicate-document
refactor/45-analysis-pipeline
docs/51-update-collection-spec
```

브랜치 하나는 가능하면 Issue 하나만 담당한다. 관련 없는 작업을 섞지 않는다.

## Prefix

| Prefix | 사용 기준 |
|---|---|
| `feat` | 새로운 기능 추가 |
| `fix` | 버그 수정 |
| `docs` | 문서 수정 |
| `refactor` | 외부 동작 변경 없는 코드 리팩터링 |
| `test` | 테스트 추가 또는 수정 |
| `chore` | 설정, 의존성, 유지보수 |
| `ci` | CI/CD, 빌드, 배포 설정 |

## Issue

초기에는 팀 전체가 Feature 수준의 Issue를 만들고 담당자를 정한다. 담당자는 관련 Spec을 읽고 개발 가능한 단위로 Sub-Issue를 분리한다.

```
#11 트렌드 수집
├── #21 수집 소스 등록
├── #22 소스별 응답 정규화
├── #23 수집 실행 상태 기록
└── #24 중복 문서 방지
```

`Issue 하나 ≒ PR 하나`는 구현용 Task/Bug 기준이며 상위 Feature Issue는 예외다. 클래스나 메서드 수준으로 잘게 나누지 않는다.

제목은 `prefix: 한국어 설명` 형식을 쓴다. 예: `feat: 트렌드 수집 실행 기능`.

## 커밋

```
prefix(domain): 한국어 설명
```

```
feat(collection): GitHub 수집 어댑터 추가
fix(analysis): 임베딩 정규화 시 0 벡터 처리
refactor(trend): 점수 산출 파이프라인 분리
docs(spec): 수집 상태값 정의 추가
```

- 커밋 하나에는 하나의 논리적 변경만 포함한다.
- 기능·버그 수정 테스트는 해당 구현 커밋에 함께 포함한다.
- 이유가 코드만으로 드러나지 않으면 본문에 남긴다. 장기 기술 결정은 `docs/decisions/`에도 기록한다.
- 커밋 전 다음을 확인한다.

```sh
git diff --cached --check
git diff --cached --stat
```

## Pull Request와 리뷰

PR 제목은 Issue와 동일하게 `prefix: 한국어 설명`을 쓰고, 본문은 `.github/pull_request_template.md`를 따른다.

Merge 전: 관련 Issue 연결, Spec 확인, 필요한 문서 수정, 검증 완료, AI 생성 코드 직접 검토, 미해결 `blocking:` 없음, 필수 CI 통과, 작성자 외 1명 이상 승인을 확인한다.

리뷰 코멘트는 `blocking:` / `suggestion:` / `question:` / `nit:`으로 의도를 구분한다. AI Review Bot의 피드백은 Spec·재현·테스트·기술적 근거로 판단하며, 중요한 지적을 반영하지 않으면 이유를 Conversation에 남긴다.

## 검증

```sh
uv run ruff check .
uv run pytest
```

PR에는 **실행한 명령, 결과, 실행하지 못한 검증과 그 이유**를 구분해서 적는다.
