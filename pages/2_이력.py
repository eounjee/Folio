"""분석 이력 페이지."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import streamlit as st

from core.storage import db
from core.ui import theme
from core.ui.components import card, empty_state, section_title


theme.apply(page_title="이력 · Folio")

st.markdown("# 분석 이력")
st.caption("저장된 분석 리포트 목록입니다.")
st.markdown("---")

records = db.list_analyses(limit=100)

if not records:
    empty_state("아직 저장된 분석이 없어요",
                "분석 페이지에서 PDF 생성 시 자동으로 저장됩니다.")
else:
    section_title(f"전체 {len(records)}건")
    for r in records:
        ts = r["analyzed_at"]
        try:
            ts = datetime.fromisoformat(ts).strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass
        col1, col2 = st.columns([5, 1])
        with col1:
            card(
                f'<div>'
                f'<div style="font-size:16px; font-weight:600;">{r["company_name"]}</div>'
                f'<div style="font-size:13px; color:#8B95A1; margin-top:4px;">'
                f'{r["ticker"]} · {r["market"]} · {r["currency"]} · {ts}</div></div>'
            )
        with col2:
            if st.button("다시 분석", key=f"reanalyze_{r['id']}", use_container_width=True):
                region = "KR" if r["currency"] == "KRW" else "US"
                st.session_state["pending_query"] = r["ticker"]
                st.session_state["pending_region"] = region
                st.session_state["selected_ticker"] = r["ticker"]
                st.session_state["selected_region"] = region
                st.switch_page("pages/1_분석.py")
