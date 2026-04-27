"""기업 개요 섹션."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..adapters.base import CompanySnapshot


@dataclass
class OverviewSection:
    company_name: str
    ticker: str
    market: str
    industry: Optional[str]
    sector: Optional[str]
    country: Optional[str]
    headquarters: Optional[str]
    ceo: Optional[str]
    employees: Optional[int]
    listing_date: Optional[str]
    website: Optional[str]
    summary: Optional[str]


def build(snap: CompanySnapshot) -> OverviewSection:
    return OverviewSection(
        company_name=snap.company_name,
        ticker=snap.ticker,
        market=snap.market,
        industry=snap.industry,
        sector=snap.sector,
        country=snap.country,
        headquarters=snap.headquarters,
        ceo=snap.ceo,
        employees=snap.employees,
        listing_date=snap.listing_date,
        website=snap.website,
        summary=snap.summary,
    )
