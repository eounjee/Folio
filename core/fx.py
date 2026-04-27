"""환율 변환 유틸리티.

yfinance KRW=X 시세를 1시간 캐시. USD↔KRW 양방향 변환.
"""

from __future__ import annotations

import time
from typing import Optional


_cache: dict[str, tuple[float, float]] = {}  # pair -> (rate, expires_at)
_TTL = 3600  # 1시간


def _now() -> float:
    return time.time()


def get_usd_krw() -> Optional[float]:
    """1 USD = ? KRW.  실패 시 None."""
    cached = _cache.get("USDKRW")
    if cached and cached[1] > _now():
        return cached[0]
    try:
        import yfinance as yf
        # 'KRW=X' 는 USD/KRW (1 USD를 KRW로) — yfinance 표준
        t = yf.Ticker("KRW=X")
        info = t.info or {}
        rate = info.get("regularMarketPrice") or info.get("previousClose")
        if not rate:
            hist = t.history(period="5d")
            if hist is not None and not hist.empty:
                rate = float(hist["Close"].iloc[-1])
        if rate:
            _cache["USDKRW"] = (float(rate), _now() + _TTL)
            return float(rate)
    except Exception:
        return None
    return None


def convert(amount: Optional[float], from_ccy: str, to_ccy: str) -> Optional[float]:
    """amount in from_ccy → to_ccy. None-safe."""
    if amount is None:
        return None
    if from_ccy == to_ccy:
        return amount
    rate = get_usd_krw()
    if rate is None or rate <= 0:
        return None
    if from_ccy == "USD" and to_ccy == "KRW":
        return amount * rate
    if from_ccy == "KRW" and to_ccy == "USD":
        return amount / rate
    return None


def format_money(amount: Optional[float], currency: str) -> str:
    """통화별 보기 좋은 단위 (조/억 또는 B/M)."""
    if amount is None:
        return "—"
    try:
        v = float(amount)
    except (TypeError, ValueError):
        return "—"
    if currency == "KRW":
        if abs(v) >= 1e12:
            return f"{v/1e12:,.2f}조원"
        if abs(v) >= 1e8:
            return f"{v/1e8:,.0f}억원"
        if abs(v) >= 1e4:
            return f"{v/1e4:,.0f}만원"
        return f"{v:,.0f}원"
    if currency == "USD":
        if abs(v) >= 1e9:
            return f"${v/1e9:,.2f}B"
        if abs(v) >= 1e6:
            return f"${v/1e6:,.1f}M"
        if abs(v) >= 1e3:
            return f"${v/1e3:,.1f}K"
        return f"${v:,.2f}"
    return f"{v:,.0f} {currency}"
