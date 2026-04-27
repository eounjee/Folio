"""yfinance adapter for US (and any yahoo-supported) tickers.

가격/info는 yfinance에서, 재무제표는 SEC EDGAR XBRL에서 가져온다.
"""

from __future__ import annotations

import pandas as pd
import yfinance as yf

from . import sec_edgar
from .base import CompanySnapshot, DataAdapter


class YFinanceAdapter(DataAdapter):
    def fetch(self, ticker: str) -> CompanySnapshot:
        t = yf.Ticker(ticker)
        info = {}
        try:
            info = t.info or {}
        except Exception:
            info = {}

        # 시세 1년치
        try:
            hist = t.history(period="5y", interval="1d", auto_adjust=False)
            if not hist.empty:
                hist = hist.reset_index()
                hist["Date"] = pd.to_datetime(hist["Date"])
        except Exception:
            hist = pd.DataFrame()

        # 재무 — SEC EDGAR XBRL 우선, 실패 시 yfinance fallback
        sec_data = {}
        try:
            sec_data = sec_edgar.fetch_us_financials(ticker)
        except Exception:
            sec_data = {}

        def _pick(primary, fallback):
            if primary is not None and not primary.empty:
                return primary
            return fallback

        income = _pick(sec_data.get("income_statement"), _safe_financial(t, "income_stmt"))
        balance = _pick(sec_data.get("balance_sheet"), _safe_financial(t, "balance_sheet"))
        cf = _pick(sec_data.get("cash_flow"), _safe_financial(t, "cashflow"))

        # 사업부문 매출 (yfinance는 segment data 제공이 일관적이지 않음)
        segments = _segment_from_info(info)

        currency = info.get("currency", "USD") or "USD"
        market_map = {"NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ",
                      "NYQ": "NYSE", "ASE": "NYSE", "PCX": "NYSE"}
        market = market_map.get(info.get("exchange", ""), info.get("exchange", "US"))

        snap = CompanySnapshot(
            ticker=ticker.upper(),
            company_name=info.get("longName") or info.get("shortName") or ticker.upper(),
            market=market,
            currency=currency,
            region="US",
            industry=info.get("industry"),
            sector=info.get("sector"),
            country=info.get("country"),
            website=info.get("website"),
            summary=info.get("longBusinessSummary"),
            employees=info.get("fullTimeEmployees"),
            ceo=_extract_ceo(info),
            headquarters=_extract_hq(info),
            current_price=info.get("currentPrice") or info.get("regularMarketPrice"),
            previous_close=info.get("previousClose"),
            market_cap=info.get("marketCap"),
            shares_outstanding=info.get("sharesOutstanding"),
            per=info.get("trailingPE"),
            pbr=info.get("priceToBook"),
            psr=info.get("priceToSalesTrailing12Months"),
            ev_ebitda=info.get("enterpriseToEbitda"),
            dividend_yield=(info.get("dividendYield") or 0) * 100 if info.get("dividendYield") else None,
            roe=(info.get("returnOnEquity") or 0) * 100 if info.get("returnOnEquity") else None,
            price_history=hist if not hist.empty else None,
            income_statement=income,
            balance_sheet=balance,
            cash_flow=cf,
            revenue_segments=segments,
            raw={
                "info": {k: v for k, v in info.items() if isinstance(v, (str, int, float, bool, type(None)))},
                "sec_cik": sec_data.get("cik"),
                "ttm_revenue": sec_data.get("ttm_revenue"),
                "ttm_operating_income": sec_data.get("ttm_operating_income"),
                "ttm_net_income": sec_data.get("ttm_net_income"),
            },
        )
        # SEC가 발행주식수를 줬다면 yfinance보다 SEC 값을 우선
        if sec_data.get("shares_outstanding"):
            snap.shares_outstanding = sec_data["shares_outstanding"]
        return snap


def _safe_financial(t, attr: str):
    try:
        df = getattr(t, attr)
        if df is None or df.empty:
            return None
        return df
    except Exception:
        return None


def _extract_ceo(info: dict):
    officers = info.get("companyOfficers") or []
    for o in officers:
        title = (o.get("title") or "").lower()
        if "ceo" in title or "chief executive" in title:
            return o.get("name")
    if officers:
        return officers[0].get("name")
    return None


def _extract_hq(info: dict):
    parts = [info.get("city"), info.get("state"), info.get("country")]
    parts = [p for p in parts if p]
    return ", ".join(parts) if parts else None


def _segment_from_info(info: dict):
    # yfinance does not reliably expose segment revenue; placeholder.
    return None
