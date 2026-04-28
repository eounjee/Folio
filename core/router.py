"""Market auto-detection + name search router.

Decides which data adapter to route a user query to:
  - 6 digits → Korean (KOSPI/KOSDAQ)
  - 영문 티커 (1~6자리, 점/하이픈 허용) → 미국
  - 한글 포함 → 한국 이름 검색
  - 그 외 영문/숫자 혼합 → 양쪽 모두 시도
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import pandas as pd


@dataclass
class TickerResolution:
    ticker: str
    market: str
    company_name: str
    currency: str
    region: str


@dataclass
class SearchHit:
    """A single search candidate with display info (name + last price)."""
    ticker: str
    company_name: str
    market: str
    region: str
    currency: str
    current_price: Optional[float] = None
    market_cap: Optional[float] = None

    def to_resolution(self) -> "TickerResolution":
        return TickerResolution(
            ticker=self.ticker,
            market=self.market,
            company_name=self.company_name,
            currency=self.currency,
            region=self.region,
        )


_KR_CODE_RE = re.compile(r"^\d{6}$")
_US_TICKER_RE = re.compile(r"^[A-Za-z][A-Za-z\.\-]{0,5}$")
_HANGUL_RE = re.compile(r"[가-힣]")

# 자주 쓰는 통상명 → KRX 등록명 매핑 (사용자 입력 → 검색용 정식 명칭)
_KR_ALIASES = {
    "네이버": "NAVER",
    "naver": "NAVER",
    "현대자동차": "현대차",
    "현대모비스": "현대모비스",
    "기아차": "기아",
    "기아자동차": "기아",
    "lg엔솔": "LG에너지솔루션",
    "LG엔솔": "LG에너지솔루션",
    "엘지엔솔": "LG에너지솔루션",
    "엘지에너지솔루션": "LG에너지솔루션",
    "포스코": "POSCO홀딩스",
    "포스코홀딩스": "POSCO홀딩스",
    "포스코퓨처엠": "포스코퓨처엠",
    "포스코케미칼": "포스코퓨처엠",
    "삼전": "삼성전자",
    "삼성": "삼성전자",
    "하닉": "SK하이닉스",
    "하이닉스": "SK하이닉스",
    "sk하이닉스": "SK하이닉스",
    "한전": "한국전력",
    "한국전력공사": "한국전력",
    "kt": "KT",
    "엔씨": "NC",
    "엔씨소프트": "NC",
    "ncsoft": "NC",
    "카뱅": "카카오뱅크",
    "카페이": "카카오페이",
    "크래프톤": "크래프톤",
    "삼성바이오": "삼성바이오로직스",
    "삼바": "삼성바이오로직스",
    "셀트리온헬스케어": "셀트리온헬스케어",
    "한국가스공사": "한국가스공사",
    "kb": "KB금융",
    "신한": "신한지주",
    "하나금융": "하나금융지주",
    "우리금융": "우리금융지주",
    "농협": "NH투자증권",
    "한미사이언스": "한미사이언스",
    "두산": "두산",
    "두산에너빌리티": "두산에너빌리티",
    "한화": "한화",
    "GS": "GS",
    "엘지": "LG",
    "lg": "LG",
    "롯데": "롯데지주",
    "현대": "현대차",
    "신세계": "신세계",
    "이마트": "이마트",
    "오뚜기": "오뚜기",
    "농심": "농심",
    "CJ": "CJ",
    "cj": "CJ",
    "쿠콘": "쿠콘",
    "토스": "비바리퍼블리카",  # 비상장 — 매칭 안 될 가능성
}


def detect_region(query: str) -> str:
    q = query.strip()
    if not q:
        return "UNKNOWN"
    if _KR_CODE_RE.match(q):
        return "KR"
    if re.search(r"[가-힣]", q):
        return "KR"
    if _US_TICKER_RE.match(q):
        return "US"
    return "UNKNOWN"


def resolve(query: str, prefer: Optional[str] = None) -> Optional[TickerResolution]:
    """단일 종목 해석. search_all의 첫 결과 또는 직접 시도(try_direct_ticker)로 fallback."""
    region = prefer or detect_region(query)
    q = query.strip()
    has_hangul = bool(_HANGUL_RE.search(q))

    # 1) 검색 시도 — DB 우선
    hits = search_all(q, limit=5)
    if hits:
        # prefer 지역 우선
        if prefer == "KR":
            kr = next((h for h in hits if h.region == "KR"), None)
            if kr:
                return kr.to_resolution()
        elif prefer == "US":
            us = next((h for h in hits if h.region == "US"), None)
            if us:
                return us.to_resolution()
        return hits[0].to_resolution()

    # 2) 직접 티커 시도
    direct = try_direct_ticker(q)
    if direct:
        return direct.to_resolution()

    return None


# ----- KR -----

@lru_cache(maxsize=1)
def _kr_listing_cached() -> Optional[pd.DataFrame]:
    """Fetch + normalize KRX listing. Cached for the process lifetime.

    KRX 통합 listing이 모든 컬럼(Code, Name, Market, Close, Marcap)을 포함하므로
    이를 우선 사용. 실패 시 KOSPI/KOSDAQ 개별 fallback.
    """
    try:
        import FinanceDataReader as fdr
    except Exception:
        return None

    # 1) KRX 단일 listing
    try:
        df = fdr.StockListing("KRX")
        if df is not None and not df.empty:
            norm = _normalize_kr_listing(df)
            if norm is not None and not norm.empty:
                return norm.drop_duplicates(subset=["Code"], keep="first")
    except Exception:
        pass

    # 2) Fallback — 개별 market
    frames = []
    for market in ["KOSPI", "KOSDAQ", "KONEX"]:
        try:
            df = fdr.StockListing(market)
        except Exception:
            continue
        if df is None or df.empty:
            continue
        norm = _normalize_kr_listing(df)
        if norm is not None and not norm.empty:
            frames.append(norm)
    if not frames:
        return None
    merged = pd.concat(frames, ignore_index=True)
    return merged.drop_duplicates(subset=["Code"], keep="first")


def _normalize_kr_listing(df: pd.DataFrame) -> Optional[pd.DataFrame]:
    """FDR 버전마다 다른 컬럼명을 통일."""
    rename_map = {}
    cols = {c.lower(): c for c in df.columns}

    code_col = None
    for k in ["code", "symbol", "종목코드"]:
        if k in cols:
            code_col = cols[k]
            break
    name_col = None
    for k in ["name", "korean name", "종목명", "한글명", "company"]:
        if k in cols:
            name_col = cols[k]
            break
    market_col = None
    for k in ["market", "시장구분", "exchange"]:
        if k in cols:
            market_col = cols[k]
            break

    if code_col is None or name_col is None:
        return None

    out = pd.DataFrame()
    out["Code"] = df[code_col].astype(str).str.zfill(6)
    out["Name"] = df[name_col].astype(str)
    out["Market"] = df[market_col] if market_col else "KR"

    if "Industry" in df.columns:
        out["Industry"] = df["Industry"]
    elif "Sector" in df.columns:
        out["Industry"] = df["Sector"]
    else:
        out["Industry"] = None

    # 검색 프리뷰용 가격/시총 (FDR KRX listing이 제공)
    out["Close"] = pd.to_numeric(df["Close"], errors="coerce") if "Close" in df.columns else pd.NA
    out["Marcap"] = pd.to_numeric(df["Marcap"], errors="coerce") if "Marcap" in df.columns else pd.NA

    return out


def _resolve_kr(query: str) -> Optional[TickerResolution]:
    listing = _kr_listing_cached()
    if listing is None or listing.empty:
        return None

    q = query.strip()

    # 1) 6자리 코드 정확 매칭
    if _KR_CODE_RE.match(q):
        row = listing[listing["Code"] == q]
        if not row.empty:
            return _kr_row_to_resolution(row.iloc[0])
        return None

    # 2) 별칭 사전으로 정식 명칭 변환 (대소문자 무관)
    canonical = _KR_ALIASES.get(q.lower(), _KR_ALIASES.get(q, q))

    # 3) 정확 매칭 (대소문자 무관)
    exact = listing[listing["Name"].str.upper() == canonical.upper()]
    if not exact.empty:
        return _kr_row_to_resolution(exact.iloc[0])

    # 4) prefix 매칭 — 가장 짧은 이름이 본주일 확률 높음
    starts = listing[listing["Name"].str.upper().str.startswith(canonical.upper(), na=False)]
    if not starts.empty:
        starts = starts.assign(_len=starts["Name"].str.len()).sort_values("_len")
        return _kr_row_to_resolution(starts.iloc[0])

    # 5) contains 매칭
    contains = listing[listing["Name"].str.contains(re.escape(canonical), na=False, case=False)]
    if not contains.empty:
        contains = contains.assign(_len=contains["Name"].str.len()).sort_values("_len")
        return _kr_row_to_resolution(contains.iloc[0])

    # 6) 점진적 prefix shrink — "현대자동차" → "현대자동" → "현대자" → "현대"
    #    한글 입력일 때만 적용 (영문은 의미 없는 매칭 방지)
    if _HANGUL_RE.search(q) and len(q) >= 3:
        for n in range(len(q) - 1, 1, -1):
            sub = q[:n]
            matches = listing[listing["Name"].str.startswith(sub, na=False)]
            if not matches.empty:
                matches = matches.assign(_len=matches["Name"].str.len()).sort_values("_len")
                return _kr_row_to_resolution(matches.iloc[0])

    return None


def search_kr(query: str, limit: int = 8) -> list[TickerResolution]:
    """Return up to `limit` matching Korean tickers (for autocomplete)."""
    listing = _kr_listing_cached()
    if listing is None or listing.empty:
        return []
    q = query.strip()
    if not q:
        return []

    if _KR_CODE_RE.match(q):
        rows = listing[listing["Code"].str.startswith(q)]
    else:
        canonical = _KR_ALIASES.get(q.lower(), _KR_ALIASES.get(q, q))
        upper_names = listing["Name"].str.upper()
        mask = (
            upper_names.str.startswith(canonical.upper(), na=False)
            | upper_names.str.contains(re.escape(canonical.upper()), na=False)
        )
        # 점진적 prefix 제안 (한글 only)
        if not mask.any() and _HANGUL_RE.search(q) and len(q) >= 3:
            for n in range(len(q) - 1, 1, -1):
                sub = q[:n]
                m2 = listing["Name"].str.startswith(sub, na=False)
                if m2.any():
                    mask = m2
                    break
        rows = listing[mask]

    rows = rows.assign(_len=rows["Name"].str.len()).sort_values("_len").head(limit)
    return [_kr_row_to_resolution(r) for _, r in rows.iterrows()]


def _kr_row_to_resolution(row) -> TickerResolution:
    return _kr_row_to_hit(row).to_resolution()


def _kr_row_to_hit(row) -> SearchHit:
    market_raw = str(row.get("Market", "KR")).upper()
    if "KOSPI" in market_raw:
        market = "KOSPI"
    elif "KOSDAQ" in market_raw:
        market = "KOSDAQ"
    elif "KONEX" in market_raw:
        market = "KONEX"
    else:
        market = "KR"
    price = None
    if "Close" in row and pd.notna(row.get("Close")):
        try:
            price = float(row["Close"])
        except (TypeError, ValueError):
            price = None
    mcap = None
    if "Marcap" in row and pd.notna(row.get("Marcap")):
        try:
            mcap = float(row["Marcap"])
        except (TypeError, ValueError):
            mcap = None
    return SearchHit(
        ticker=str(row["Code"]).zfill(6),
        company_name=str(row["Name"]),
        market=market,
        region="KR",
        currency="KRW",
        current_price=price,
        market_cap=mcap,
    )


def search_all(query: str, limit: int = 30) -> list[SearchHit]:
    """Return up to `limit` matching tickers across KR + US, ordered by relevance.

    검색 우선순위:
      1) 한국 — DB(DART corp master, 전체 등록회사) 부분 일치 + KRX listing의 가격 보강
      2) 미국 — DB(SEC company_tickers, 전체 미국 상장사) 부분 일치
      3) 보조 — yfinance Search (영문 회사명만)

    한글 입력 → KR만.  6자리 숫자 → KR만.  영문 → KR + US 모두 (KR이 영문명도 보유).
    """
    from .storage import db as storage_db

    q = query.strip()
    if not q:
        return []
    has_hangul = bool(_HANGUL_RE.search(q))
    hits: list[SearchHit] = []
    seen: set[tuple[str, str]] = set()

    # ---- KR: DB 검색 ----
    canonical = _KR_ALIASES.get(q.lower(), _KR_ALIASES.get(q, q))
    db_rows = storage_db.search_kr_corp(canonical, limit=limit)
    if not db_rows and has_hangul and len(q) >= 3:
        # 점진적 prefix shrink — DB가 빈 결과이면 한 글자씩 줄여 시도
        for n in range(len(q) - 1, 1, -1):
            db_rows = storage_db.search_kr_corp(q[:n], limit=limit)
            if db_rows:
                break

    if db_rows:
        listing = _kr_listing_cached()
        listing_idx = (
            listing.set_index("Code") if listing is not None and not listing.empty else None
        )
        for r in db_rows:
            stock_code = (r.get("stock_code") or "").zfill(6) if r.get("stock_code") else None
            if not stock_code or stock_code in {"0" * 6, ""}:
                continue
            key = (stock_code, "KR")
            if key in seen:
                continue
            seen.add(key)
            # listing에서 시세/시총/시장 가져오기
            market = "KR"
            price, mcap = None, None
            if listing_idx is not None and stock_code in listing_idx.index:
                lr = listing_idx.loc[stock_code]
                if isinstance(lr, pd.DataFrame):
                    lr = lr.iloc[0]
                m_raw = str(lr.get("Market", "KR")).upper()
                market = (
                    "KOSPI" if "KOSPI" in m_raw
                    else "KOSDAQ" if "KOSDAQ" in m_raw
                    else "KONEX" if "KONEX" in m_raw
                    else "KR"
                )
                if pd.notna(lr.get("Close")):
                    try:
                        price = float(lr["Close"])
                    except (TypeError, ValueError):
                        pass
                if pd.notna(lr.get("Marcap")):
                    try:
                        mcap = float(lr["Marcap"])
                    except (TypeError, ValueError):
                        pass
            hits.append(SearchHit(
                ticker=stock_code,
                company_name=r.get("corp_name") or stock_code,
                market=market, region="KR", currency="KRW",
                current_price=price, market_cap=mcap,
            ))
            if len(hits) >= limit:
                break

    # KR DB가 비었을 때 → FDR listing fallback (DB 미갱신 환경 대응)
    if not hits and (has_hangul or _KR_CODE_RE.match(q)):
        listing = _kr_listing_cached()
        if listing is not None and not listing.empty:
            target = canonical.upper()
            up = listing["Name"].str.upper()
            mask = up.str.startswith(target, na=False) | up.str.contains(re.escape(target), na=False)
            if _KR_CODE_RE.match(q):
                mask = listing["Code"].str.startswith(q)
            if mask.any():
                rows = listing[mask].copy()
                if "Marcap" in rows.columns:
                    rows = rows.sort_values("Marcap", ascending=False, na_position="last")
                for _, lr in rows.head(limit).iterrows():
                    hit = _kr_row_to_hit(lr)
                    key = (hit.ticker, "KR")
                    if key in seen:
                        continue
                    seen.add(key)
                    hits.append(hit)

    # ---- US: DB 검색 (한글 입력 제외) ----
    if not has_hangul and len(hits) < limit:
        us_rows = storage_db.search_us_tickers(q, limit=limit - len(hits))
        for r in us_rows:
            ticker = (r.get("ticker") or "").upper()
            if not ticker:
                continue
            exch = (r.get("exchange") or "").upper()
            market = (
                "NASDAQ" if "NASDAQ" in exch or "NMS" in exch
                else "NYSE" if "NYSE" in exch
                else "AMEX" if "AMEX" in exch
                else exch or "US"
            )
            key = (ticker, market)
            if key in seen:
                continue
            seen.add(key)
            hits.append(SearchHit(
                ticker=ticker,
                company_name=r.get("company_name") or ticker,
                market=market, region="US", currency="USD",
                current_price=None, market_cap=None,
            ))
            if len(hits) >= limit:
                break

    # ---- KR 가격 보강 (KRX listing이 없거나 가격이 빈 경우 yfinance batch) ----
    _enrich_kr_prices_via_yfinance(hits)

    # ---- US: yfinance Search 보조 (DB가 비었거나 부족할 때) ----
    if not has_hangul and len(hits) < limit:
        try:
            import yfinance as yf
            search = yf.Search(q, max_results=limit - len(hits))
            quotes = getattr(search, "quotes", None) or []
        except Exception:
            quotes = []
        for item in quotes:
            sym = (item.get("symbol") or "").upper()
            if not sym:
                continue
            exch = (item.get("exchDisp") or item.get("exchange") or "").upper()
            qtype = (item.get("quoteType") or "").upper()
            if qtype and qtype != "EQUITY":
                continue
            if not any(k in exch for k in ["NASDAQ", "NYSE", "AMEX", "ARCA", "AMERICAN"]):
                continue
            name = item.get("longname") or item.get("shortname") or item.get("name") or sym
            market = "NASDAQ" if "NASDAQ" in exch else "NYSE"
            key = (sym, market)
            if key in seen:
                continue
            seen.add(key)
            hits.append(SearchHit(
                ticker=sym, company_name=str(name), market=market,
                region="US", currency="USD",
                current_price=None, market_cap=None,
            ))
            if len(hits) >= limit:
                break

    return hits[:limit]


def try_direct_ticker(query: str) -> Optional[SearchHit]:
    """검색 결과가 0건일 때 사용자가 입력한 값을 그대로 티커로 시도하는 fallback.

    - 6자리 숫자 → 한국 시도 (FDR)
    - 그 외 → 미국 시도 (yfinance Ticker info)
    """
    q = query.strip()
    if not q:
        return None
    if _KR_CODE_RE.match(q):
        try:
            import FinanceDataReader as fdr
            df = fdr.DataReader(q)
            if df is not None and not df.empty:
                last = df.iloc[-1]
                price = float(last["Close"]) if "Close" in last and pd.notna(last["Close"]) else None
                return SearchHit(
                    ticker=q, company_name=q, market="KR",
                    region="KR", currency="KRW", current_price=price,
                )
        except Exception:
            return None
        return None

    # 영문 → 미국 직접 시도
    sym = q.upper()
    try:
        import yfinance as yf
        info = yf.Ticker(sym).info or {}
        name = info.get("longName") or info.get("shortName")
        if not name:
            return None
        exch = info.get("exchange") or "US"
        market_map = {"NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ",
                      "NYQ": "NYSE", "ASE": "NYSE", "PCX": "NYSE"}
        market = market_map.get(exch, exch)
        currency = info.get("currency", "USD") or "USD"
        return SearchHit(
            ticker=sym, company_name=name, market=market,
            region="US", currency=currency,
            current_price=info.get("currentPrice") or info.get("regularMarketPrice"),
            market_cap=info.get("marketCap"),
        )
    except Exception:
        return None


def _enrich_kr_prices_via_yfinance(hits: list) -> None:
    """KR hit 중 가격이 비어있는 종목들을 yfinance batch로 한 번에 채움.

    KRX 사이트 다운 등으로 _kr_listing_cached가 None일 때 사용.
    .KS (KOSPI) + .KQ (KOSDAQ) 두 suffix를 모두 시도.
    """
    targets = [h for h in hits if h.region == "KR" and h.current_price is None]
    if not targets:
        return
    # 너무 많은 호출은 느려지므로 상위 10개만
    targets = targets[:10]

    try:
        import yfinance as yf
    except Exception:
        return

    symbols: list[str] = []
    for h in targets:
        # 시장이 명확하면 그 suffix만, 아니면 둘 다 시도
        if h.market == "KOSPI":
            symbols.append(f"{h.ticker}.KS")
        elif h.market == "KOSDAQ":
            symbols.append(f"{h.ticker}.KQ")
        else:
            symbols.append(f"{h.ticker}.KS")
            symbols.append(f"{h.ticker}.KQ")

    try:
        data = yf.download(symbols, period="2d", progress=False,
                           group_by="ticker", threads=True, auto_adjust=False)
    except Exception:
        return

    def _last_close(sym: str):
        try:
            if len(symbols) == 1:
                close = data["Close"]
            else:
                close = data[sym]["Close"]
            close = close.dropna()
            if close.empty:
                return None
            return float(close.iloc[-1])
        except Exception:
            return None

    for h in targets:
        for suffix in (".KS", ".KQ"):
            sym = f"{h.ticker}{suffix}"
            if sym in symbols:
                price = _last_close(sym)
                if price:
                    h.current_price = price
                    if h.market in (None, "KR"):
                        h.market = "KOSPI" if suffix == ".KS" else "KOSDAQ"
                    break


def is_exact_match(query: str) -> bool:
    """True if the query unambiguously identifies one ticker — skip the picker."""
    q = query.strip()
    if _KR_CODE_RE.match(q):
        return True
    if _US_TICKER_RE.match(q) and not _HANGUL_RE.search(q):
        # 1~6자 영문은 보통 티커. 단, 회사명일 수도 있어서 정확 여부는 알 수 없으므로 False
        return q.isupper() and len(q) <= 5
    return False


# ----- US -----

def _resolve_us(query: str) -> Optional[TickerResolution]:
    try:
        import yfinance as yf
    except Exception:
        return None

    q = query.strip()

    # 1) 영문 티커 형태면 직접 조회
    if _US_TICKER_RE.match(q):
        res = _us_lookup_ticker(q.upper())
        if res is not None:
            return res

    # 2) yfinance Search로 회사명 검색 (예: "Apple")
    try:
        search = yf.Search(q, max_results=5)
        quotes = getattr(search, "quotes", None) or []
    except Exception:
        quotes = []

    for item in quotes:
        symbol = item.get("symbol")
        if not symbol:
            continue
        # 미국 거래소만 필터
        exch = (item.get("exchDisp") or item.get("exchange") or "").upper()
        if any(k in exch for k in ["NASDAQ", "NYSE", "AMERICAN", "ARCA"]) or item.get("quoteType") == "EQUITY":
            res = _us_lookup_ticker(symbol.upper())
            if res is not None:
                return res

    return None


def _us_lookup_ticker(symbol: str) -> Optional[TickerResolution]:
    try:
        import yfinance as yf
        info = yf.Ticker(symbol).info or {}
    except Exception:
        info = {}

    name = info.get("longName") or info.get("shortName")
    if not name:
        return None

    exchange = info.get("exchange") or "US"
    market_map = {"NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ",
                  "NYQ": "NYSE", "ASE": "NYSE", "PCX": "NYSE"}
    market = market_map.get(exchange, exchange)
    currency = info.get("currency", "USD") or "USD"
    return TickerResolution(
        ticker=symbol,
        market=market,
        company_name=name,
        currency=currency,
        region="US",
    )
