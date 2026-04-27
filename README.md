# Folio · 기업 분석 대시보드

한국·미국 상장사를 한 번에 분석하는 개인용 도구. **Toss 스타일**의 미니멀한 UI.

> **Phase 1 MVP** — 기업 개요, 매출 추이, 주가 차트, 멀티플 밸류에이션, 간이 적정주가, PDF 리포트.
> 한국 종목 (DART/FDR) + 미국 종목 (yfinance) 자동 라우팅.

---

## 1. 처음 한 번만 — 환경 셋업

### 1) Python 설치 확인
터미널에서 아래 명령으로 Python 3.11 이상이 설치돼 있는지 확인하세요.

```bash
python3 --version
```

설치돼 있지 않다면 [python.org](https://www.python.org/downloads/) 에서 macOS용을 받아 설치합니다.

### 2) 가상환경 생성 + 의존성 설치
프로젝트 폴더 (`Folio`) 에서:

```bash
cd /Users/eunjijeong/eounjee-dev/Folio
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

설치는 처음 1번만 하면 됩니다. (5~10분 소요)

### 3) (선택) API 키 입력
`.env` 파일을 텍스트 에디터로 열어 필요한 키를 입력합니다.

| 키 | 용도 | 발급처 | 필수? |
|----|------|--------|-------|
| `DART_API_KEY` | 한국 공시·재무제표 | https://opendart.fss.or.kr | 한국 종목 분석 시 권장 |
| `ANTHROPIC_API_KEY` | LLM 정성 분석 (Phase 2) | https://console.anthropic.com | 선택 |
| `SEC_USER_AGENT` | 미국 10-K 파싱 (Phase 2) | 본인 이메일 입력 | 선택 |
| `ALPHA_VANTAGE_KEY` | 보조 데이터 | https://www.alphavantage.co | 선택 |

> **키가 하나도 없어도 미국 종목 (AAPL, MSFT 등) 분석은 즉시 가능합니다.**
> 한국 종목도 시세는 보이지만, 재무제표는 DART 키가 있어야 정확합니다.

---

## 2. 매번 — 앱 실행

```bash
cd /Users/eunjijeong/eounjee-dev/Folio
source .venv/bin/activate
streamlit run app.py
```

브라우저가 자동으로 열리고 `http://localhost:8501` 에서 앱이 실행됩니다.

종료할 때는 터미널에서 `Ctrl + C`.

---

## 3. 사용법

1. 홈 화면의 **빠른 시작** 입력란에 종목을 입력합니다.
   - 한국: `삼성전자` 또는 `005930`
   - 미국: `AAPL`, `MSFT`, `NVDA` 등
   - 시장은 자동으로 감지되며, 직접 지정도 가능합니다.

2. 분석 화면에서 5개 탭으로 결과를 확인합니다.
   - **개요**: 회사 기본 정보
   - **매출**: 매출/영업이익/순이익 추이 + 마진
   - **주가**: 5년 주가 추이
   - **밸류에이션**: 멀티플 + 간이 적정주가 (업종 평균 PER/PBR 입력)
   - **PDF 출력**: 정성 분석 입력 후 리포트 다운로드

3. ☆ 즐겨찾기 버튼으로 자주 보는 종목을 홈에 고정할 수 있습니다.

4. PDF 생성 시 분석 이력이 자동 저장되며, **이력** 페이지에서 다시 분석할 수 있습니다.

---

## 4. 폴더 구조

```
Folio/
├── app.py                   # 홈 페이지 (Streamlit 엔트리)
├── pages/
│   ├── 1_분석.py             # 메인 분석 화면
│   ├── 2_이력.py             # 저장된 분석 목록
│   └── 3_설정.py             # API 키 상태 확인
├── core/
│   ├── router.py            # 시장 자동 감지
│   ├── adapters/            # DART, yfinance 등 데이터 소스
│   ├── analysis/            # 개요, 매출, 밸류에이션 분석
│   ├── storage/db.py        # SQLite 분석 이력
│   ├── pdf/generator.py     # ReportLab PDF 출력
│   └── ui/                  # Toss 스타일 테마/컴포넌트
├── data/                    # SQLite + 캐시 (자동 생성)
├── requirements.txt
├── .env                     # 본인 API 키 (Git 제외)
└── .env.example             # 템플릿
```

---

## 5. 자주 묻는 질문

### Q. 한국 종목인데 재무제표가 비어 있어요.
A. `.env` 의 `DART_API_KEY` 가 비어 있을 가능성이 큽니다. https://opendart.fss.or.kr 에서 무료 발급 후 입력하고 앱을 재시작하세요.

### Q. 미국 종목 검색이 느려요.
A. yfinance가 Yahoo에서 첫 조회 시 시간이 걸립니다. 한 번 캐시되면 6시간 동안 빠르게 동작합니다.

### Q. 적정주가는 어떻게 계산되나요?
A. **업종 평균 PER/PBR × 회사의 EPS/BPS** 로 단순 계산됩니다. 본인이 직접 업종 평균을 입력해야 합니다 (Peer 자동 비교는 Phase 3).

### Q. PDF가 한글이 깨져요.
A. macOS의 AppleGothic 폰트를 자동으로 사용합니다. 만약 깨지면 [Pretendard](https://github.com/orioncactus/pretendard) 를 시스템에 설치한 뒤 다시 시도하세요.

### Q. 데이터가 잘못된 것 같아요.
A. yfinance/FDR/DART 모두 외부 데이터에 의존합니다. 중요한 의사결정에는 반드시 원본 (DART/SEC/증권사 리포트) 을 교차 확인하세요.

---

## 6. 다음 단계 (Phase 2~)

- KIS API 연동 (한국 정밀 시세 + 수급)
- SEC EDGAR 10-K Risk Factors 파싱
- LLM 기반 리스크/투자포인트 자동 초안
- Peer Comparison (한·미 혼합)
- 공시 알림

---

## 면책

본 도구는 개인용 분석 도구이며, **투자 권유나 재정 자문이 아닙니다**. 모든 투자 책임은 사용자 본인에게 있습니다.
