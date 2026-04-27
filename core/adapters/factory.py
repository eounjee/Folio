"""Pick the right adapter based on resolved region."""

from __future__ import annotations

from typing import Optional

from ..router import TickerResolution
from .base import CompanySnapshot, DataAdapter
from .dart import KoreaAdapter
from .yfinance_adapter import YFinanceAdapter


def get_adapter(region: str) -> DataAdapter:
    if region == "KR":
        return KoreaAdapter()
    return YFinanceAdapter()


def fetch_company(resolution: TickerResolution) -> CompanySnapshot:
    adapter = get_adapter(resolution.region)
    snap = adapter.fetch(resolution.ticker)
    # Resolution 정보로 보강 (이름/시장이 비어있는 경우)
    if not snap.company_name or snap.company_name == resolution.ticker:
        snap.company_name = resolution.company_name
    if not snap.market or snap.market in ("KR", "US"):
        snap.market = resolution.market
    if not snap.currency:
        snap.currency = resolution.currency
    return snap
