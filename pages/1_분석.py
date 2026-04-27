"""분석 페이지 — Phase 1 MVP.

기업 개요 + 매출 + 밸류에이션 (정량) 탭.
"""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fx as fx_mod
from core.adapters.factory import fetch_company
from core.analysis import overview as overview_mod
from core.analysis import revenue as revenue_mod
from core.analysis import valuation as valuation_mod
from core.pdf.generator import build_report
from core.router import (detect_region, is_exact_match, resolve, search_all,
                         search_kr, try_direct_ticker)
from core.storage import db
from core.ui import theme
from core.ui.components import (card, empty_state, fmt_currency, fmt_pct,
                                hero, metric_card, metric_row, section_title)


theme.apply(page_title="분석 · Folio")

# 검색 바
with st.form("analysis_search"):
    col1, col2, col3, col4 = st.columns([5, 2, 1.2, 1])
    default_q = st.session_state.get("pending_query", "")
    with col1:
        q = st.text_input("검색", value=default_q, placeholder="삼성전자, 005930, AAPL …",
                          label_visibility="collapsed")
    with col2:
        prefer = st.selectbox("시장", ["자동 감지", "한국 (KR)", "미국 (US)"],
                              label_visibility="collapsed")
    with col3:
        ccy_choice = st.selectbox(
            "표시통화",
            ["원본", "원화 (KRW)", "달러 (USD)"],
            index=["원본", "원화 (KRW)", "달러 (USD)"].index(
                st.session_state.get("ccy_choice", "원본")
            ),
            label_visibility="collapsed",
        )
    with col4:
        submitted = st.form_submit_button("분석", use_container_width=True)

prefer_map = {"자동 감지": None, "한국 (KR)": "KR", "미국 (US)": "US"}
ccy_map = {"원본": None, "원화 (KRW)": "KRW", "달러 (USD)": "USD"}
st.session_state["ccy_choice"] = ccy_choice
display_ccy = ccy_map[ccy_choice]  # None → 원본 통화 사용

if submitted and q.strip():
    st.session_state["pending_query"] = q.strip()
    st.session_state["pending_region"] = prefer_map[prefer]
    # 새 검색이면 이전 선택 비움
    st.session_state.pop("selected_ticker", None)
    st.session_state.pop("selected_region", None)

query = st.session_state.get("pending_query")
region_pref = st.session_state.get("pending_region")
selected_ticker = st.session_state.get("selected_ticker")
selected_region = st.session_state.get("selected_region")

if not query:
    empty_state("종목을 검색하세요",
                "예: '삼성전자', '005930', 'AAPL' — 시장은 자동으로 감지돼요.")
    st.stop()


def _disp_ccy(native: str) -> str:
    """display_ccy 가 None 이면 native 그대로, 아니면 토글 값."""
    return display_ccy or native


def _fmt_money(v, native_ccy: str) -> str:
    """수치를 사용자가 선택한 통화로 변환해 표시."""
    if v is None or pd.isna(v):
        return "—"
    try:
        v = float(v)
    except Exception:
        return "—"
    target = _disp_ccy(native_ccy)
    if target != native_ccy:
        converted = fx_mod.convert(v, native_ccy, target)
        if converted is not None:
            v = converted
        else:
            target = native_ccy
    return fx_mod.format_money(v, target)


def _fmt_price(v, native_ccy: str) -> str:
    if v is None:
        return "—"
    target = _disp_ccy(native_ccy)
    if target != native_ccy:
        converted = fx_mod.convert(v, native_ccy, target)
        if converted is not None:
            v = converted
        else:
            target = native_ccy
    if target == "KRW":
        return f"{v:,.0f}원"
    if target == "USD":
        return f"${v:,.2f}"
    return f"{v:,.2f} {target}"


def _fmt_marcap(mcap, currency):
    if mcap is None:
        return ""
    target = _disp_ccy(currency)
    if target != currency:
        cv = fx_mod.convert(mcap, currency, target)
        if cv is not None:
            mcap = cv
        else:
            target = currency
    return f"시총 {fx_mod.format_money(mcap, target)}"


# 사용자가 선택한 종목이 있으면 그것을 사용
resolution = None
if selected_ticker:
    resolution = resolve(selected_ticker, prefer=selected_region)
elif is_exact_match(query):
    # 6자리 코드 등 명확한 입력은 바로 상세
    with st.spinner(f"'{query}' 검색 중..."):
        resolution = resolve(query, prefer=region_pref)
else:
    # 모호한 검색 → 결과 리스트를 먼저 보여줌
    with st.spinner(f"'{query}' 검색 중..."):
        results = search_all(query, limit=30)

    if not results:
        empty_state(
            f"'{query}'에 해당하는 종목을 찾지 못했어요.",
            "신규 상장사이거나 마스터 데이터가 오래됐을 수 있어요. "
            "설정 페이지에서 종목 리스트를 갱신하거나, 종목코드/티커를 그대로 시도해보세요.",
        )
        st.markdown('<div style="margin-top:8px;"></div>', unsafe_allow_html=True)
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button(f"'{query}'를 코드/티커로 직접 시도", use_container_width=True):
                direct = try_direct_ticker(query)
                if direct:
                    st.session_state["selected_ticker"] = direct.ticker
                    st.session_state["selected_region"] = direct.region
                    st.rerun()
                else:
                    st.error("직접 시도해도 종목을 찾지 못했어요. 입력값을 다시 확인해주세요.")
        with col_b:
            if st.button("설정에서 종목 리스트 갱신하기", type="secondary", use_container_width=True):
                st.switch_page("pages/3_설정.py")
        st.stop()

    # 결과가 정확히 1개면 바로 상세
    if len(results) == 1:
        resolution = results[0].to_resolution()
    else:
        section_title(f'"{query}" 검색 결과 {len(results)}건',
                      "원하는 회사를 선택하세요. 가격은 전일 종가 기준입니다.")
        # 2열 그리드
        cols_per_row = 2
        rows = (len(results) + cols_per_row - 1) // cols_per_row
        idx = 0
        for _ in range(rows):
            cols = st.columns(cols_per_row)
            for c in cols:
                if idx >= len(results):
                    break
                hit = results[idx]
                idx += 1
                price_str = _fmt_price(hit.current_price, hit.currency)
                marcap_str = _fmt_marcap(hit.market_cap, hit.currency)
                with c:
                    st.markdown(
                        '<div class="folio-card" style="padding:18px 20px;">'
                        f'<div style="font-size:16px; font-weight:600; color:#191F28;">{hit.company_name}</div>'
                        f'<div style="font-size:12px; color:#8B95A1; margin-top:4px;">'
                        f'{hit.ticker} · {hit.market}'
                        + (f' · {marcap_str}' if marcap_str else '')
                        + '</div>'
                        f'<div style="font-size:22px; font-weight:700; color:#191F28; margin-top:10px; letter-spacing:-0.02em;">{price_str}</div>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                    if st.button("자세히 보기", key=f"pick_{hit.ticker}_{hit.market}",
                                 use_container_width=True):
                        st.session_state["selected_ticker"] = hit.ticker
                        st.session_state["selected_region"] = hit.region
                        st.rerun()
        st.stop()


if resolution is None:
    empty_state(
        f"'{query}'에 해당하는 종목을 찾지 못했어요.",
        "철자/띄어쓰기를 확인하거나 6자리 종목코드(한국) 또는 티커(미국, 예: AAPL)로 입력해보세요.",
    )
    st.stop()

# 결과 페이지 위쪽에 "검색 결과로 돌아가기" 옵션
if selected_ticker:
    if st.button("← 검색 결과로 돌아가기", type="secondary"):
        st.session_state.pop("selected_ticker", None)
        st.session_state.pop("selected_region", None)
        st.rerun()

# 데이터 가져오기 (캐싱)
# 주의: Streamlit cache_data는 _로 시작하는 인자를 해시 키에서 제외하므로
# 캐시 키로 쓰일 인자는 반드시 평범한 이름의 해시 가능 타입이어야 한다.
@st.cache_data(ttl=60 * 60 * 6, show_spinner=False)
def _cached_fetch(ticker: str, region: str, market: str,
                  currency: str, company_name: str):
    from core.router import TickerResolution
    res = TickerResolution(
        ticker=ticker, region=region, market=market,
        currency=currency, company_name=company_name,
    )
    snap = fetch_company(res)
    overview = overview_mod.build(snap)
    revenue = revenue_mod.build(snap)
    valuation = valuation_mod.build(snap)
    return snap, overview, revenue, valuation


with st.spinner(f"{resolution.company_name} 데이터 수집 중..."):
    snap, overview, revenue_sec, valuation_sec = _cached_fetch(
        resolution.ticker, resolution.region, resolution.market,
        resolution.currency, resolution.company_name,
    )

# ===== 히어로 영역 =====
change = None
change_pct = None
if snap.current_price and snap.previous_close:
    change = snap.current_price - snap.previous_close
    change_pct = (change / snap.previous_close) * 100

col_hero, col_action = st.columns([5, 1])
with col_hero:
    # 통화 변환된 가격으로 hero 표시
    target_ccy = _disp_ccy(snap.currency)
    display_price = snap.current_price
    display_change = change
    if target_ccy != snap.currency:
        cv = fx_mod.convert(snap.current_price, snap.currency, target_ccy)
        cc = fx_mod.convert(change, snap.currency, target_ccy)
        if cv is not None:
            display_price = cv
            display_change = cc
        else:
            target_ccy = snap.currency
    hero(
        name=snap.company_name,
        ticker=snap.ticker,
        market=snap.market,
        price=display_price,
        change=display_change,
        change_pct=change_pct,
        currency=target_ccy,
    )
with col_action:
    is_fav = db.is_favorite(snap.ticker, snap.market)
    fav_label = "★ 즐겨찾기 해제" if is_fav else "☆ 즐겨찾기"
    if st.button(fav_label, use_container_width=True):
        if is_fav:
            db.remove_favorite(snap.ticker, snap.market)
        else:
            db.add_favorite(snap.ticker, snap.market, snap.company_name, snap.region)
        st.rerun()

# ===== 핵심 지표 카드 =====
def _x(v):
    return f"{v:.2f}배" if v is not None else "—"


def _pct(v):
    return f"{v:.2f}%" if v is not None else "—"


metric_row([
    metric_card("PER", _x(valuation_sec.per)),
    metric_card("PBR", _x(valuation_sec.pbr)),
    metric_card("ROE", _pct(valuation_sec.roe)),
    metric_card("배당수익률", _pct(valuation_sec.dividend_yield)),
    metric_card("EV/EBITDA", _x(valuation_sec.ev_ebitda)),
    metric_card("PSR", _x(valuation_sec.psr)),
])

st.markdown("<br>", unsafe_allow_html=True)

# ===== 탭 =====
tab_overview, tab_revenue, tab_chart, tab_valuation, tab_pdf = st.tabs(
    ["개요", "매출", "주가", "밸류에이션", "PDF 출력"]
)

# ---- 개요 ----
with tab_overview:
    section_title("기업 개요")
    rows = [
        ("회사명", overview.company_name),
        ("티커 / 시장", f"{overview.ticker} · {overview.market}"),
        ("산업", overview.industry or "—"),
        ("섹터", overview.sector or "—"),
        ("국가", overview.country or "—"),
        ("본사", overview.headquarters or "—"),
        ("대표", overview.ceo or "—"),
        ("직원수", f"{overview.employees:,}명" if overview.employees else "—"),
        ("상장일", overview.listing_date or "—"),
        ("홈페이지", overview.website or "—"),
    ]
    table_html = "".join(
        f'<div style="display:flex; padding:14px 0; border-bottom:1px solid #E5E8EB;">'
        f'<div style="width:120px; color:#8B95A1; font-size:14px;">{k}</div>'
        f'<div style="flex:1; color:#191F28; font-size:15px;">{v}</div></div>'
        for k, v in rows
    )
    card(table_html)

    if overview.summary:
        section_title("회사 소개")
        card(f'<div style="line-height:1.8; color:#4E5968; font-size:15px;">{overview.summary}</div>')


# ---- 매출 ----
with tab_revenue:
    section_title("매출 · 영업이익 · 순이익 추이")

    yearly = revenue_sec.yearly
    if yearly is None or yearly.empty:
        empty_state("재무제표 데이터를 가져오지 못했어요",
                    "한국 종목은 DART_API_KEY 설정 후 다시 시도해주세요.")
    else:
        # 차트
        fig = go.Figure()
        cols_to_plot = [c for c in ["매출", "영업이익", "순이익"] if c in yearly.columns]
        palette = [theme.COLORS["primary"], theme.COLORS["success"], theme.COLORS["danger"]]
        for c, color in zip(cols_to_plot, palette):
            fig.add_trace(go.Bar(
                x=yearly.index.astype(str),
                y=yearly[c],
                name=c,
                marker_color=color,
                hovertemplate=f"{c}: %{{y:,.0f}}<extra></extra>",
            ))
        fig.update_layout(**theme.plotly_layout(height=380), barmode="group")
        st.plotly_chart(fig, use_container_width=True)

        # 표
        section_title("연간 손익 요약")
        df_show = yearly.copy()
        for c in df_show.columns:
            df_show[c] = df_show[c].apply(lambda v: _fmt_money(v, snap.currency))
        st.dataframe(df_show, use_container_width=True)

        # 성장률
        if revenue_sec.yoy_growth is not None and not revenue_sec.yoy_growth.empty:
            section_title("전년 대비 성장률 (%)")
            growth = revenue_sec.yoy_growth.dropna(how="all")
            if not growth.empty:
                growth_show = growth.copy()
                for c in growth_show.columns:
                    growth_show[c] = growth_show[c].apply(
                        lambda v: f"{v:+.2f}%" if pd.notna(v) else "—")
                st.dataframe(growth_show, use_container_width=True)

        # 마진
        if revenue_sec.operating_margin is not None or revenue_sec.net_margin is not None:
            section_title("이익률")
            fig_m = go.Figure()
            if revenue_sec.operating_margin is not None:
                fig_m.add_trace(go.Scatter(
                    x=revenue_sec.operating_margin.index.astype(str),
                    y=revenue_sec.operating_margin.values,
                    name="영업이익률",
                    mode="lines+markers",
                    line=dict(color=theme.COLORS["primary"], width=3),
                ))
            if revenue_sec.net_margin is not None:
                fig_m.add_trace(go.Scatter(
                    x=revenue_sec.net_margin.index.astype(str),
                    y=revenue_sec.net_margin.values,
                    name="순이익률",
                    mode="lines+markers",
                    line=dict(color=theme.COLORS["success"], width=3),
                ))
            fig_m.update_layout(**theme.plotly_layout(height=300),
                                yaxis_ticksuffix="%")
            st.plotly_chart(fig_m, use_container_width=True)


# ---- 주가 차트 ----
with tab_chart:
    section_title("주가 추이", "최근 5년")
    hist = snap.price_history
    if hist is None or hist.empty:
        empty_state("주가 데이터를 가져오지 못했어요")
    else:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=hist["Date"], y=hist["Close"],
            mode="lines",
            line=dict(color=theme.COLORS["primary"], width=2),
            name="종가",
            fill="tozeroy",
            fillcolor="rgba(49, 130, 246, 0.08)",
        ))
        fig.update_layout(**theme.plotly_layout(height=420))
        st.plotly_chart(fig, use_container_width=True)


# ---- 밸류에이션 ----
with tab_valuation:
    section_title("멀티플")
    val_rows = [
        ("PER (주가수익비율)", _x(valuation_sec.per)),
        ("PBR (주가순자산비율)", _x(valuation_sec.pbr)),
        ("PSR (주가매출비율)", _x(valuation_sec.psr)),
        ("EV/EBITDA", _x(valuation_sec.ev_ebitda)),
        ("배당수익률", _pct(valuation_sec.dividend_yield)),
        ("ROE", _pct(valuation_sec.roe)),
        ("시가총액", _fmt_money(valuation_sec.market_cap, snap.currency)),
    ]
    table_html = "".join(
        f'<div style="display:flex; padding:14px 0; border-bottom:1px solid #E5E8EB;">'
        f'<div style="width:200px; color:#8B95A1; font-size:14px;">{k}</div>'
        f'<div style="flex:1; color:#191F28; font-size:18px; font-weight:600;">{v}</div></div>'
        for k, v in val_rows
    )
    card(table_html)

    section_title("간이 적정주가", "업종 평균 PER · PBR 입력 후 계산")
    col_a, col_b = st.columns(2)
    with col_a:
        ind_per = st.number_input("업종 평균 PER (배)", min_value=0.0, value=0.0, step=0.1)
    with col_b:
        ind_pbr = st.number_input("업종 평균 PBR (배)", min_value=0.0, value=0.0, step=0.1)

    if ind_per > 0 or ind_pbr > 0:
        adj_val = valuation_mod.build(
            snap,
            industry_per=ind_per if ind_per > 0 else None,
            industry_pbr=ind_pbr if ind_pbr > 0 else None,
        )
        results = []
        if adj_val.fair_price_per:
            results.append(("PER 기반 적정주가", _fmt_price(adj_val.fair_price_per, snap.currency),
                            f"{adj_val.upside_per:+.1f}%" if adj_val.upside_per is not None else None))
        if adj_val.fair_price_pbr:
            results.append(("PBR 기반 적정주가", _fmt_price(adj_val.fair_price_pbr, snap.currency),
                            f"{adj_val.upside_pbr:+.1f}%" if adj_val.upside_pbr is not None else None))
        if results:
            for label, price, upside in results:
                upside_html = ""
                if upside:
                    color = theme.COLORS["success"] if upside.startswith("+") else theme.COLORS["danger"]
                    upside_html = f'<span style="color:{color}; font-size:14px; margin-left:12px;">{upside}</span>'
                st.markdown(
                    f'<div class="folio-card">'
                    f'<div style="color:#8B95A1; font-size:14px;">{label}</div>'
                    f'<div style="font-size:28px; font-weight:700; margin-top:6px;">'
                    f'{price}{upside_html}</div></div>',
                    unsafe_allow_html=True,
                )


# ---- PDF ----
with tab_pdf:
    section_title("리포트 PDF 다운로드", "현재 분석을 PDF로 저장합니다.")

    user_edits_input = {}
    with st.expander("정성 분석 내용 입력 (선택)", expanded=False):
        user_edits_input["risk"] = st.text_area(
            "리스크",
            placeholder="시장/사업/재무/규제 리스크를 정리해주세요.",
            height=140,
        )
        user_edits_input["investment"] = st.text_area(
            "투자 포인트",
            placeholder="성장 동력, 모멘텀, 경쟁 우위 등을 정리해주세요.",
            height=140,
        )

    if st.button("PDF 생성", type="primary"):
        with st.spinner("PDF 생성 중..."):
            pdf_bytes = build_report(snap, overview, revenue_sec, valuation_sec, user_edits_input)
            # SQLite에 분석 이력 저장
            try:
                db.save_analysis(
                    ticker=snap.ticker,
                    company_name=snap.company_name,
                    market=snap.market,
                    currency=snap.currency,
                    snapshot={
                        "current_price": snap.current_price,
                        "market_cap": snap.market_cap,
                        "per": snap.per, "pbr": snap.pbr,
                    },
                    user_edits=user_edits_input,
                )
            except Exception:
                pass

        st.success("PDF가 준비되었습니다.")
        st.download_button(
            "PDF 다운로드",
            data=pdf_bytes,
            file_name=f"Folio_{snap.ticker}_{snap.company_name}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

# 데이터 수집 경고
if snap.raw.get("dart_warning"):
    st.warning(snap.raw["dart_warning"])
if snap.raw.get("dart_error"):
    st.error(f"DART API 에러: {snap.raw['dart_error']}")
