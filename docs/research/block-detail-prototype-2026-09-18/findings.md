# 블록 상세 프로토타입 실제 실행

작성: 2026-09-18
상태: 프로토타입 검증. 운영 API·DB 미변경.

## 산출 응답

검수 입력 [input.json](input.json)을 상세 조립기에 넣어 [response.json](response.json)을
생성했다. 화면에 고정한 필드만 포함하며 댓글과 개발용 실행 메타데이터는 제외한다.

| 영역 | 결과 |
|---|---:|
| 고객 기회 E5 | 38.33 |
| 시장성 M | 50.00 |
| LG Fit F | 58.33 |
| 경쟁 공백 G | 100.00 (0/1 파일럿) |
| LG 기회도 O | 58.33 |
| 상세 Overall | 48.89 |
| 최근 성장 | 6.96% |
| 과거 CAGR | null - 동일 범위 과거 실적 부족 |

상세 Overall은 기존 `block_analysis.overall_score`가 아니다. 프로토타입 화면에서
E5·M·O를 같은 비중으로 보여주는 별도 표시값이다.

## insane-search 병렬 원문 감사

[source-manifest.json](source-manifest.json)의 다섯 URL을 서로 다른 호스트끼리 병렬,
같은 호스트 안에서는 순차로 `insane-search` 전수 체인에 전달했다. 원문은 신뢰할 수
없는 데이터로만 읽었으며 전문은 저장하지 않고 접근 결과·본문 해시·기대 토큰 일치만
[source-audit.json](source-audit.json)에 보존했다.

| 근거 | 접근 | 기대값 확인 | 비고 |
|---|---|---|---|
| PureWow 직접 시험 | 성공 | Neakasa, cotton, polyester, silk 전부 확인 | `weak_ok`, raw+markdown |
| Neakasa 판매 발표 | 성공 | 1,272, GS SHOP 전부 확인 | 이해관계자 발표이므로 약한 Commitment만 허용 |
| Fortune Business Insights 시장 | 성공 | 3.45, 3.69, 7.01 전부 확인 | 실제 Chrome 폴백 성공 |
| LG Styler 공식 발표 | 성공 | Styler 확인, `HandySteamer` 문자열 불일치 | 기존 사람 검수는 유지하되 자동 감사는 부분 일치 |
| Philips 비교제품 | 성공 | ClearTouch Air, AirStretch 전부 확인 | 경쟁 동일과업 존재 근거 |

다섯 페이지 모두 접근 검증에는 성공했고 네 페이지는 지정한 기대 토큰이 전부
일치했다. LG 페이지는 `Styler`만 일치했으므로 소스 감사가 LG 기술점수를 자동으로
확정하지 않는다. 시장 페이지는 curl 경로 이후 Playwright 실제 Chrome 폴백에서
회수되었고 MCP 수동 개입이 필요한 페이지는 없었다.

## 실행 방법

```sh
uv run python scripts/build_block_detail_prototype.py \
  docs/research/block-detail-prototype-2026-09-18/input.json \
  docs/research/block-detail-prototype-2026-09-18/response.json

uv run --python 3.12 \
  --with 'curl_cffi>=0.15.0' --with beautifulsoup4 --with pyyaml \
  --with pypdf --with markdownify \
  python scripts/validate_block_detail_sources.py \
  docs/research/block-detail-prototype-2026-09-18/source-manifest.json \
  docs/research/block-detail-prototype-2026-09-18/source-audit.json
```

## 남은 한계

- E5 축 점수는 고정 평가 입력이며 이번 원문 감사가 자동으로 재채점하지 않는다.
- 시장 상대점수 50은 고정된 후보 3개 안에서의 파일럿 값이다.
- 과거 실적 CAGR, 독립 거래 원장, LG 원가·개발기간·채널 적합성은 아직 없다.
- 경쟁 공백 100은 기능 presence를 0/1로 본 파일럿이라 운영 점수로 승격할 수 없다.
- 원문 변경 시 감사 해시와 토큰 일치가 달라질 수 있으며 그것은 재현 실패가 아니라
  웹 자료 갱신으로 취급한다.
