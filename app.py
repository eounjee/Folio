"""Folio — 기업 분석 대시보드 (Phase 1 MVP).

홈 페이지: 즐겨찾기 + 최근 분석.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# 환경변수 로드
load_dotenv(Path(__file__).resolve().parent / ".env")

import streamlit as st

from core import data_sources
from core.storage import db
from core.ui import theme
from core.ui.components import card, empty_state, section_title


@st.cache_resource(show_spinner=False)
def _bootstrap_master_data() -> dict:
    """앱 최초 실행/세션 1회: 7일 이상 된 마스터 데이터 자동 갱신."""
    out = {}
    out["kr"] = data_sources.ensure_kr(force=False)
    out["us"] = data_sources.ensure_us(force=False)
    return out


_bootstrap_master_data()


theme.apply(page_title="Folio · 기업 분석")

# 헤더
st.markdown(
    '<div style="margin-bottom: 8px;">'
    '<div style="font-size: 32px; font-weight: 700; letter-spacing: -0.02em;">Folio</div>'
    '<div style="font-size: 15px; color: #8B95A1; margin-top: 4px;">'
    '한 번에 끝내는 기업 분석 — 한국 · 미국 상장사</div></div>',
    unsafe_allow_html=True,
)
st.markdown("---")

# 빠른 시작
section_title("빠른 시작", "종목명, 종목코드, 또는 미국 티커를 입력해 분석을 시작하세요.")

with st.form("quick_search", clear_on_submit=False):
    col1, col2 = st.columns([4, 1])
    with col1:
        query = st.text_input(
            "종목 검색",
            placeholder="예: 삼성전자, 005930, AAPL, MSFT",
            label_visibility="collapsed",
        )
    with col2:
        go = st.form_submit_button("분석 →", use_container_width=True)

if go and query.strip():
    st.session_state["pending_query"] = query.strip()
    st.switch_page("pages/1_분석.py")

# 즐겨찾기
section_title("즐겨찾기")
favs = db.list_favorites()
if not favs:
    empty_state("즐겨찾기한 종목이 없어요", "분석 화면에서 ☆ 버튼으로 추가할 수 있어요.")
else:
    cols = st.columns(min(len(favs), 4) or 1)
    for i, f in enumerate(favs[:8]):
        with cols[i % len(cols)]:
            if st.button(
                f"**{f['company_name']}**\n\n{f['ticker']} · {f['market']}",
                key=f"fav_{f['ticker']}_{f['market']}",
                use_container_width=True,
            ):
                st.session_state["pending_query"] = f["ticker"]
                st.session_state["pending_region"] = f["region"]
                st.session_state["selected_ticker"] = f["ticker"]
                st.session_state["selected_region"] = f["region"]
                st.switch_page("pages/1_분석.py")

# 최근 분석
section_title("최근 분석")
recent = db.list_analyses(limit=10)
if not recent:
    empty_state("아직 분석 이력이 없어요", "위에서 종목을 검색해 첫 분석을 해보세요.")
else:
    for r in recent:
        ts = r["analyzed_at"]
        try:
            ts = datetime.fromisoformat(ts).strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass
        card(
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<div>'
            f'<div style="font-size:16px; font-weight:600;">{r["company_name"]}</div>'
            f'<div style="font-size:13px; color:#8B95A1; margin-top:4px;">'
            f'{r["ticker"]} · {r["market"]} · {ts}</div></div>'
            f'<div style="font-size:13px; color:#8B95A1;">#{r["id"]}</div></div>'
        )

st.markdown("<br><br>", unsafe_allow_html=True)
st.caption("Folio v0.1 (Phase 1 MVP) · 본 도구는 개인용 분석 도구이며 투자 권유가 아닙니다.")
