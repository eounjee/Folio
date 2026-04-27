"""Abstract base for data adapters.

Each adapter returns a normalized CompanySnapshot regardless of source.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd


@dataclass
class CompanySnapshot:
    # 식별
    ticker: str
    company_name: str
    market: str
    currency: str
    region: str

    # 개요
    industry: Optional[str] = None
    sector: Optional[str] = None
    country: Optional[str] = None
    website: Optional[str] = None
    summary: Optional[str] = None
    employees: Optional[int] = None
    listing_date: Optional[str] = None
    ceo: Optional[str] = None
    headquarters: Optional[str] = None

    # 시세
    current_price: Optional[float] = None
    previous_close: Optional[float] = None
    market_cap: Optional[float] = None
    shares_outstanding: Optional[float] = None

    # 멀티플
    per: Optional[float] = None
    pbr: Optional[float] = None
    psr: Optional[float] = None
    ev_ebitda: Optional[float] = None
    dividend_yield: Optional[float] = None
    roe: Optional[float] = None

    # 시계열 데이터 (DataFrame)
    price_history: Optional[pd.DataFrame] = field(default=None)        # Date, Open, High, Low, Close, Volume
    income_statement: Optional[pd.DataFrame] = field(default=None)     # rows=항목, cols=연도
    balance_sheet: Optional[pd.DataFrame] = field(default=None)
    cash_flow: Optional[pd.DataFrame] = field(default=None)
    revenue_segments: Optional[pd.DataFrame] = field(default=None)     # 사업부문별 매출

    # 주주
    major_shareholders: Optional[pd.DataFrame] = field(default=None)

    # 원시 데이터 (디버깅용)
    raw: dict = field(default_factory=dict)


class DataAdapter(ABC):
    """Each adapter must implement fetch() returning a CompanySnapshot."""

    @abstractmethod
    def fetch(self, ticker: str) -> CompanySnapshot:
        ...
