"""설정 페이지 — API 키 상태 확인."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

import streamlit as st

from core import data_sources
from core.storage import db
from core.ui import theme
from core.ui.components import card, section_title


theme.apply(page_title="설정 · Folio")

st.markdown("# 설정")
st.caption("API 키 상태를 확인하고 사용 가능한 데이터 소스를 점검하세요.")
st.markdown("---")

section_title("API 키 상태")


def _status(label: str, env_key: str, required: bool, hint: str = "") -> str:
    val = os.getenv(env_key, "").strip()
    if val:
        badge = '<span style="color:#00C896; font-weight:600;">✓ 설정됨</span>'
    else:
        color = "#F04452" if required else "#8B95A1"
        badge = f'<span style="color:{color}; font-weight:600;">{"필요" if required else "선택"}</span>'
    return (
        '<div style="display:flex; padding:14px 0; border-bottom:1px solid #E5E8EB; align-items:center;">'
        '<div style="width:240px;">'
        f'<div style="font-size:15px; font-weight:600;">{label}</div>'
        f'<div style="font-size:12px; color:#8B95A1; font-family:monospace;">{env_key}</div></div>'
        f'<div style="flex:1; font-size:13px; color:#8B95A1;">{hint}</div>'
        f'<div>{badge}</div></div>'
    )


rows = [
    _status("DART OpenAPI", "DART_API_KEY", required=False,
            hint="한국 종목의 공시·재무제표"),
    _status("KIS (한국투자증권)", "KIS_APP_KEY", required=False,
            hint="Phase 2 — 정밀 시세 (지금은 미사용)"),
    _status("SEC EDGAR User-Agent", "SEC_USER_AGENT", required=False,
            hint="미국 10-K 파싱 시 필요 (Phase 2)"),
    _status("Anthropic Claude API", "ANTHROPIC_API_KEY", required=False,
            hint="LLM 정성 분석 초안 (Phase 2)"),
    _status("Alpha Vantage", "ALPHA_VANTAGE_KEY", required=False,
            hint="보조 데이터 (선택)"),
]

card("".join(rows))

st.markdown("<br>", unsafe_allow_html=True)

section_title("키 추가/변경 방법")
st.markdown(
    f"""
    1. 프로젝트 폴더의 `.env` 파일을 열어주세요.
       위치: `{ENV_PATH}`
    2. 해당 키 값을 입력하고 저장합니다.
    3. **앱을 재시작**해야 변경사항이 반영됩니다 (터미널에서 Ctrl+C → 다시 실행).
    """
)

section_title("키 발급 안내")

st.markdown("""
- **DART OpenAPI** (한국, 무료): https://opendart.fss.or.kr → 인증키 신청
- **Anthropic Claude API**: https://console.anthropic.com → API Keys
- **Alpha Vantage** (선택, 무료): https://www.alphavantage.co/support/#api-key
- **SEC EDGAR**: 별도 발급 불필요. `.env` 의 `SEC_USER_AGENT`에 본인 이메일을 넣으면 됨.
""")

section_title("기본 동작")
st.markdown("""
- API 키가 없어도 **미국 종목**은 yfinance로 즉시 동작합니다.
- **한국 종목**은 FinanceDataReader로 시세는 보이지만, 재무제표/공시는 DART_API_KEY가 있어야 정확하게 표시됩니다.
""")

# ===== 종목 마스터 데이터 갱신 =====
section_title("종목 리스트", "DART corpCode + SEC EDGAR 마스터 (7일마다 자동 갱신)")

kr_meta = db.get_meta("kr_corp")
us_meta = db.get_meta("us_tickers")


def _meta_line(label: str, meta):
    if not meta:
        return (
            f'<div style="display:flex; padding:12px 0; border-bottom:1px solid #E5E8EB;">'
            f'<div style="width:200px; font-weight:600;">{label}</div>'
            f'<div style="flex:1; color:#8B95A1;">미갱신</div>'
            f'<div style="color:#F04452; font-weight:600;">갱신 필요</div></div>'
        )
    return (
        f'<div style="display:flex; padding:12px 0; border-bottom:1px solid #E5E8EB;">'
        f'<div style="width:200px; font-weight:600;">{label}</div>'
        f'<div style="flex:1; color:#4E5968; font-size:14px;">'
        f'{meta.get("row_count", 0):,}건 · {meta.get("updated_at", "")}</div>'
        f'<div style="color:#00C896; font-weight:600;">✓ 캐시됨</div></div>'
    )


card(_meta_line("한국 (DART corpCode)", kr_meta) + _meta_line("미국 (SEC EDGAR)", us_meta))

col1, col2, col3 = st.columns(3)
with col1:
    if st.button("한국 갱신", use_container_width=True):
        with st.spinner("DART corpCode.xml 다운로드 중..."):
            res = data_sources.ensure_kr(force=True)
        if res.get("error"):
            st.error(f"갱신 실패: {res['error']}")
        else:
            st.success(f"{res.get('rows', 0):,}건 저장 완료")
            st.rerun()
with col2:
    if st.button("미국 갱신", use_container_width=True):
        with st.spinner("SEC company_tickers 다운로드 중..."):
            res = data_sources.ensure_us(force=True)
        if res.get("error"):
            st.error(f"갱신 실패: {res['error']}")
        else:
            st.success(f"{res.get('rows', 0):,}건 저장 완료")
            st.rerun()
with col3:
    if st.button("전체 갱신", use_container_width=True):
        with st.spinner("KR + US 전체 갱신 중..."):
            r1 = data_sources.ensure_kr(force=True)
            r2 = data_sources.ensure_us(force=True)
        msgs = []
        if r1.get("error"):
            msgs.append(f"KR 실패: {r1['error']}")
        else:
            msgs.append(f"KR {r1.get('rows', 0):,}건")
        if r2.get("error"):
            msgs.append(f"US 실패: {r2['error']}")
        else:
            msgs.append(f"US {r2.get('rows', 0):,}건")
        st.info(" / ".join(msgs))
        st.rerun()
