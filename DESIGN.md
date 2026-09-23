# Design
## Source of truth
- Status: Draft
- Last refreshed: 2026-09-18
- Primary product surfaces: 트렌드 맵, 블록 상세 우측 패널, 근거 상세 화면
- Evidence reviewed: 사용자 제공 트렌드 맵/상세 패널 시안, `docs/PRD.md`, `docs/specs/block-analysis-scoring.md`, `docs/specs/evidence-analysis-pipeline.md`, PALGAM-BE `docs/specs/blocks-api.md`, `docs/specs/persistence-erd.md`, `docs/research/block-detail-panel-data-feasibility-2026-09-18.md`

## Brand
- Personality: 신중하고 분석적인 LG 내부 의사결정 도구. 화려함보다 근거와 상태 구분을 우선한다.
- Trust signals: 원문 링크, 독립 출처·반증·미확인 개수, 기준 기간, 분석/산식 버전, 데이터 범위 경고.
- Avoid: 부분 점수를 성공 확률처럼 표현, 미확인을 0점 처리, 검색 관심도를 시장 규모로 표현, 공개 정보만으로 LG 내부 실행 가능성을 단정.

## Product goals
- Goals: 사용자가 블록을 클릭한 뒤 점수의 이유와 한계, 시장의 범위, LG 연결 가설, 재현 정보를 빠르게 판단한다.
- Non-goals: 한 패널에서 모든 원문을 읽게 하기, 하나의 숫자로 사업 출시 결정을 자동화하기, 근거가 없는 시장·LG 지표를 생성하기.
- Success signals: 사용자가 10초 안에 점수 의미와 미확인 항목을 설명할 수 있고, 1회 클릭으로 원문과 산출 이력을 확인할 수 있다.

## Personas and jobs
- Primary personas: LG 사업부 기획자, 신사업/트렌드 리서처, 분석 결과 검토자.
- User jobs: 왜 이 후보가 올라왔는지 검토, 다음 조사가 필요한지 결정, 시장·LG 연결 가설의 근거 확인, 재실행 결과 비교.
- Key contexts of use: 넓은 데스크톱 트렌드 맵에서 여러 블록을 빠르게 비교하는 세션.

## Information architecture
- Primary navigation: 트렌드 맵 → 블록 클릭 → 우측 상세 패널 → 섹션별 근거 목록/원문.
- Core routes/screens: 트렌드 맵, 블록 상세 패널, 전체 근거 화면, 분석 이력 비교 화면.
- Content hierarchy: 조사 우선순위와 coverage → 고객 기회 근거 → 시장성 → LG 기회도 → 재현성 → 협업 댓글.

## Design principles
- Principle 1: 숫자보다 숫자의 의미와 상태를 먼저 표시한다.
- Principle 2: 확인됨·잠정·미확인을 색과 문구로 동시에 구분한다.
- Principle 3: 패널에는 대표 근거와 개수만, 원문은 드릴다운으로 분리한다.
- Principle 4: 시장성·고객 기회·LG 기회도를 하나의 합성 점수로 뭉치지 않는다.
- Tradeoffs: 정보량을 줄이기 위해 패널에서는 축별 모든 원문과 실행 로그를 숨기되, 링크로 완전한 감사 경로를 제공한다.

## Visual language
- Color: LG crimson을 주요 액션과 핵심 수치에 사용. 확인됨은 green, 잠정은 amber, 미확인은 cool grey.
- Typography: 한국어 가독성이 높은 sans-serif. 제목/핵심 수치/상태/설명 순으로 4단계 위계.
- Spacing/layout rhythm: 8px 기반 간격, 섹션 24px, 카드 내부 16px. 우측 패널 폭은 약 520~620px 기준.
- Shape/radius/elevation: 카드 반경 12px, 얕은 border, 패널만 중간 elevation.
- Motion: 패널 진입과 아코디언에 짧은 150~200ms transition. 상태 변화에 장식적 motion을 쓰지 않는다.
- Imagery/iconography: 선형 아이콘만 사용. 시장성 그래프 외 장식 이미지는 쓰지 않는다.

## Components
- Existing components to reuse: 사업 유형 badge, bookmark, score block, comment block, section card, text link.
- New/changed components: ScoreMeaningBadge, EvidenceSummaryRow, EvidenceStatusChip, MarketEvidenceChart, LgOpportunityStatusCard, ProvenanceFooter.
- Variants and states: confirmed/provisional/unknown, pending/partial/scored, exact/adjacent/low scope, loading/empty/error.
- Token/component ownership: 실제 프런트 저장소가 확인되면 기존 token과 component ownership에 맞춘다. 이 저장소는 데이터 의미를 소유한다.

## Accessibility
- Target standard: WCAG 2.1 AA 수준을 기본 목표로 한다.
- Keyboard/focus behavior: 패널 열기·닫기, 섹션 근거 링크, 북마크, 원문 링크를 탭 순서로 접근 가능하게 한다.
- Contrast/readability: 상태를 색만으로 구분하지 않고 텍스트와 아이콘을 함께 사용한다.
- Screen-reader semantics: 패널은 dialog/aside 문맥을 명확히 하고 섹션 heading, chart summary, 상태 문구를 제공한다.
- Reduced motion and sensory considerations: reduced-motion 환경에서는 패널/아코디언 전환을 즉시 처리한다.

## Responsive behavior
- Supported breakpoints/devices: 1440px 이상 데스크톱을 우선한다. 1024~1439px에서는 패널 폭을 줄이고 지도 영역을 dim 처리한다.
- Layout adaptations: 모바일/소형 화면에서는 우측 패널 대신 전체 화면 상세로 전환한다.
- Touch/hover differences: hover에만 있는 설명을 만들지 않고 정보 아이콘은 클릭/탭으로 열린다.

## Interaction states
- Loading: 섹션별 skeleton. 점수를 이전 값으로 잠깐 보여주지 않는다.
- Empty: `미확인`과 이유, 확보 방법을 표시한다.
- Error: 실패한 소스 범위와 나머지 결과의 유효 범위를 알린다.
- Success: 확인된 근거 수와 분석 시각을 갱신한다.
- Disabled: 시장 정의나 내부 LG 입력이 없으면 단일 점수 액션을 비활성화하고 이유를 표시한다.
- Offline/slow network, if applicable: 캐시된 분석임을 시각과 함께 표시하고 원문 열기만 제한한다.

## Content voice
- Tone: 단정적 홍보 문구보다 관측·판정·한계를 짧고 명확하게 쓴다.
- Terminology: `조사 우선순위`, `근거 커버리지`, `구매·사용 행동`, `인접 시장 참고`, `판단 보류`, `미확인`을 사용한다.
- Microcopy rules: `없음`과 `미확인`을 구분하고, 성장률·시장규모·LG Fit은 기준 기간과 범위를 함께 쓴다.

## Implementation constraints
- Framework/styling system: 프런트 저장소가 이 작업 공간에 없어 미확정. 새 UI 구현 전 실제 프런트 규칙을 확인한다.
- Design-token constraints: 기존 스크린의 LG crimson, grey surfaces, business type colors를 우선 재사용한다.
- Performance constraints: 패널 기본 응답에는 근거 전문을 넣지 않고 요약과 개수만 반환한다. 근거 목록은 페이지 조회한다.
- Compatibility constraints: 현행 `GET /api/blocks/{blockId}`의 기존 필드를 깨지 않고 추가 계약을 버전 관리한다.
- Test/screenshot expectations: 부분/완결/미산출, 시장 exact/adjacent/empty, LG assessable/hold 상태의 fixture와 screenshot을 검증한다.

## Open questions
- [ ] 실제 프런트 저장소와 디자인 토큰 소유자를 확인한다 / 프런트 담당 / 구현 일관성
- [ ] 시장 데이터 라이선스와 허용 가능한 보고서 공급자를 정한다 / 제품·법무 / 시장 그래프 운영 가능성
- [ ] LG 내부 역량 데이터의 owner와 검토 주기를 정한다 / LG 사업부 / 기회도 산출 가능성
- [ ] 판독-근거-분석 버전을 잇는 BE 스키마를 확정한다 / AI·BE / 재현성
- [ ] `lgConnection.type` 상태 어휘와 승인 주체를 확정한다 / 제품 / API 계약
