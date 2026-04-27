"""ReportLab 기반 PDF 리포트 생성. (Phase 1: 간단 버전)

한글 폰트가 없으면 자동으로 시스템 폰트(AppleGothic 등)를 시도.
"""

from __future__ import annotations

import io
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle, PageBreak)


_KOREAN_FONT = "Helvetica"
_KOREAN_FONT_BOLD = "Helvetica-Bold"


def _register_korean_font() -> None:
    global _KOREAN_FONT, _KOREAN_FONT_BOLD
    candidates = [
        ("/System/Library/Fonts/Supplemental/AppleGothic.ttf", "AppleGothic"),
        ("/System/Library/Fonts/AppleSDGothicNeo.ttc", "AppleSDGothicNeo"),
        ("/Library/Fonts/AppleGothic.ttf", "AppleGothic"),
        ("/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "NanumGothic"),
    ]
    for path, name in candidates:
        try:
            pdfmetrics.registerFont(TTFont(name, path))
            _KOREAN_FONT = name
            _KOREAN_FONT_BOLD = name
            return
        except Exception:
            continue


_register_korean_font()


def _styles():
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            name="Title", fontName=_KOREAN_FONT_BOLD, fontSize=24,
            textColor=colors.HexColor("#191F28"), leading=30, spaceAfter=8),
        "subtitle": ParagraphStyle(
            name="Subtitle", fontName=_KOREAN_FONT, fontSize=12,
            textColor=colors.HexColor("#8B95A1"), leading=18, spaceAfter=20),
        "h2": ParagraphStyle(
            name="H2", fontName=_KOREAN_FONT_BOLD, fontSize=16,
            textColor=colors.HexColor("#191F28"), leading=22,
            spaceBefore=18, spaceAfter=10),
        "body": ParagraphStyle(
            name="Body", fontName=_KOREAN_FONT, fontSize=10,
            textColor=colors.HexColor("#4E5968"), leading=16, spaceAfter=6),
        "muted": ParagraphStyle(
            name="Muted", fontName=_KOREAN_FONT, fontSize=9,
            textColor=colors.HexColor("#8B95A1"), leading=14),
    }
    return styles


def build_report(snap, overview, revenue, valuation,
                 user_edits: Optional[dict] = None) -> bytes:
    """5섹션 PDF 리포트 생성. snap=CompanySnapshot, sections=각 분석 결과."""
    user_edits = user_edits or {}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=18 * mm)
    s = _styles()
    story = []

    # 표지
    story.append(Paragraph(snap.company_name, s["title"]))
    story.append(Paragraph(f"{snap.ticker} · {snap.market} · {snap.currency}", s["subtitle"]))

    if snap.current_price:
        price_str = (f"{snap.current_price:,.0f}원" if snap.currency == "KRW"
                     else f"${snap.current_price:,.2f}")
        story.append(Paragraph(f"<b>현재가</b>  {price_str}", s["body"]))

    story.append(Spacer(1, 12))

    # 1. 기업 개요
    story.append(Paragraph("1. 기업 개요", s["h2"]))
    rows = [
        ("산업", overview.industry or "—"),
        ("섹터", overview.sector or "—"),
        ("국가", overview.country or "—"),
        ("본사", overview.headquarters or "—"),
        ("대표", overview.ceo or "—"),
        ("직원수", f"{overview.employees:,}명" if overview.employees else "—"),
        ("상장일", overview.listing_date or "—"),
        ("홈페이지", overview.website or "—"),
    ]
    story.append(_kv_table(rows))
    if overview.summary:
        story.append(Spacer(1, 8))
        story.append(Paragraph(_truncate(overview.summary, 600), s["body"]))

    # 2. 매출
    story.append(Paragraph("2. 주요 매출원", s["h2"]))
    if revenue.yearly is not None and not revenue.yearly.empty:
        df = revenue.yearly.copy()
        # 숫자를 보기 좋게
        cols = ["연도"] + list(df.columns)
        data = [cols]
        for idx, row in df.iterrows():
            row_data = [str(idx)] + [_fmt_big(v, snap.currency) for v in row.values]
            data.append(row_data)
        story.append(_data_table(data))
    else:
        story.append(Paragraph("재무제표 데이터를 가져오지 못했습니다.", s["muted"]))

    # 3. 리스크
    story.append(Paragraph("3. 리스크", s["h2"]))
    risk_text = user_edits.get("risk") or "리스크 분석은 분석 화면에서 직접 입력하거나 LLM으로 초안을 생성하세요."
    story.append(Paragraph(risk_text, s["body"]))

    # 4. 투자 포인트
    story.append(Paragraph("4. 투자 포인트", s["h2"]))
    inv_text = user_edits.get("investment") or "투자 포인트 분석은 분석 화면에서 직접 입력하거나 LLM으로 초안을 생성하세요."
    story.append(Paragraph(inv_text, s["body"]))

    # 5. 밸류에이션
    story.append(Paragraph("5. 밸류에이션", s["h2"]))
    val_rows = [
        ("PER", _fmt_x(valuation.per)),
        ("PBR", _fmt_x(valuation.pbr)),
        ("PSR", _fmt_x(valuation.psr)),
        ("EV/EBITDA", _fmt_x(valuation.ev_ebitda)),
        ("배당수익률", f"{valuation.dividend_yield:.2f}%" if valuation.dividend_yield else "—"),
        ("ROE", f"{valuation.roe:.2f}%" if valuation.roe else "—"),
    ]
    story.append(_kv_table(val_rows))

    if valuation.fair_price_per or valuation.fair_price_pbr:
        story.append(Spacer(1, 8))
        story.append(Paragraph("간이 적정주가", s["h2"]))
        fp = []
        if valuation.fair_price_per:
            up = f" (Upside {valuation.upside_per:+.1f}%)" if valuation.upside_per else ""
            fp.append(("PER 기반", _fmt_price(valuation.fair_price_per, snap.currency) + up))
        if valuation.fair_price_pbr:
            up = f" (Upside {valuation.upside_pbr:+.1f}%)" if valuation.upside_pbr else ""
            fp.append(("PBR 기반", _fmt_price(valuation.fair_price_pbr, snap.currency) + up))
        story.append(_kv_table(fp))

    story.append(Spacer(1, 18))
    story.append(Paragraph(
        "본 리포트는 자동 생성된 초안이며 투자 권유가 아닙니다. 모든 투자 책임은 본인에게 있습니다.",
        s["muted"]))

    doc.build(story)
    return buf.getvalue()


def _kv_table(rows):
    t = Table(rows, colWidths=[35 * mm, 130 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _KOREAN_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#8B95A1")),
        ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#191F28")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E8EB")),
    ]))
    return t


def _data_table(data):
    t = Table(data, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _KOREAN_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F4F6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#191F28")),
        ("FONTNAME", (0, 0), (-1, 0), _KOREAN_FONT_BOLD),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5E8EB")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
    ]))
    return t


def _fmt_big(v, currency: str) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return "—"
    try:
        v = float(v)
    except Exception:
        return "—"
    if currency == "KRW":
        if abs(v) >= 1e12:
            return f"{v/1e12:,.2f}조"
        if abs(v) >= 1e8:
            return f"{v/1e8:,.0f}억"
        return f"{v:,.0f}"
    if abs(v) >= 1e9:
        return f"${v/1e9:,.2f}B"
    if abs(v) >= 1e6:
        return f"${v/1e6:,.1f}M"
    return f"${v:,.0f}"


def _fmt_x(v) -> str:
    if v is None:
        return "—"
    try:
        return f"{v:.2f}배"
    except Exception:
        return "—"


def _fmt_price(v, currency: str) -> str:
    if v is None:
        return "—"
    if currency == "KRW":
        return f"{v:,.0f}원"
    return f"${v:,.2f}"


def _truncate(text: str, n: int) -> str:
    if len(text) <= n:
        return text
    return text[:n] + "…"
