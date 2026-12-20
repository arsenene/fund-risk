# fund-risk — 단기자금·채권형 ETF 위험 점검

공시 자료(KRX ETF 구성종목·일별 시세, 한국은행 ECOS 금리)로 국내 단기자금·채권형 ETF 176종목의 시장·신용·유동성 위험을 측정하고, 위기상황 테스트·모의 한도 점검·성과분석까지 수행하는 분석 프로젝트입니다. 정기 한도 점검·원인 추적·일별 유출 경보·정기 보고자료 생성을 하나의 점검 도구로 묶었습니다.

관측값(공시·시장 자료에서 그대로 계산한 값)과 가정(충격 크기, 만기 추정 등)을 구분해 기록합니다.

## 분석 내용
| 단계 | 스크립트 | 내용 |
|---|---|---|
| 노출 진단 | `src/analysis_01_exposure.py` | 자산유형, 발행사 집중도(1위·상위5·HHI), 유동화(SPC) 비중, 스왑 거래상대방, 잔존만기 |
| 유출입·2022 재현 | `src/analysis_02_flows_stress.py` | 환매 압력(상장좌수 감소율), 최악 1/5/20일, 연말 유출, 2022년 단기 신용경색 구간. 만기형 ETF는 통계에서 제외 |
| 실증 듀레이션 | `src/analysis_03_duration.py` | NAV 일수익률의 금리·스프레드 회귀, 분배락 추정일 제외 |
| 위기상황 테스트 | `src/analysis_04_stress.py` | 유동성 버킷(L1~L4·LU), 환매 워터폴, 금리 +100bp·스프레드 +150bp·5일 15% 환매 결합, 역스트레스, 지급기한(청구일 포함 제2영업일 = T+1)·현금 환매 비중 민감도 |
| 한도 점검 | `src/analysis_05_limits.py` | 모의 내부 한도(경보선·한도) 대비 정상·주의·초과 |
| 위기 구간 구성 변화 | `src/analysis_06_composition.py` | 2022·2025 유출 구간 일별 구성(버킷·집중도·잔존일수)과 종목 편출 관측(매각 확정 아님) |
| 시장위험 | `src/analysis_07_var.py` | 1일 99% 역사적 VaR·CVaR(직전 250일)와 백테스트(바젤 신호등 구간, 250일 미만은 관측 부족). 분배락은 그날 이전 250일 금리 회귀의 잔차로 추정해 제외(미래 자료 미사용) |
| 성과요인 분해 | `src/analysis_08_attribution.py` | NAV 수익률을 캐리(회귀 절편)·금리·스프레드·잔차로 나눈 회귀 기반 추정. 국공채형은 스프레드 요인 제외 |
| 기초지수 대비 성과 | `src/analysis_09_benchmark.py` | KRX 기초지수 종가 대비 총수익률(분배금 되돌려 넣은 추정)·초과수익률·추적오차·정보비율·샤프지수·최대낙폭, 총수익지수로 분배락 추정 검증 |
| 채권형 정기 점검 | `src/analysis_10_bond_check.py` | 채권형 65종의 기초지수 대비 듀레이션 차이(실증)·초과수익률·추적오차·VaR 초과 횟수를 모의 한도로 판정하고 직전 월말 대비 변화 분류 → `data/processed/monitor/bond_check.csv` |
| 정기 점검·경보 | `src/monitor.py` | 설정표(`limits_config.csv`) 기준 정상·주의·초과·판단보류·데이터부족 판정, 직전 기준일 대비 변화 분류, 발행사·종목 원인 추적, 5·20거래일 유출 경보와 기준별 백테스트 → `data/processed/monitor/` |

## Streamlit 앱
`data/processed/`의 결과 CSV만 읽어 화면을 그립니다(DB 불필요).
- 메뉴: 종합 현황(위험 유형별 카드와 상위 5종 패널·상품별 요약) · 시장위험(VaR·CVaR·DV01·백테스트, 채권형 점검) · 신용위험(발행사 집중도·발행사별 영향 상품 역추적) · 유동성위험(환매 대응 여력, 자금 유출 모니터링과 2025년 말 유출 사례) · 성과분석(기초지수 대비 성과, 성과요인 분해) · 위기상황 테스트(결합 충격, 2022 신용경색) · 정기 보고(위험 유형별 주요 지표·점검 의견·Excel 보고자료, 모의 한도 점검표 선택)
- 점검 상세에서 해당 상품의 보고자료로 바로 이동. 변화 분류와 자료 확인 표시는 `src/monitor.py`가 CSV에 기록한 값을 그대로 사용
```bash
pip install -r requirements.txt
streamlit run app.py
```

## 구성종목에서 만기·유형 추정
KRX 구성종목(PDF)에는 만기·등급 열이 없어 `src/holdings.py`에서 다음 규칙으로 추정합니다.
- CP·전자단기사채: 종목명의 발행일·일수 (`CP(발행사 20261123-30-3)`)
- 국고채: 종목명의 만기 표기 (`국고채권02125-2706`)
- 은행채·산금채: 종목명의 만기연수 + 표준코드 발행월 (`부산은행2026-01이1.5A-14`, `KR6005281G14` → 2026-01 발행 1.5년물)
- 유형 보정: 표준코드 접두어 (KRZE=CD, KRZF=CP, KRZS=전단채)
- 그래도 알 수 없는 만기는 분석 단계에서 가정값 사용 (CD·CP·전단채 45일, 회사채·금융채 180일)

## 데이터 수집
| 자료 | 스크립트 |
|---|---|
| ETF 일별 시세 (별도 DB에서 복사 / KRX OPEN API) | `src/import_src.py`, `src/krx_daily_collect.py` |
| 금리 17종 (콜·KOFR·CD·CP·통안·국고 1~30년·산금채·회사채) | `src/ecos_collect.py` |
| ETF 구성종목: 최신일 + 상장 기간 월말 + 위기 구간 일별 | `src/pdf_collect.py` → `src/load_pdf.py` |
| ETF 기초지수 이름·종가 (KRX OPEN API) | `src/krx_idx_collect.py` |

원본 응답은 `data/raw/`에 일자별로 보관해 중단 후 이어받을 수 있습니다(저장소에는 포함하지 않음).

## 실행
```bash
pip install pandas numpy psycopg pykrx requests python-dotenv
# .env: KRX_API_KEY, ECOS_API_KEY, KRX_ID, KRX_PW, PG_HOST, PG_PORT, PG_USER, PG_PASSWORD
python src/setup_db.py
python src/ecos_collect.py
python src/pdf_collect.py --workers 1 --sleep 1.0 && python src/load_pdf.py
python src/analysis_01_exposure.py && python src/analysis_02_flows_stress.py
python src/analysis_03_duration.py && python src/analysis_04_stress.py && python src/analysis_05_limits.py
python src/analysis_06_composition.py
python src/monitor.py
python src/analysis_07_var.py && python src/analysis_08_attribution.py
python src/krx_idx_collect.py && python src/analysis_09_benchmark.py
python src/analysis_10_bond_check.py
```

## 한계
- 분배금 자료가 없어 분배락일은 회귀 잔차로 추정해 제외. 총수익지수 추종 상품은 기초지수 비교로 교차 확인(최근 1년 추정 171건 중 163건이 기초지수 비교에서도 탐지, 나머지 8건은 실제 금리 손실을 분배락으로 잘못 뺀 경우, 실제 분배금 공시와는 미대조)
- 성과요인 분해는 보유종목 단위 귀속이 아닌 회귀 추정이며, 잔차를 종목선택 효과로 해석하지 않음
- 구성종목의 원화현금은 순자산에서 증권 평가액을 뺀 잔액으로 계산(2026.11.30 35종 ±1% 확인). 양수는 전액 인정이 기준 시나리오이며 0%·50% 인정과 음수(순부채) 차감은 민감도로 제시. 현금·RP 구성은 확인 불가
- TIGER 합성 ETF의 TRS는 종목명에 거래상대방이 없어 거래상대방 집중도를 계산하지 못함
- 한도 수치는 분석용 모의 기준이며 규정 수치가 아님
