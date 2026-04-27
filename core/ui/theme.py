"""Toss-style theme tokens and global CSS injection for Streamlit."""

from __future__ import annotations

import streamlit as st


# Toss-inspired palette (PRD §5.2)
COLORS = {
    "bg": "#FFFFFF",
    "bg_sub": "#F2F4F6",
    "text_title": "#191F28",
    "text_body": "#4E5968",
    "text_muted": "#8B95A1",
    "primary": "#3182F6",
    "danger": "#F04452",
    "success": "#00C896",
    "border": "#E5E8EB",
}

# Plotly template colors (used by charts)
CHART_COLORS = [
    "#3182F6",  # blue
    "#00C896",  # green
    "#F04452",  # red
    "#FF9500",  # orange
    "#8B5CF6",  # purple
    "#06B6D4",  # cyan
]


_GLOBAL_CSS = """
<style>
/* Pretendard 한글 + Inter 영문 */
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css');
@import url('https://rsms.me/inter/inter.css');

html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {
    font-family: 'Pretendard', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    color: #191F28;
}

/* 메인 배경 흰색 */
.stApp {
    background-color: #FFFFFF;
}

/* 사이드바 톤 다운 */
section[data-testid="stSidebar"] {
    background-color: #FAFBFC;
    border-right: 1px solid #E5E8EB;
}

/* 기본 padding 줄이기 */
.block-container {
    padding-top: 2.5rem !important;
    padding-bottom: 4rem !important;
    max-width: 1100px;
}

/* 제목 위계 */
h1 { font-size: 30px !important; font-weight: 700 !important; letter-spacing: -0.02em; color: #191F28; }
h2 { font-size: 22px !important; font-weight: 600 !important; letter-spacing: -0.01em; color: #191F28; margin-top: 2rem !important; }
h3 { font-size: 18px !important; font-weight: 600 !important; color: #191F28; }

/* 본문 */
p, li { color: #4E5968; line-height: 1.7; font-size: 15px; }

/* 입력 필드 — 모든 변종 강제 검정 */
.stApp input,
.stApp textarea,
.stApp [data-baseweb="input"],
.stApp [data-baseweb="input"] input,
.stApp [data-baseweb="textarea"],
.stApp [data-baseweb="textarea"] textarea,
.stApp [data-baseweb="base-input"],
.stApp [data-baseweb="base-input"] input,
.stApp [data-baseweb="select"],
.stApp [data-baseweb="select"] *,
.stApp .stTextInput input,
.stApp .stNumberInput input,
.stApp .stTextArea textarea,
.stApp .stSelectbox div,
.stApp .stMultiSelect div {
    color: #191F28 !important;
    -webkit-text-fill-color: #191F28 !important;
    caret-color: #191F28 !important;
}

.stApp input,
.stApp textarea,
.stApp .stTextInput input,
.stApp .stNumberInput input,
.stApp .stTextArea textarea {
    border-radius: 12px !important;
    border: 1px solid #E5E8EB !important;
    background-color: #FFFFFF !important;
    padding: 14px 16px !important;
    font-size: 15px !important;
    font-weight: 500 !important;
}

.stApp input::placeholder,
.stApp textarea::placeholder {
    color: #8B95A1 !important;
    -webkit-text-fill-color: #8B95A1 !important;
    opacity: 1 !important;
    font-weight: 400 !important;
}

.stApp input:focus,
.stApp textarea:focus {
    border-color: #3182F6 !important;
    background-color: #FFFFFF !important;
    box-shadow: 0 0 0 3px rgba(49, 130, 246, 0.1) !important;
    outline: none !important;
}

/* BaseWeb input 래퍼 배경 */
.stApp [data-baseweb="input"],
.stApp [data-baseweb="select"] > div:first-child {
    background-color: #FFFFFF !important;
    border-color: #E5E8EB !important;
}

/* 버튼 - 기본을 primary 톤으로 */
.stButton > button {
    border-radius: 12px !important;
    border: none !important;
    padding: 12px 20px !important;
    font-weight: 600 !important;
    font-size: 15px !important;
    transition: transform 0.15s ease, box-shadow 0.15s ease !important;
    background-color: #3182F6 !important;
    color: white !important;
}
.stButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(49, 130, 246, 0.25);
}
.stButton > button[kind="secondary"] {
    background-color: #F2F4F6 !important;
    color: #4E5968 !important;
}

/* 다운로드 버튼도 동일 톤 */
.stDownloadButton > button {
    border-radius: 12px !important;
    border: 1px solid #E5E8EB !important;
    background-color: #F2F4F6 !important;
    color: #191F28 !important;
    font-weight: 600 !important;
}

/* 탭 (Toss 스타일) */
.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background-color: transparent;
    border-bottom: 1px solid #E5E8EB;
    padding-bottom: 0;
}
.stTabs [data-baseweb="tab"] {
    height: auto;
    padding: 14px 4px !important;
    background-color: transparent !important;
    border-radius: 0 !important;
    color: #8B95A1 !important;
    font-weight: 500 !important;
    font-size: 16px !important;
    border-bottom: 2px solid transparent !important;
    margin-right: 24px;
}
.stTabs [aria-selected="true"] {
    color: #191F28 !important;
    border-bottom: 2px solid #191F28 !important;
    font-weight: 600 !important;
}

/* 카드 - 커스텀 */
.folio-card {
    background-color: #FFFFFF;
    border: 1px solid #E5E8EB;
    border-radius: 18px;
    padding: 24px;
    margin-bottom: 16px;
    transition: transform 0.2s ease;
}
.folio-card:hover { transform: translateY(-2px); }

.folio-card-sub {
    background-color: #F2F4F6;
    border-radius: 18px;
    padding: 20px;
    margin-bottom: 16px;
}

/* 메트릭 카드 (지표용) */
.folio-metric {
    background-color: #FFFFFF;
    border: 1px solid #E5E8EB;
    border-radius: 16px;
    padding: 20px 22px;
    min-width: 140px;
}
.folio-metric-label {
    color: #8B95A1;
    font-size: 13px;
    font-weight: 500;
    margin-bottom: 6px;
}
.folio-metric-value {
    color: #191F28;
    font-size: 26px;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.2;
}
.folio-metric-delta { font-size: 13px; font-weight: 500; margin-top: 4px; }
.folio-metric-delta.up { color: #F04452; }     /* 한국식: 상승 빨강 */
.folio-metric-delta.down { color: #3182F6; }   /* 한국식: 하락 파랑 */

/* 히어로 영역 */
.folio-hero-name { font-size: 28px; font-weight: 700; color: #191F28; letter-spacing: -0.02em; }
.folio-hero-meta { font-size: 14px; color: #8B95A1; margin-top: 4px; }
.folio-hero-price { font-size: 44px; font-weight: 700; color: #191F28; letter-spacing: -0.03em; line-height: 1.1; margin-top: 18px; }
.folio-hero-change { font-size: 16px; font-weight: 600; margin-top: 8px; }

/* 정성분석 카드 (편집 가능 표시) */
.folio-edit-card {
    background-color: #FFFBEA;
    border: 1px solid #FCE588;
    border-radius: 18px;
    padding: 22px;
    margin-bottom: 16px;
}

/* 가로 스크롤 컨테이너 */
.folio-hscroll {
    display: flex;
    gap: 12px;
    overflow-x: auto;
    padding-bottom: 8px;
    scrollbar-width: thin;
}
.folio-hscroll::-webkit-scrollbar { height: 6px; }
.folio-hscroll::-webkit-scrollbar-thumb { background: #E5E8EB; border-radius: 3px; }

/* 구분선 약하게 */
hr { border-color: #E5E8EB !important; margin: 1.5rem 0 !important; }

/* 표 깔끔하게 */
.stDataFrame, .stTable {
    border-radius: 16px;
    overflow: hidden;
}

/* 알림 박스 톤 다운 */
div[data-testid="stAlert"] {
    border-radius: 14px;
    border: none;
}
</style>
"""


def apply(page_title: str = "Folio", page_icon: str = "📊") -> None:
    """Call once at the top of every page."""
    st.set_page_config(
        page_title=page_title,
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_GLOBAL_CSS, unsafe_allow_html=True)


def plotly_layout(height: int = 360) -> dict:
    """Default Plotly layout matching Toss minimalism."""
    return dict(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        plot_bgcolor="white",
        paper_bgcolor="white",
        font=dict(family="Pretendard, Inter, sans-serif", color=COLORS["text_body"], size=13),
        xaxis=dict(showgrid=False, showline=False, zeroline=False, tickfont=dict(color=COLORS["text_muted"])),
        yaxis=dict(showgrid=True, gridcolor=COLORS["border"], zeroline=False, tickfont=dict(color=COLORS["text_muted"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
