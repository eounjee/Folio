"""SEC EDGAR XBRL companyfacts adapter.

Fetches GAAP-standardized financial facts directly from SEC, replacing
yfinance's munged Yahoo data for US tickers.

Endpoint: https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json
Headers: User-Agent required (set via SEC_USER_AGENT env var).
"""

from __future__ import annotations

import os
from typing import Optional

import pandas as pd
import requests

from ..storage import db


# GAAP 항목 후보 (SEC가 회사마다 다른 키를 사용하므로 우선순위 리스트)
# 매출
REVENUE_KEYS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueGoodsNet",
]
# 영업이익
OPERATING_INCOME_KEYS = [
    "OperatingIncomeLoss",
]
# 순이익
NET_INCOME_KEYS = [
    "NetIncomeLoss",
    "ProfitLoss",
]
# 자산총계
ASSETS_KEYS = ["Assets"]
# 자본총계
EQUITY_KEYS = [
    "StockholdersEquity",
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
]
# 영업현금흐름
CFO_KEYS = [
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
]
# 발행주식수
SHARES_KEYS = [
    "EntityCommonStockSharesOutstanding",
    "CommonStockSharesOutstanding",
    "WeightedAverageNumberOfSharesOutstandingBasic",
    "WeightedAverageNumberOfDilutedSharesOutstanding",
]


def get_cik(ticker: str) -> Optional[str]:
    """SEC us_tickers 테이블에서 CIK 조회."""
    rows = db.search_us_tickers(ticker.upper(), limit=5)
    for r in rows:
        if (r.get("ticker") or "").upper() == ticker.upper():
            cik = r.get("cik")
            if cik:
                return str(cik).zfill(10)
    return None


def fetch_companyfacts(cik: str) -> Optional[dict]:
    """SEC companyfacts JSON 다운로드."""
    headers = {"User-Agent": os.getenv("SEC_USER_AGENT", "Folio Analyzer eounjee@gmail.com")}
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code != 200:
            return None
        return resp.json()
    except Exception:
        return None


def _extract_annual_series(facts: dict, keys: list[str], unit_pref: list[str]) -> Optional[pd.Series]:
    """후보 키 전체에서 FY 데이터를 모아 fy별 최신값을 반환.

    회사마다 같은 개념을 다른 키로 보고함 (예: NVDA는 Revenues, AAPL은
    RevenueFromContractWithCustomer...). 우선순위 키만 보지 말고 union 해서
    fy별로 가장 최근 filed 값을 사용.
    """
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    rows = []
    for key in keys:
        node = us_gaap.get(key)
        if not node:
            continue
        units = node.get("units") or {}
        for unit in unit_pref:
            arr = units.get(unit)
            if not arr:
                continue
            for a in arr:
                if a.get("fp") != "FY":
                    continue
                if a.get("form") not in ("10-K", "10-K/A", "20-F", "40-F"):
                    continue
                rows.append({
                    "key": key,
                    "fy": a.get("fy"),
                    "val": a.get("val"),
                    "filed": a.get("filed"),
                    "end": a.get("end"),
                    "_priority": keys.index(key),
                })
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["filed"] = pd.to_datetime(df["filed"], errors="coerce")
    df = df.dropna(subset=["fy", "val"])
    if df.empty:
        return None
    # fy별로: 최신 filed 우선, 동률이면 우선순위 높은(작은 priority) 키
    df = df.sort_values(["fy", "filed", "_priority"], ascending=[True, False, True])
    df = df.drop_duplicates(subset=["fy"], keep="first")
    ser = df.set_index("fy")["val"].astype(float).sort_index(ascending=False)
    return ser


def _extract_quarterly_series(facts: dict, keys: list[str], unit_pref: list[str]) -> Optional[pd.DataFrame]:
    """후보 키 전체에서 분기/연간 데이터를 모아 (end, fp) 별 최신값 반환."""
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    rows = []
    for key in keys:
        node = us_gaap.get(key)
        if not node:
            continue
        units = node.get("units") or {}
        for unit in unit_pref:
            arr = units.get(unit)
            if not arr:
                continue
            for a in arr:
                rows.append({
                    "fy": a.get("fy"),
                    "fp": a.get("fp"),
                    "val": a.get("val"),
                    "end": a.get("end"),
                    "filed": a.get("filed"),
                    "_priority": keys.index(key),
                })
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["end"] = pd.to_datetime(df["end"], errors="coerce")
    df["filed"] = pd.to_datetime(df["filed"], errors="coerce")
    df["val"] = pd.to_numeric(df["val"], errors="coerce")
    df = df.dropna(subset=["end", "val", "fp"])
    if df.empty:
        return None
    # 같은 (end, fp)가 여러 키에서 올 수 있음 → 우선순위 높은 키 + 최신 filed 우선
    df = df.sort_values(["end", "fp", "_priority", "filed"], ascending=[True, True, True, False])
    df = df.drop_duplicates(subset=["end", "fp"], keep="first")
    return df


def fetch_us_financials(ticker: str) -> dict:
    """SEC EDGAR에서 미국 재무제표를 가져와 정규화. 결과:

    {
        "income_statement": DataFrame (rows=항목, cols=연도),
        "balance_sheet": DataFrame,
        "cash_flow": DataFrame,
        "ttm_revenue": float, "ttm_operating_income": float, "ttm_net_income": float,
        "shares_outstanding": float, "cik": str, "facts_raw": dict (raw로 저장 안 함, 메타만)
    }
    """
    cik = get_cik(ticker)
    if not cik:
        return {}

    facts = fetch_companyfacts(cik)
    if not facts:
        return {"cik": cik, "error": "companyfacts fetch failed"}

    usd = ["USD"]
    shares_unit = ["shares", "USD/shares"]

    # 연간 시계열
    rev = _extract_annual_series(facts, REVENUE_KEYS, usd)
    op = _extract_annual_series(facts, OPERATING_INCOME_KEYS, usd)
    net = _extract_annual_series(facts, NET_INCOME_KEYS, usd)
    assets = _extract_annual_series(facts, ASSETS_KEYS, usd)
    equity = _extract_annual_series(facts, EQUITY_KEYS, usd)
    cfo = _extract_annual_series(facts, CFO_KEYS, usd)

    income = pd.DataFrame()
    if rev is not None:
        income["매출"] = rev
    if op is not None:
        income["영업이익"] = op
    if net is not None:
        income["순이익"] = net
    income = income.T  # rows=항목, cols=연도
    if not income.empty:
        income.columns = [str(c) for c in income.columns]

    bs = pd.DataFrame()
    if assets is not None:
        bs["자산총계"] = assets
    if equity is not None:
        bs["자본총계"] = equity
    bs = bs.T
    if not bs.empty:
        bs.columns = [str(c) for c in bs.columns]

    cf = pd.DataFrame()
    if cfo is not None:
        cf["영업현금흐름"] = cfo
    cf = cf.T
    if not cf.empty:
        cf.columns = [str(c) for c in cf.columns]

    # TTM 계산 (분기 데이터 사용)
    ttm = _compute_ttm_set(facts)

    # 발행주식수 (가장 최근)
    shares = None
    s_ser = _extract_annual_series(facts, SHARES_KEYS, shares_unit)
    if s_ser is not None and not s_ser.empty:
        shares = float(s_ser.iloc[0])

    return {
        "income_statement": income if not income.empty else None,
        "balance_sheet": bs if not bs.empty else None,
        "cash_flow": cf if not cf.empty else None,
        "ttm_revenue": ttm.get("revenue"),
        "ttm_operating_income": ttm.get("operating_income"),
        "ttm_net_income": ttm.get("net_income"),
        "shares_outstanding": shares,
        "cik": cik,
    }


def _compute_ttm_set(facts: dict) -> dict:
    """최근 4개 분기 합계로 TTM(Trailing 12 Months)를 계산."""
    out = {}
    for key, name in (
        (REVENUE_KEYS, "revenue"),
        (OPERATING_INCOME_KEYS, "operating_income"),
        (NET_INCOME_KEYS, "net_income"),
    ):
        df = _extract_quarterly_series(facts, key, ["USD"])
        if df is None or df.empty:
            out[name] = None
            continue
        # 분기 단위 데이터만 (fp = Q1/Q2/Q3/FY) — 보통 'frame'에 분기는 USD-CY{Year}Q{N}I 형태
        # 가장 단순: 최근 4개 분기(fp가 Q1, Q2, Q3, Q4 또는 FY-누계 전 분기) 의 val 합
        # SEC는 일반적으로 FY는 누계, Q1/Q2/Q3 도 누계. 분기 단독 값은 직접 계산 필요.
        # Pragmatic 방식: 가장 최근 'fp=FY' 1개 + 그 다음 분기들이 있으면 누적 차이로 보정
        out[name] = _ttm_from_cumulative(df)
    return out


def _ttm_from_cumulative(df: pd.DataFrame) -> Optional[float]:
    """SEC XBRL 분기는 누계 기준이 많음. 가장 최근 4분기 합 또는 FY 값 반환."""
    if df is None or df.empty:
        return None
    df = df.dropna(subset=["end", "val"]).copy()
    if df.empty:
        return None
    df = df.sort_values("end")
    # 가장 최근 FY 값
    fy_rows = df[df["fp"] == "FY"]
    latest_fy = fy_rows.iloc[-1] if not fy_rows.empty else None

    # 가장 최근 분기 보고서 (Q1/Q2/Q3) — fp이 Q*인 것 중 latest end
    q_rows = df[df["fp"].isin(["Q1", "Q2", "Q3"])]
    latest_q = q_rows.iloc[-1] if not q_rows.empty else None

    # 최신 분기 보고가 직전 FY보다 더 최신이면, FY + 차이 보정
    if latest_q is not None and latest_fy is not None:
        if latest_q["end"] > latest_fy["end"]:
            # 누계 분기 (예: Q3 누계 = 9개월) — 작년 같은 분기 누계 찾기
            fp = latest_q["fp"]
            prior_q_rows = q_rows[(q_rows["fp"] == fp) & (q_rows["end"] < latest_q["end"])]
            if not prior_q_rows.empty:
                prior_q = prior_q_rows.iloc[-1]
                ttm = float(latest_fy["val"]) + float(latest_q["val"]) - float(prior_q["val"])
                return ttm
        return float(latest_fy["val"])

    if latest_fy is not None:
        return float(latest_fy["val"])
    if latest_q is not None:
        return float(latest_q["val"])
    return None
