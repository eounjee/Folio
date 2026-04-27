"""매출 분석 섹션 — 매출/영업이익/순이익 추이, 성장률."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from ..adapters.base import CompanySnapshot


@dataclass
class RevenueSection:
    yearly: pd.DataFrame = field(default_factory=pd.DataFrame)   # cols: 매출, 영업이익, 순이익
    yoy_growth: pd.DataFrame = field(default_factory=pd.DataFrame)  # 전년 대비 성장률 %
    operating_margin: Optional[pd.Series] = None
    net_margin: Optional[pd.Series] = None
    segments: Optional[pd.DataFrame] = None


_REV_KEYS = {
    "KR": ["매출액", "수익(매출액)", "영업수익"],
    "US_revenue": ["Total Revenue", "TotalRevenue"],
    "KR_op": ["영업이익", "영업이익(손실)"],
    "US_op": ["Operating Income", "OperatingIncome"],
    "KR_net": ["당기순이익", "당기순이익(손실)", "당기순손익"],
    "US_net": ["Net Income", "NetIncome", "Net Income Common Stockholders"],
}


def build(snap: CompanySnapshot) -> RevenueSection:
    sec = RevenueSection()
    income = snap.income_statement
    if income is None or income.empty:
        return sec

    # 한국 vs 미국 데이터 형태 차이 흡수
    revenue = _find(income, _REV_KEYS["KR"] + _REV_KEYS["US_revenue"])
    op_income = _find(income, _REV_KEYS["KR_op"] + _REV_KEYS["US_op"])
    net_income = _find(income, _REV_KEYS["KR_net"] + _REV_KEYS["US_net"])

    if revenue is None and op_income is None and net_income is None:
        return sec

    df = pd.DataFrame()
    if revenue is not None:
        df["매출"] = revenue
    if op_income is not None:
        df["영업이익"] = op_income
    if net_income is not None:
        df["순이익"] = net_income

    # 컬럼이 datetime이면 연도 라벨로 변환
    df.index = [_label(c) for c in df.index]
    df = df.sort_index()

    sec.yearly = df

    # 성장률 (전년대비)
    if not df.empty:
        sec.yoy_growth = df.pct_change() * 100

    # 마진
    if "매출" in df.columns and df["매출"].notna().any():
        rev = df["매출"].replace(0, pd.NA)
        if "영업이익" in df.columns:
            sec.operating_margin = (df["영업이익"] / rev) * 100
        if "순이익" in df.columns:
            sec.net_margin = (df["순이익"] / rev) * 100

    sec.segments = snap.revenue_segments
    return sec


def _find(df: pd.DataFrame, names: list[str]):
    """Find a row by exact match across index, return as Series indexed by columns."""
    if df is None:
        return None
    # df의 행이 항목명, 열이 연도라고 가정
    for name in names:
        if name in df.index:
            row = df.loc[name]
            # 만약 같은 이름 행이 여러 개면 first
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            return row
    return None


def _label(col) -> str:
    if hasattr(col, "year"):
        return str(col.year)
    return str(col)
