# 상위 시드 3개 실제 E5/M/O 점수 파일럿

작성: 2026-09-18
상태: `PROVISIONAL_RESEARCH_SCORE`. 운영 점수·DB·API를 변경하지 않는다.

## 결과

공개 원문 조사를 끝까지 진행하고, 기존 5축과 시장성·LG 기회도를 모두 숫자로 채웠다.

| 의사결정군 | 후보 | E5 | M | F | G | O | Overall |
|---|---|---:|---:|---:|---:|---:|---:|
| 상위 동순위군 | Neakasa 흡착 스티머 | 38.33 | 50.00 | 58.33 | 100 | 58.33 | **48.89** |
| 상위 동순위군 | Veilexor 양동이 세탁 장치 | 20.00 | 50.00 | 75.00 | 100 | 75.00 | **48.33** |
| 2군 | Breville Oracle 자동화 | 20.00 | 50.00 | 33.33 | 100 | 33.33 | **34.44** |

산술 순위는 Neakasa > Veilexor > Breville이다. 그러나 Neakasa와 Veilexor 차이는 0.56점뿐이라
사업적으로 구분 가능한 차이라고 볼 근거가 없다. 이번 파일럿에서는 3점 이내를 같은
`TOP_TIER`로 표시한다.

## 점수가 만들어진 방식

```text
E5 = (Pain + Attention + Product + Technology + Commitment) / 5
M  = 0.50×시장규모 + 0.25×최근성장 + 0.25×전망성장
F  = (기술접점 + 고객·채널접점 + 포트폴리오 연결) / 3
G  = 100×max(0, 1-LG 동일기능/경쟁사 동일기능 평균)
O  = F×G/100
Overall = (E5 + M + O) / 3
```

E5·M·O는 각각 1/3이다. 차등 가중치의 성과 근거가 없기 때문에 균등을 기준선으로 유지했다.

## E5 판독

기존 저장 결과의 `claim_corrected` 판독을 시작점으로 삼고, 기존에 null이던 축도 이번 조사
마감 기준으로 판정했다. 원문을 찾지 못했다는 이유만으로 높은 점수를 주지 않았고,
이해관계자 주장·판매자 통제 후기·독립 반복 없음은 0 또는 33.33의 낮은 등급으로 남겼다.

| 후보 | Pain | Attention | Product | Technology | Commitment |
|---|---:|---:|---:|---:|---:|
| Neakasa | 58.33 | 0 | 50 | 50 | 33.33 |
| Breville | 33.33 | 0 | 33.33 | 33.33 | 0 |
| Veilexor | 33.33 | 0 | 33.33 | 0 | 33.33 |

Neakasa가 E5에서 앞선 이유는 세 직물에 대한 직접 사용시험과 흡착 작동 관찰이 있기 때문이다.
Veilexor는 장기 고장과 작동 중 잡고 있어야 한다는 반증 때문에 Technology를 올리지 않았다.
Breville은 자동화 성능은 관찰됐지만 거래·지속 사용을 확인할 독립 Commitment 근거가 없었다.

## 시장성 M

세 후보를 동일한 `글로벌 / 2026 / USD` 시장 문맥으로 맞추고, 2025→2026 성장과 공개 전망
CAGR을 사용했다. 각 열은 이 세 시장 안에서만 mid-rank 상대점수로 변환했다.

| 후보 시장 | 2026 규모 | 2025→2026 | 전망 CAGR | 규모점수 | 최근성장점수 | 전망점수 | M |
|---|---:|---:|---:|---:|---:|---:|---:|
| 의류 스티머 | $3.69B | 6.96% | 7.01% | 50.00 | 50.00 | 50.00 | 50.00 |
| 커피 머신 | $7.50B | 4.17% | 6.00% | 83.33 | 16.67 | 16.67 | 50.00 |
| 휴대 세탁기 | $2.11B | 8.21% | 8.15% | 16.67 | 83.33 | 83.33 | 50.00 |

세 후보의 M이 모두 50이 된 것은 오류가 아니다. Breville은 큰 시장·낮은 성장, Veilexor는
작은 시장·높은 성장, Neakasa는 중간값이라 현재 50/25/25 가중치에서 정확히 상쇄됐다.

다만 이것은 엄격한 ‘과거 3년 실적 CAGR’이 아니다. 공개 무료자료에서 동일 범위의 3년 실적
시계열을 확보하지 못해, 이번 실제 점수 파일럿에서는 **2025 기준값→2026 발행기관 추정값의
최근 성장률**을 사용했다. 화면에는 `historical CAGR`이 아니라 `recent estimate growth`로
표시해야 한다.

시장 출처:

- [Garment steamer market](https://www.fortunebusinessinsights.com/garment-steamer-market-114892)
- [Coffee machine market](https://www.grandviewresearch.com/industry-analysis/coffee-machine-market)
- [Portable washing machine market](https://www.fortunebusinessinsights.com/portable-washing-machine-market-112886)

## LG 기회도 O

각 후보마다 고객 과업을 먼저 고정하고, 비교제품 네 개가 그 과업을 실제로 제공하는지 확인했다.
LG는 인접 제품이 아니라 같은 기능을 제공할 때만 presence=1로 판정했다.

- Neakasa: Philips AirStretch 등 흡착 스팀 제품은 존재하지만, 확인한 LG Styler는 스팀 접점만
  있고 의류를 흡착 고정하는 기능은 확인되지 않아 G=100.
- Breville: De'Longhi·JURA·KitchenAid 등 통합 자동화 제품은 존재하지만, LG DUOBO는 캡슐형이라
  생두 분쇄·도징·탬핑 기능 보유로 인정하지 않아 G=100.
- Veilexor: BLACK+DECKER·Comfee·Giantex 등 휴대 세탁 과업 제품은 존재하지만, LG SideKick은
  고정 설치형 받침 세탁기라 휴대 과업 보유로 인정하지 않아 G=100.

G가 모두 100인 것은 현재 0/1 presence 척도의 해상도 한계다. 최종 투자판단 전에는
‘완전 부재’가 아니라 기능별 충족 수준으로 세분해야 한다.

대표 기능 출처:

- [Philips ClearTouch Air](https://www.philips.com.ph/c-p/GC568_69/cleartouch-air-garment-steamer-with-airstretch-technology)
- [LG Styler](https://www.lg.com/us/washers-dryers/lg-sc5mar4g-styler-steam-closet)
- [De'Longhi La Specialista](https://www.delonghi.com/en-us/e/coffee-espresso-machine-la-specialista)
- [LG DUOBO](https://www.lg.com/global/newsroom/news/corporate/duobo-by-lg-labs-to-introduce-a-coffee-experience-to-savor/)
- [BLACK+DECKER portable washer](https://www.blackanddecker.com/products/bpwm16w)
- [Comfee portable washer](https://www.feelcomfee.com/ca/products/laundry/1-cu-ft-portable-washing-machine)
- [Giantex portable washer](https://www.giantex.com/products/portable-mini-compact-twin-tub-washing-machine)
- [LG SideKick](https://www.lg.com/us/pedestal-washers)

## 민감도

- E5 또는 M가 10점 변하면 Overall은 3.33점 변한다.
- G가 100→75로 내려가면 Neakasa는 4.86점, Veilexor는 6.25점, Breville은 2.78점 내려간다.
- 따라서 Neakasa와 Veilexor의 0.56점 차이는 E5 한 축의 등급 변경이나 G 세분화 한 번으로
  쉽게 뒤집힌다.
- Breville과 상위군의 약 14점 차이는 한 항목의 작은 보정만으로는 뒤집히지 않는다.

## 사용할 결론

1. **다음 검증 1순위: Neakasa.** E5가 가장 높고 공개 LG 접점도 구체적이다. 다만 독립 거래
   원자료와 흡착 기능의 반복 시험이 필요하다.
2. **병렬 검증 후보: Veilexor.** LG 세탁 접점은 강하지만 E5가 낮다. 양동이형 제품을 그대로
   추진하기보다 ‘소량·임시 설치 세탁 과업’으로 재정의한 뒤 내구성·감독부담을 먼저 검증한다.
3. **벤치마크 유지: Breville.** 큰 시장에도 LG의 직접 기술·제품 접점이 낮아 현재 Overall이 낮다.
   신규 진입 후보보다 자동화 UX 벤치마크로 쓰는 편이 맞다.

## 표시 규칙

블록 상세에는 다음처럼 노출한다.

```text
48.89점 · 잠정평가 · 상위 동순위군
E5 38.33 / 시장성 50.00 / LG 기회도 58.33
최근 추정성장 사용 · 경쟁공백 0/1 척도 · 공개자료 평가
```

‘확정점수’ 또는 ‘사업 성공확률 48.89%’로 표현하지 않는다.

재현 입력은 [inputs.json](inputs.json), 계산은 [calculate.py](calculate.py), 결과는
[results.json](results.json)에 보존한다.
