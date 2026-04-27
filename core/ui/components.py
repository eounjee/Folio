"""Reusable Toss-style UI components."""

from __future__ import annotations

import textwrap
from typing import Optional

import streamlit as st

from .theme import COLORS


def _md(html: str) -> None:
    """Render HTML in Streamlit, stripping any leading indentation that
    would otherwise be parsed as a markdown code block."""
    st.markdown(textwrap.dedent(html).strip(), unsafe_allow_html=True)


def fmt_number(value: Optional[float], unit: str = "", decimals: int = 0) -> str:
    """Format a number with thousands separator + unit."""
    if value is None or (isinstance(value, float) and (value != value)):  # NaN
        return "—"
    try:
        if decimals > 0:
            return f"{value:,.{decimals}f}{unit}"
        return f"{value:,.0f}{unit}"
    except (TypeError, ValueError):
        return "—"


def fmt_currency(value: Optional[float], currency: str = "KRW") -> str:
    if value is None:
        return "—"
    if currency == "KRW":
        return f"{value:,.0f}원"
    if currency == "USD":
        return f"${value:,.2f}"
    return f"{value:,.2f} {currency}"


def fmt_pct(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:+.{decimals}f}%"


def hero(name: str, ticker: str, market: str, price: Optional[float],
         change: Optional[float], change_pct: Optional[float], currency: str = "KRW") -> None:
    """Top hero block: 회사명, 티커, 시장, 주가, 변동."""
    if change is None or change == 0:
        change_color = COLORS["text_muted"]
        sign = ""
    elif change > 0:
        change_color = COLORS["danger"]  # 한국식 상승 빨강
        sign = "+"
    else:
        change_color = COLORS["primary"]
        sign = ""

    price_str = fmt_currency(price, currency) if price is not None else "—"
    change_str = ""
    if change is not None and change_pct is not None:
        change_str = f"{sign}{change:,.2f} ({sign}{change_pct:.2f}%)"

    _md(f"""
<div style="margin-bottom: 32px;">
<div class="folio-hero-name">{name}</div>
<div class="folio-hero-meta">{ticker} · {market}</div>
<div class="folio-hero-price">{price_str}</div>
<div class="folio-hero-change" style="color: {change_color};">{change_str}</div>
</div>
""")


def metric_card(label: str, value: str, delta: Optional[str] = None,
                delta_dir: Optional[str] = None) -> str:
    """Returns HTML for a single metric card. Use inside metric_row()."""
    delta_html = ""
    if delta:
        cls = ""
        if delta_dir == "up":
            cls = "up"
        elif delta_dir == "down":
            cls = "down"
        delta_html = f'<div class="folio-metric-delta {cls}">{delta}</div>'
    return (
        f'<div class="folio-metric">'
        f'<div class="folio-metric-label">{label}</div>'
        f'<div class="folio-metric-value">{value}</div>'
        f'{delta_html}'
        f'</div>'
    )


def metric_row(cards: list[str]) -> None:
    """Render a horizontally scrollable row of metric cards."""
    inner = "".join(cards)
    _md(f'<div class="folio-hscroll">{inner}</div>')


def card(content_html: str, sub: bool = False) -> None:
    cls = "folio-card-sub" if sub else "folio-card"
    # 내부 content_html에 들여쓰기가 있어도 코드블록으로 해석되지 않도록 한 줄로 합침.
    flat = " ".join(line.strip() for line in content_html.splitlines() if line.strip())
    _md(f'<div class="{cls}">{flat}</div>')


def section_title(title: str, subtitle: Optional[str] = None) -> None:
    sub = (
        f'<div style="color:{COLORS["text_muted"]};font-size:14px;margin-top:4px;">{subtitle}</div>'
        if subtitle else ""
    )
    _md(
        f'<div style="margin: 28px 0 14px 0;">'
        f'<div style="font-size:20px;font-weight:600;color:{COLORS["text_title"]};">{title}</div>'
        f'{sub}</div>'
    )


def empty_state(message: str, hint: Optional[str] = None) -> None:
    hint_html = (
        f'<div style="color:{COLORS["text_muted"]};font-size:14px;margin-top:8px;">{hint}</div>'
        if hint else ""
    )
    _md(
        f'<div style="text-align:center; padding:60px 20px; background:{COLORS["bg_sub"]}; '
        f'border-radius:18px; margin: 16px 0;">'
        f'<div style="font-size:16px; color:{COLORS["text_body"]}; font-weight:500;">{message}</div>'
        f'{hint_html}</div>'
    )
