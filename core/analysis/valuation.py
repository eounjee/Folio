"""밸류에이션 섹션 — 멀티플 + 5년 PER/PBR 밴드 + 간이 적정주가."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from ..adapters.base import CompanySnapshot


@dataclass
class ValuationSection:
    per: Optional[float] = None
    pbr: Optional[float] = None
    psr: Optional[float] = None
    ev_ebitda: Optional[float] = None
    dividend_yield: Optional[float] = None
    roe: Optional[float] = None
    market_cap: Optional[float] = None
    current_price: Optional[float] = None

    per_band: Optional[pd.DataFrame] = None  # 5년 PER 밴드 (시계열)
    fair_price_per: Optional[float] = None
    fair_price_pbr: Optional[float] = None
    upside_per: Optional[float] = None       # %
    upside_pbr: Optional[float] = None


def build(snap: CompanySnapshot,
          industry_per: Optional[float] = None,
          industry_pbr: Optional[float] = None) -> ValuationSection:
    # 자체 계산 — 시총 ÷ TTM 순이익, 시총 ÷ 자본총계, TTM 순이익 ÷ 자본총계
    own_per, own_pbr, own_psr, own_roe = _compute_multiples(snap)

    sec = ValuationSection(
        per=own_per if own_per is not None else snap.per,
        pbr=own_pbr if own_pbr is not None else snap.pbr,
        psr=own_psr if own_psr is not None else snap.psr,
        ev_ebitda=snap.ev_ebitda,
        dividend_yield=snap.dividend_yield,
        roe=own_roe if own_roe is not None else snap.roe,
        market_cap=snap.market_cap,
        current_price=snap.current_price,
    )

    # 간이 적정주가
    if industry_per and snap.income_statement is not None and snap.shares_outstanding:
        eps = _latest_eps(snap)
        if eps:
            sec.fair_price_per = industry_per * eps
            if snap.current_price:
                sec.upside_per = (sec.fair_price_per / snap.current_price - 1) * 100

    if industry_pbr and snap.balance_sheet is not None and snap.shares_outstanding:
        bps = _latest_bps(snap)
        if bps:
            sec.fair_price_pbr = industry_pbr * bps
            if snap.current_price:
                sec.upside_pbr = (sec.fair_price_pbr / snap.current_price - 1) * 100

    return sec


def _compute_multiples(snap: CompanySnapshot):
    """시가총액과 재무제표를 직접 사용해 PER/PBR/PSR/ROE 자체 계산.

    한국: TTM 데이터가 없으면 가장 최근 연간 값을 fallback.
    미국: snap.raw["ttm_*"] 가 SEC EDGAR에서 채워져 있으면 그것을 사용.
    """
    if not snap.market_cap:
        return None, None, None, None

    raw = snap.raw or {}
    ttm_net = raw.get("ttm_net_income")
    ttm_rev = raw.get("ttm_revenue")

    # TTM이 없으면 income_statement의 최근 연도 사용
    income = snap.income_statement
    if (ttm_net is None or ttm_rev is None) and income is not None and not income.empty:
        rev = _row_value(income, ["매출", "매출액", "수익(매출액)", "Total Revenue", "Revenues"])
        net = _row_value(income, ["순이익", "당기순이익", "당기순이익(손실)", "Net Income", "NetIncomeLoss"])
        if ttm_rev is None:
            ttm_rev = rev
        if ttm_net is None:
            ttm_net = net

    # 자본총계 (BPS용)
    bs = snap.balance_sheet
    equity = None
    if bs is not None and not bs.empty:
        equity = _row_value(bs, ["자본총계", "Total Equity", "Stockholders Equity",
                                 "Common Stock Equity", "자본총계", "StockholdersEquity"])

    per = None
    pbr = None
    psr = None
    roe = None
    if ttm_net and ttm_net > 0:
        per = snap.market_cap / ttm_net
    if equity and equity > 0:
        pbr = snap.market_cap / equity
        if ttm_net is not None:
            roe = (ttm_net / equity) * 100
    if ttm_rev and ttm_rev > 0:
        psr = snap.market_cap / ttm_rev

    return per, pbr, psr, roe


def _row_value(df, candidate_names) -> Optional[float]:
    """첫 매칭되는 row의 가장 최근(첫 컬럼) 값."""
    if df is None or df.empty:
        return None
    for name in candidate_names:
        if name in df.index:
            row = df.loc[name]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            try:
                latest = row.dropna().iloc[0]
                return float(latest)
            except Exception:
                continue
    return None


def _latest_eps(snap: CompanySnapshot) -> Optional[float]:
    income = snap.income_statement
    if income is None or income.empty or not snap.shares_outstanding:
        return None
    candidates = ["당기순이익", "당기순이익(손실)", "Net Income"]
    for name in candidates:
        if name in income.index:
            row = income.loc[name]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            try:
                latest = row.dropna().iloc[0]
                return float(latest) / float(snap.shares_outstanding)
            except Exception:
                continue
    return None


def _latest_bps(snap: CompanySnapshot) -> Optional[float]:
    bs = snap.balance_sheet
    if bs is None or bs.empty or not snap.shares_outstanding:
        return None
    candidates = ["자본총계", "Total Equity", "Stockholders Equity", "Common Stock Equity"]
    for name in candidates:
        if name in bs.index:
            row = bs.loc[name]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            try:
                latest = row.dropna().iloc[0]
                return float(latest) / float(snap.shares_outstanding)
            except Exception:
                continue
    return None
