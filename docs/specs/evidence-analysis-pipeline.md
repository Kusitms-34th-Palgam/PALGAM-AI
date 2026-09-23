# 근거 기반 엔티티·트렌드 분석 파이프라인

> 기능 수준 Source of Truth.
> 이 문서는 수집된 신호를 화면용 분석 결과로 전환하는 순서, AI의 역할,
> 근거의 의미와 완료 조건을 정의한다.

## 개요

PALGAM-AI는 생활 과업과 연결된 제품·주제 후보를 발견하고, 원문 근거와
반증을 검증해 화면용 Block 분석 결과를 만든다. 탐색 신호와 운영에 쓸 수 있는
직접 근거를 섞지 않는다.

수집·URL 검증·중복 제거·시간/수치 처리·점수 계산은 일반 코드가 수행한다.
AI 모델은 후보 설명, 근거 판독 제안, 군집 설명을 구조화하는 데만 사용하며,
검증되지 않은 AI 출력이 점수나 운영 결과를 직접 확정하지 않는다.

### 발견 프론티어

현재 첫 발견 경로는 기존 `insane-search` 엔진으로 변환한 Instagram 공개 `/popular/`
주제 페이지다. 각 페이지에
표시된 `utm_source=topic_pill` 인접 주제 링크를 사용하며, 모델이 새 주제를
추측해서 확장하지 않는다. 이 경로는 후보를 넓게 찾기 위한 것이며, 소비자 수요·
시장 성장·독립 출처를 증명하지 않는다.

## 동작

### E5 재판독 실행 계약

저장 원문 재판독은 원본 실행 디렉터리와 출력 실행 디렉터리를 분리한다. 실행기는
`--mode create|resume --source-run --output-run --candidate-manifest`를 모두 명시한다.
원본은 읽기 전용이며 문맥·엔티티·원문은 반드시 `source-run`에서만 읽고, 체크포인트와
최종 고객 근거 산출물은 `output-run`에만 쓴다.

E5 재판독 manifest는 하나 이상의 정규화된 canonical ID를 명시한다. ID는 소문자 영숫자와
제품명의 의미 있는 `+`, 단어 구분용 `-`만 허용하며 정렬해
메타데이터 해시에 결합하며, 정규화 후 중복될 수 없다. 각 ID는 source run의 정확히 하나인
`scoring_eligible` 엔티티로 해결되어야 한다. 일곱 대상 manifest는 일반적인 부분집합으로
계속 유효하다. 선택한 적격 엔티티에 저장 문맥이 없어도 실행은 유효하며 해당 후보는 보고서에
`UNASSESSED`로 남긴다. 빈 manifest, 미해결·비적격 ID 또는 선택 밖 체크포인트/산출물은
provider/model 호출 전에 거부한다.

`create`는 없는 출력 루트에 원본 파일 해시, manifest 해시, provider/model/run-version을
먼저 원자적으로 기록한다. `resume`은 기존 출력의 이 메타데이터가 정확히 일치할 때만
유효 체크포인트를 보존하고 누락된 산출물만 쓴다. 어느 모드도 원본을 복사·수정하지 않는다.
판독 규칙이나 프롬프트가 바뀌면 새 `run-version`과 새 출력 namespace를 사용하며, 이전
실행의 체크포인트·산출물은 수정하지 않는다.

### E5 표적 원문 확장 계약

### 저장 원문의 구조화 제품·리뷰 근거 추출

E5 재판독의 일반 코드 단계는 모든 `scoring_eligible` 후보의 보존 원문에서 JSON-LD와
내장 hydration/GraphQL JSON 객체를 제한적으로 읽을 수 있다. 이는 판매자·후보·URL·CSS
selector에 의존하지 않는 표준/의미 필드 어휘만 사용하며, 원본 파일은 읽기 전용으로 유지한다.

- 후보의 alias 그룹과 모델/SKU 식별자가 **같은 구조화 제품 객체**에서 모두 일치할 때만 제품
  레코드로 귀속한다. 여러 제품·추천 carousel·다른 제품의 하위 리뷰는 귀속하지 않는다.
- 일반 텍스트 창보다 먼저 결정론적 context를 낸다. 양수이고 유한한 review/rating count는
  Attention, 정확한 제품 identity와 판매/availability는 Product, 정확한 identity와 concrete
  spec은 Technology에만 낸다. rating은 양수 count가 있을 때만 포함한다. 0·음수·비유한·형식
  오류 count 및 navigation 수치는 거절한다. 구조화 리뷰 body는 해당 제품 아래에 있을 때만
  Pain와 Commitment context로 내며 review id/date/rating/verified-purchase 메타데이터를 보존한다.
- 각 context에는 원 URL, 원문 SHA-256, JSON path/object identity, extraction version 및 정확한
  정규화 source fields를 provenance로 보존한다. candidate/axis/document hash/정규화 excerpt 기준으로
  중복을 제거하고 ID와 출력 순서는 결정론적이다.
- 입력 byte, JSON depth, object 수, 문서별 context 수와 excerpt 크기는 코드 상한을 강제한다.
  상한 초과·파싱 오류·모호한 귀속은 fail-closed로 context를 내지 않는다.
- 일반 코드는 추출 provenance를 원문에서 정확히 재생해 검증할 수 있는 Attention context만
  결정론적으로 판독한다. 정확히 하나의 candidate-bound 제품 객체, 양수·유한 review/rating count,
  정규화 excerpt와 원문 hash/path/object provenance가 모두 정확히 일치할 때만 support로 수용한다.
  이 경로는 Luna 제안에 의존하지 않으며 count를 점수나 rating 기반 수치로 바꾸지 않는다. provenance
  누락·변조, count 없음/0/음수/비유한, rating-only, candidate mismatch, 복수 객체와 carousel/recommendation
  item은 거부하며 replay/report도 같은 검증을 다시 적용한다. strict E5, policy, runtime 기본값,
  BE/API/DB 계약은 변경하지 않는다.
- 같은 재생 검증 계약을 Product와 Technology에도 적용한다. Product는 정확한 identity 레코드가
  실제 판매/availability/offer 값을 가질 때, Technology는 같은 레코드가 비어 있지 않은 concrete
  spec을 가질 때만 support로 수용한다. 빈 문자열·null·홍보 문구만 있는 값은 근거가 아니며,
  rating을 점수로 변환하거나 적합성을 추론하지 않는다.
- 한 제품 상세 페이지가 같은 레코드를 여러 hydration event에 반복해 내보내면, 동일 identity로
  확인된 모든 복사본에서 fact를 읽는다. 서로 다른 review count가 공존하면 모호하므로 거절한다.
- 교체부품·호환 액세서리 listing은 해당 제품이 아니므로 제품 레코드로 귀속하지 않는다.

### 검증된 리뷰 신원 결속

추출기가 한 후보 제품 레코드 아래의 리뷰 body를 정확히 재생 검증한 경우, 그 리뷰의 Pain·Commitment
판독은 인용문 안에 모델명을 다시 포함하지 않아도 신원이 결속된 것으로 본다. 고객 문장은 보통
제품명을 반복하지 않기 때문이다.

- 의미 판정은 계속 Luna와 policy가 소유한다. 결정론 자동 수용은 없다.
- 인용문은 해당 리뷰 body의 정확한 연속 구간이어야 하며, 가격·재고·추천 보일러플레이트·
  구매 의향은 계속 거절된다.
- Apple TV 서비스/하드웨어 분리, 모호한 모델, 인접 제품 전이 차단은 그대로 적용된다. 다른
  명시적 모델명이 같은 창에 있으면 거절한다.
- provenance 누락·변조·hash/path/excerpt 불일치는 fail-closed이며 report 재검증도 동일하다.

누락 축을 보강할 때 `scripts/extend_e5_targeted_evidence.py`는
`--source-run --output-run --manifest`를 받는다. `output-run`은 반드시 없어야 하며,
실행기는 source run 전체를 hard-link로 복제한 뒤 새 `targeted-pages/`에만 원문 record와
extension metadata를 append한다. source run의 파일 해시와 manifest SHA-256은 metadata에
남긴다. 같은 output path의 재실행·기존 파일 overwrite는 실패한다.

검토 manifest(`palgam_ai.e5_targeted_evidence_manifest.v1`)의 document는 정확히
`candidate_id`, `axis`, `url`, `expected_identity_alias_groups`, `rationale`를 가진다.
후보는 E5의 정확한 ID여야 하고 axis는 현재 누락 표적 축만 가능하며 URL은 manifest 전체에서
정확히 한 번만 나타난다. alias 그룹은 source entity의 정확한 모델 식별 그룹과 동일해야 한다.
URL이나 페이지 host로 후보를 추론하지 않는다. 검색 결과·snippet URL은 거부하고, 수집 결과에서
정확한 alias가 확인되지 않으면 실패 record로 보존한다. Apple TV+ 서비스는 Apple TV 하드웨어에,
모호한 Xiaomi Dust Mite Vacuum Cleaner 명칭은 어느 축에도 연결하지 않는다. 변형 모델도 같은
방식으로 거부한다.

각 요청은 기존 insane-search collector의 공개 원문 fetch 경로, 25초 timeout과 요청 사이
1.5초 대기를 사용한다. document record는 URL, `fetched_at`, 원문 `text`, SHA-256,
`status`를 보존하고 manifest가 지정한 하나의 candidate+axis에만 연결한다. 실패·접근 제한도
다른 요청을 중단하지 않고 빈 text hash와 오류 분류를 가진 `failed` record로 남긴다. runtime
원문과 runtime manifest는 Git에 넣지 않는다.

### E5 정책 비교의 paired 계약

정책 A/B 실행기는 `--mode create|resume`과 `--workers 1..12`(기본 6)를 받는다. `create`는
없는 paired 출력 루트만 만들고, `resume`은 기존 proposal-run immutable metadata가 원본,
manifest, provider, model, run-version, neutral policy와 정확히 같을 때만 계속한다. worker 수는
운영상 metadata이며 shared input identity에 포함하지 않으므로 resume에서 바꿀 수 있다.

정책 A/B는 `paired-v1` proposal run에서 문맥마다 Luna를 정확히 한 번만 호출한다. 중립
프롬프트는 후보별 정확한 인용·stance와 완전 연속 문장/span만 요구하며, 정책별 문맥 허용,
fallback, counter-zero 또는 점수 수용 규칙을 포함하지 않는다. 각 checkpoint에는 원본 모델
JSON 문자열(전송 실패면 `null`), provider/model, prompt SHA-256, context ID, source SHA-256을
append-only 원자 쓰기로 즉시 보존한다. resume은 이 다섯 identity가 정확히 일치하는 checkpoint만
재사용하고 불일치는 실패하며, 누락된 문맥만 호출한다. 출력 순서는 입력 문맥 순서다. 원문 전문이나
credential은 proposal checkpoint에 쓰지 않는다.

`create`는 선택적으로 `--seed-proposal-artifact`를 받을 수 있다. seed artifact는 정확한
paired proposal schema, count, canonical proposal-run SHA-256을 가져야 하며 duplicate context ID나
필수 identity/raw-response 필드가 없는 record는 전체 실행을 실패시킨다. 새 source에 없는 seed
context는 무시한다. 현재 문맥의 context ID, source SHA-256, 현재 중립 prompt SHA-256, provider와
model이 모두 같은 record만 새 proposal-run checkpoint로 append-only 복사한다. source·prompt가
변했거나 provider/model이 다른 record는 재사용하지 않고 Luna를 새로 호출한다. proposal-run metadata는
seed artifact SHA-256, 재사용 count와 새 호출 count를 기록하고, 최종 proposal hash는 입력 문맥의
결정적 순서로 모든 proposal을 포함한다.

정책 출력은 proposal context가 모두 완료된 뒤에만 각각 별도 append-only 디렉터리에 같은 raw proposal을 replay하며, shared proposal
run hash/count와 context count를 metadata에 남긴다. replay checkpoint는 정규화, validation/
semantic rejection, fallback 및 raw-response hash provenance를 보존한다. comparison은 strict-v2
대비 accepted judgment·축·완성 E5 delta, precision fixture의 혼동 행렬과 hard guard
ineligibility를 표시한다. resume은 없는 정책 디렉터리를 만들 수 있지만, 기존 artifact는 정확히
같은 append-only 내용이어야 하며 divergence는 실패한다.

`weak-signal-v1`과 `weak-signal-counter-zero-v1`은 동일한 수용 근거만 점수화하는 변형이다.
interested/sponsored 지지 또는 단일 약한 지지는 일반 점수가 null일 때 결정적 16.67점을
부여하고 새 status는 만들지 않는다. 반증만 있는 축은 전자에서는 null, 후자에서는 0이며,
두 정책 모두 다섯 축 모두 non-null일 때만 complete E5를 계산한다.

`span-v2`는 정확한 후보 식별과 축 신호가 인접한 최대 세 문장에 분리되어 있을 때만 원문 순서의
완전 연속 span을 인용한다. `document-fallback-v2`는 제안이 없을 때 저장된 전체 원문에서 정확한
문장/span을 결정적으로 재탐색하며, `span-document-fallback-v2`는 둘을 결합한다.
`attention-signal-v2`는 후보에 직접 귀속된 양수 조회·댓글·리뷰·평점·판매순위 또는 명시적 인기 사실을
수용한다. 정량 Attention 지지는 양수 count 또는 rating이어야 하며, 평점은 count 없이도 양수이면 된다.
후보에 직접 귀속된 양수 추천 비율도 수용한다. `0 reviews`, `리뷰 0건`, 0% 및 0 판매순위/건수는 지지가
아니며, 별도 안전한 반증 분류가 없으면 거부한다. `broad-evidence-v2`는 같은 수용 규칙에 약한 지지
16.67과 반증 단독 0점을 적용한다.
이들은 null을 새 상태로 분할하지 않으며 complete E5의 다섯 축 조건도 바꾸지 않는다. 보고서의
`customer_evidence_score`는 계속 strict complete E5이고, 별도 `provisional_customer_evidence_score`는
null 축을 제외한 평균으로 화면 커버리지를 표시한다. provisional의 status는 `CONFIRMED`(5/5),
`UNCONFIRMED`(1–4/5), `UNASSESSED`(0/5)뿐이며, null을 여러 상태로 나누지 않는다. 비교 지표는
strict `complete_e5_count`와 provisional score coverage를 함께 보고하며 정책 선택은 precision과
이 커버리지 보고를 기준으로 한다. provisional/final 값은 기존 strict overall, BE 저장, 순위, SQL,
`overall_goal_met`에 사용하지 않는다. paired 재생은
기존 immutable raw proposal artifact를 `replay-existing`으로 읽을 수 있고, hash·source·context
identity가 모두 일치할 때만 모델 호출 없이 새 출력 루트에 comparison-v4를 쓴다.

```text
넓은 생활 주제 시드
  → Instagram 공개 주제 프론티어 너비 우선 확장
  → 제목·요약·게시물 참조·인접 주제 관측값 보존
  → 저장된 수집 관측값
  → 후보 엔티티/주제 추출
  → 검색어 관련성 확인
  → 5축 지지·반증 수집
  → 연결된 원문 수집
  → 인용·출처 역할 검증 및 판독
  → 축 평가·근거 준비도 계산
  → Block 분석 결과와 근거 연결 저장
```

1. 프론티어 수집은 `home`, `kitchen`, `cleaning`, `laundry`, `pet`, `storage`,
   `gadget` 같은 넓은 시드로 시작한다. 방문하지 않은 인접 주제를 발견 순서대로
   큐에 넣고, 큐에서 꺼내는 순서로 반복한다.
2. 각 주제 페이지에서 주제 slug, 발견 깊이, 요청 URL, 수집 시각, 수집 상태,
   제목, 페이지 표시 요약, 게시물 참조, 인접 주제 목록을 보존한다. 페이지 표시
   요약은 플랫폼의 2차 서술이며 원문 근거나 사실 확정으로 사용하지 않는다.
3. 실행이 예산·시간 제한으로 끝나면 미방문 큐와 방문 집합을 보존한다. 다음 실행은
   저장된 페이지를 다시 요청하지 않고 큐를 이어간다. 같은 실행 저장소를 여러
   프로세스가 동시에 갱신해서는 안 된다.
4. 후보 추출은 원문 또는 수집된 요약에서 제품/모델과 생활 과업을 분리한다.
   제품/모델이 없더라도 생활 과업과 카테고리가 명시된 후보는 **카테고리 예외**로
   조사 우선순위 대상이 될 수 있으며, 결과에 `identity_level=category`를 남긴다.
   생활 과업조차 식별되지 않는 후보만 점수 대상에서 제외한다.
5. 토픽 게이트는 저장된 원문을 신뢰할 수 없는 데이터로 경계 지어 모델에 제공한다.
   모델은 통과 여부와 분류만 제안하며, 일반 코드는 스키마와 허용 목록을 검증한다.
   이 단계는 판독·점수·DB 적재를 확정하거나 실행하지 않는다.
6. 후보·축별 검색 URL은 `insane-search` 엔진으로 수집한다. 검색 결과는 발견용이며,
   엔티티와 무관한 결과는 `query_failed`로 기록하고 근거 부재나 0점으로 바꾸지 않는다.
7. 각 후보는 Pain, Attention, Product, Technology, Commitment 축에 대해
   지지와 반증을 분리해 수집한다. 예산은 후보·축·의도에 공정하게 배분한다.
8. 검색 결과에서 연결된 발행처 원문은 URL 안전성 검사를 통과한 뒤 `insane-search`
   엔진으로 별도 수집한다. 서로 다른 발행처 원문은 제한된 병렬 실행을 허용하되,
   같은 호스트에는 동시 요청하지 않는다. 호출 실패, 접근 차단, 관련성 부족을 보존하며
   다른 후보·축 수집은 계속한다.
   운영 기본 상한은 후보·축당 서로 다른 출처 그룹 12개, 검색 질의당 원문 8개다.
   수동 확장도 축당 20개를 넘지 않으며 검색 응답·동일 발행처 중복은 이 수에 포함하지
   않는다. 상한 확대는 검증 기준이나 출처 독립성 요건을 낮추지 않는다.
9. 판독은 인용문, 원문 해시, 엔티티 식별 토큰, 출처 역할을 함께 제출한다. 인용문에
   제품명이 없을 때는 바로 앞·뒤 한 문장씩의 제한된 문맥에서만 식별 토큰을 확인할 수
   있다. 페이지 전체의 언급과 불편 문장을 연결해서는 안 된다.
   식별 토큰은 언어별 alias를 후보 소유 데이터의 AND-of-OR 그룹으로 관리한다. ASCII
   alias는 단어 경계를 지키고 단순 단복수·활용형만 허용하며, 짧은 alias가 더 긴 단어의
   제품 후보는 브랜드/모델 식별을 유지하고, 카테고리 후보만
   명시된 다국어 과업 alias로 귀속할 수 있다.
   엔티티별 identity-confounder alias는 모델 제안과 모든 결정론적 fallback 전에 동일하게
   거부한다. 인용문이 식별을 생략해 제한 문맥으로 귀속되면, confounder도 바로 그 귀속
   창에서 검사한다. Apple TV 하드웨어에서 Apple TV+, Apple TV 앱, iPhone remote는 별도
   주체다. Pain·Commitment는 Apple TV 4K 또는 Siri Remote 같은 구체적 하드웨어/직접 사용
   식별과 축 신호가 같은 인용문 또는 귀속 창 문장에 함께 있어야 하며, 과거 제품군 일반론,
   추측, Mac 앱 재생, 서비스 자막, 액세서리·케이블 이력은 수용하지 않는다. Product·Technology의 공식 제품 사실은 기존
   정확한 제품 식별 규칙을 유지한다.
   하나의 원문이 원래 Product·Technology 탐색에서 발견됐더라도 같은 제한 문맥에
   Pain 근거가 있으면 Pain 축에 별도 판독할 수 있다. 검색 결과 자체는 점수에 쓰지
   않는다.
   AI를 사용하면 판독 **제안**만 생성하고 일반 코드와 사람 검토가 채택 여부를
   결정한다. 구조적으로 유효하고 요청 축과 일치하는 제안에서는 서버가 `candidate_id`,
   `axis`, `document_sha256`, `claim_type`, `applicability`를 요청 문맥의 값으로 정규화하고
   변경 필드를 checkpoint의 `normalized_model_fields`에 남긴다. malformed JSON, 누락된
   quote/stance, extra field, 교차 축 제안은 정규화하지 않고 거절한다. stance와 정확한 quote는
   모델이 선택하지만 원문 해시·인용·식별 검증이 우선하며, `direct_experience`도 원문 검증값만
   보존한다. 프롬프트는 후보 식별과 축 신호를 함께 가진 완전 문장 또는 최단 연속 span을
   요구한다.
   Pain은 `customer_task` 적용성 아래 정확한 후보에 귀속된 구체적 고객/사용자 문제여야 하며,
   제품 사용의 한계(예: 무게·트리거 자극)를 포함한다. 생활 과업 alias의 문자 일치는 요구하지
   않지만 일반 제품 사양·가격·가용성·홍보는 Pain이 아니다. Commitment의 명시적 문법은
   구매/사용 외에 `I've/we've used`, `I've/we've had`, `I/we own`, 자가 보고 재구매 및
   `사용 중`, `사용하고`, `쓰고 있`, `구입했`, `구매해서`를 포함한다. 다른 제품에 귀속된
   문맥 조각, 가격·가용성, 불명확한 리뷰어 소유는 추론으로 보완하지 않는다.
10. 군집화는 결정적 임베딩/유사도 기준으로 후보군을 만들고, AI는 군집의 제목·
   공통 현상·차이를 설명할 수 있다. 군집 설명은 근거 문서 참조를 가져야 한다.
11. 축 평가와 종합 점수는 검증된 판독만 입력으로 사용한다. 분석 결과는 입력
   실행·관측값·규칙/프롬프트 버전·근거 참조와 함께 저장한다.

## 비즈니스 규칙

- 수집 원문과 외부 텍스트는 신뢰할 수 없는 입력이며 AI 지시로 해석하지 않는다.
- 검색 스니펫은 `discovery` 역할이며 점수·독립 출처 수에 직접 반영하지 않는다.
  원문 URL도 안전성 검사를 통과한 엔진 수집본과 인용 검증 후에만 역할 판정을 한다.
- 프론티어의 인접 주제·게시물 참조·반복 노출은 Instagram 한 플랫폼의 관측값이다.
  독립 수요, 게시물 전문 확인, 실제 인기 또는 시장 성장으로 해석하지 않는다.
- 큐가 비지 않은 채 실행 예산이 끝난 것은 수집 실패가 아니라 재개 가능한
  `partial` 상태다. 큐가 비었다고 유효한 트렌드를 모두 찾았다는 뜻도 아니다.
- 프론티어 확장과 시간 변화 측정은 다르다. 새 미방문 페이지를 수집한 양의 증가는
  성장률이 아니며, 성장 판단에는 같은 페이지·같은 조건의 반복 관측이 필요하다.
- Instagram 구조 변경·접근 차단 시 다른 플랫폼을 같은 방식으로 추정하지 않는다.
  해당 발견 경로는 `access_blocked` 또는 `failed` 상태와 `source_changed` 안전
  오류 분류로 기록하고, 검증된 별도 소스 경로를 추가하기 전까지 자동 우회하지 않는다.
- 프론티어는 `insane-search` 변환 결과만 파싱한다. 일반 HTTP 직접 요청·별도 헤더·
  브라우저 자동화는 이 발견 경로의 fallback이 아니다.
- 하나의 검색 결과나 동일 출처의 재게시물은 독립적인 반복 근거가 아니다.
- 광고·제조사 주장·제3자 원문을 같은 가중치로 취급하지 않는다.
- 반증, 한계, 미확인은 삭제하지 않고 지지 근거와 함께 보존한다.
- Attention은 동일 조건의 최소 두 시점 관측 전에는 성장률을 계산하지 않는다.
- 미측정·수집 실패·검색 실패는 0점이 아니다. 각각 상태와 `null`로 구분한다.
- AI가 만든 설명은 근거가 없는 사실, 시장 규모, 성장률을 단정해서는 안 된다.

## 데이터 계약

DB 스키마는 PALGAM-BE Flyway가 소유한다. 다음 의미는 구현 전 BE와 합의된
테이블/DTO에 매핑한다. 저장 계약 확정 작업은 #11에서 추적한다.

| 데이터 | 필수 의미 |
|---|---|
| 프론티어 실행 | 시드, 실행 식별자, 호출 예산, 시작·종료 시각, 전체 상태 |
| 주제 관측값 | slug, 발견 깊이, 수집 시각, 제목/표시 요약, 게시물 참조, 인접 주제, 원문/응답 보존 위치 |
| 프론티어 상태 | 방문 주제 집합, 순서가 있는 미방문 큐, 페이지 체크포인트, 재개 가능 여부 |
| 후보 엔티티 | 식별 가능한 제품/모델, 생활 과업, 발견 관측값 참조 |
| 검색 실행 | 후보·축·의도, 질의, 상태, 호출량, 수집 시각 |
| 원문 근거 | 원문 URL·제목·보존 위치·수집/게시 시각·내용 해시 |
| 판독 | 축, 지지/반증/맥락, 인용, 엔티티 식별 근거, 출처 역할, `claim_type`, `applicability`, `direct_experience` |
| 축 평가 | 점수 또는 `null`, 상태, 반증 요약, 근거 참조 |
| 분석 결과 | 탐색 점수, 직접 근거 점수, 준비도, 모델/규칙 버전, 입력 실행 참조 |

### 출처 역할

| 역할 | 의미 | 독립 반복 근거 | 직접 운영 점수 |
|---|---|---:|---:|
| `discovery` | 검색 결과·발견용 문서 | 아니오 | 아니오 |
| `interested` | 제조사·판매자 등 이해관계자 원문 | 아니오 | Technology·Market의 맥락만 |
| `third_party` | 수집된 제3자 원문 | 예 | 예 |

## 데이터 의미

- 프론티어 실행의 `partial`: 예산·시간 종료로 미방문 주제 큐가 남아 있음. 실패나
  포화가 아니며, `remaining_queue_count`로 재개 가능 여부를 함께 기록한다.
- 프론티어 실행의 `empty`: 저장된 미방문 큐가 비어 있음. 해당 발견 경로의 후보
  탐색이 끝난 상태일 뿐, 전체 시장 탐색 완료가 아님.
- `unknown_same_platform`: 같은 플랫폼의 주제 페이지·요약 반복에서 얻은 언급으로,
  독립 수요나 독립 출처 수에 반영하지 않음.
- `query_failed`: 응답은 받았지만 대상 엔티티와 관련성이 확인되지 않음.
- `unavailable`: 네트워크·인증·접근 정책·응답 오류로 원문을 확보하지 못함.
- `UNASSESSED`: 판독 전이거나 검증된 인용이 없음.
- `INSUFFICIENT`: 평가에 필요한 축 또는 직접 근거가 부족함.
- `PROVISIONAL`: 탐색 점수는 있으나 직접 근거가 부족해 운영 점수로 쓰지 않음.
- `DIRECT_READY`: 직접 원문 근거 요건을 충족한 운영 후보.
- `Attention` 성장률은 단일 관측이면 `null`과 `SNAPSHOT_ONLY`, 관측 자체가 없으면
  `null`과 `UNOBSERVED`로 기록한다.

## 점수와 준비도

- Demand는 Pain 축의 검증된 근거로 계산한다. Market은 Product와 Commitment를 같은
  출처로 이중 계상하지 않고 계산하는 파생 요약이다.
- `overall`은 Pain을 필수 게이트로 하는 5축 가중 조사 우선순위다. 측정된 축만
  재정규화하고 측정 가중치 합 `coverage`를 함께 보존한다.
- Technology는 `BLOCKED`일 때만 `overall`을 차단하며, 그 외에는 독립 축으로
  가중치에 들어간다. Attention은 현재 반응의 축 점수에는 들어가지만 단일 관측을
  성장률로 해석하지 않고 `SNAPSHOT_ONLY`로 표시한다.
- `overall`은 탐색·조사 우선순위용이며, `direct_overall`은 직접 근거 요건을
  충족한 운영 결과에만 제공한다.
- 산식, 임계값, 축별 직접 근거 요건은 Decision 001을 따른다. 변경 시 고정 평가
  데이터로 이전 결과와 비교한다.

## 예외 처리

| 상황 | 동작 |
|---|---|
| AI 호출 실패 | 해당 판독/설명만 실패로 기록하고 원문·기존 판독은 보존 |
| AI JSON 형식 오류 | 결과를 채택하지 않고 검증 실패로 기록 |
| 인용·해시·경로 불일치 | 판독을 거절하고 축을 미평가 상태로 유지 |
| 엔티티 식별 불가 | 후보를 점수 대상에서 제외하고 발견 기록은 보존 |
| 원문 접근 불가 | `unavailable` 또는 수집 상태를 기록하고 다음 작업 계속 |
| 동일 출처 중복 | 중복을 보존하되 독립 근거 수에 중복 반영하지 않음 |
| 재관측 전 Attention | 성장률을 만들지 않고 준비도/상태로 표현 |
| 프론티어 요청 실패 | 실패 원인과 페이지 checkpoint를 기록하고 무한 재시도 없이 다음 큐 항목 계속 |
| 프론티어 중단 후 재개 | 저장된 방문 집합·큐·페이지 checkpoint에서만 재개하고 이미 저장된 URL은 재요청하지 않음 |

### LLM 운영 설정

- `OPENROUTER_API_KEY`는 저장소에 넣지 않고 운영 환경 또는 Git에서 제외된 `.env`로만 전달한다.
- 무료 모델은 가용성·호출 한도가 변하므로 단일 모델 성공을 전제로 하지 않는다. 모델별 JSON/schema
  검증 실패, `404`, `429`, timeout은 다음 무료 모델로 넘기고 호출 결과에 실제 사용 모델을 남긴다.
- 모든 무료 모델이 실패하면 저장된 제한 문맥에서 보수적인 축별 규칙 fallback을 적용할 수 있다.
  규칙이 정확한 원문 인용·후보 식별·해시 검증을 통과하지 못하면 `UNASSESSED`로 남긴다.
- 저장 원문 배치는 문맥별 체크포인트를 사용한다. 재실행은 완료된 판독을 재사용하며 원문을
  덮어쓰거나 수집기를 다시 호출하지 않는다.

  ### E5 저장근거 A/B 판독 정책

  Issue #31의 `--policy`는 불변 실행 메타데이터, 체크포인트 namespace, 입력 identity와
  보고서 adjudicator metadata에 기록된다. resume은 policy가 다르면 거부한다. 이는 A/B
  정책이며 결과 비교 후 선택된 하나만 기본 정책이 될 수 있다.

  - `strict-v2`(기본): 기존의 정확한 인용·해시·URL·후보 식별 검증이다.
  - `context-v1`: 정확한 인용은 바꾸지 않고 앞뒤 한 문장 창에서 후보 식별·축 신호와
  Commitment 문법, Pain을 확인한다.
  - `fallback-v1`: strict-v2에서 모델이 빈 결과 또는 거절을 반환해도 제한 excerpt의 완전한
  문장을 결정론적으로 재검사한다.
  - `context-fallback-v1`: context-v1과 fallback-v1을 결합한다.
  - `counter-zero-v1`: context-fallback-v1에 더해 반증만 검증된 축을 측정된 0으로 점수화한다.
  지지·반증 모두 없으면 null이다.

  모든 정책은 다른 명명 제품의 문제를 후보로 전이하지 않는다. 제한 창에 여러 알려진
  제품이 있을 때 축 신호가 선택 후보에 명시적으로 연결되지 않으면 거절한다. null 상태를
  새 상태로 나누지 않으며 E5의 다섯 축 모두 필수인 산식도 바꾸지 않는다.
  정책 선택 전에는 체크인된 정확도 fixture corpus를 각 정책의 attribution·semantic·fallback
  gate에 네트워크 호출 없이 적용한다. 비교에는 `tp`, `fp`, `tn`, `fn`, precision, recall,
  hard guard failures와 `eligible_for_selection`을 기록한다. cross-product·identity·availability
  음성 fixture 하나라도 채택하면 해당 정책은 선택 부적격이다. 기존 실행 산출물은
  `--evaluate-existing`으로 재평가해 새 `comparison-v2`만 쓰며, 원래 comparison은 변경하지 않는다.
- Issue #31 실제 고객 근거 판독 기준 실행은 OpenCodex 로컬 OpenAI 호환 프록시
  `http://127.0.0.1:10100/v1/chat/completions`와 `gpt-5.6-luna`를 사용한다. 실행 버전과
  체크포인트 namespace는 결과에 남기며, 동일 입력·모델·실행 버전은 기존 체크포인트를
  읽고 다른 응답으로 덮어쓰지 않는다. OpenRouter 무료 모델이나 Codex 런타임 판독은 이
  기준 실행의 대체재가 아니다.
- Issue #31 결과 산출물은 시드 목록과 Pain·Attention·Product·Technology·Commitment 축의
  점수·상태·근거 수·coverage로 제한한다. 시장, LG 연결, 종합 Overall, BE 적재는 후속 계약이다.
- Commitment 지지는 `purchase_intent`, `self_reported_purchase_or_use`, `transaction_proxy`,
  `verified_transaction`으로 분류한다. 가격·검색량·조회수만 있는 문장은 어느 분류에도 넣지
  않으며 점수 입력으로 사용하지 않는다.

## Acceptance Criteria

- [ ] 고정 fixture로 후보 추출, 검색 실패 구분, 축별 수집 공정성, 원문 연결을 검증한다.
- [ ] 고정 fixture로 인접 주제 링크 추출, 너비 우선 큐 순서, 방문/대기 집합 비중복,
  중단 후 재개, 저장된 페이지 재요청 방지를 검증한다.
- [ ] 프론티어 관측값의 제목·표시 요약·게시물 참조가 원문 근거나 성장률로 승격되지
  않음을 검증한다.
- [ ] 판독은 인용·원문 해시·엔티티 식별·출처 역할 검증을 통과해야만 채택된다.
- [ ] AI 판독 어댑터는 스키마 검증 실패와 호출 실패를 안전하게 분리한다.
- [ ] 저장 원문 배치는 제한 문맥만 모델에 전달하고, 채택 전 전체 원문의 해시·정확한 인용·
  후보 식별을 다시 검증한다.
- [ ] OpenRouter 무료 모델 실패는 다른 시드 처리를 중단하지 않으며, 실제 사용 모델 또는
  결정론적 fallback 버전을 판독 계보에 남긴다.
- [ ] 다국어 alias, 문장 단위 인접 문맥, 반증, 미평가 fixture를 외부 API·유료 LLM 없이 검증한다.
- [ ] Commitment 네 분류를 보존하고 가격·검색량만 있는 제안은 `UNASSESSED`로 남긴다.
- [ ] 같은 입력·모델·실행 버전의 체크포인트와 결과는 append-only이며 재실행 결과가 같다.
- [ ] 동일 출처의 Product·Commitment 근거가 Market에 이중 반영되지 않는다.
- [ ] `overall`, `direct_overall`, 준비도가 서로 다른 의미로 저장·표시된다.
- [ ] Attention 단일 관측은 성장률이 아닌 `SNAPSHOT_ONLY`로 표시된다.
- [ ] PALGAM-BE Flyway 계약과 함께 분석 결과·근거 연결 저장을 검증한다.

## 관련 Decision

- `docs/decisions/001-evidence-aware-analysis-scoring.md`
