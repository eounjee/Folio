"""DART + FinanceDataReader adapter for Korean tickers.

- 시세/시가총액: FinanceDataReader (키 불필요)
- 공시 / 재무제표 / 사업부문: OpenDartReader (DART_API_KEY 필요)
"""

from __future__ import annotations

import os
from typing import Optional

import pandas as pd

from .base import CompanySnapshot, DataAdapter


class KoreaAdapter(DataAdapter):
    def fetch(self, ticker: str) -> CompanySnapshot:
        ticker = ticker.zfill(6)
        company_name = ticker
        market = "KR"
        snap = CompanySnapshot(
            ticker=ticker,
            company_name=company_name,
            market=market,
            currency="KRW",
            region="KR",
        )

        # 1) FDR: 상장정보, 가격
        try:
            import FinanceDataReader as fdr
            from ..router import _kr_listing_cached
            listing = _kr_listing_cached()
            if listing is not None:
                row = listing[listing["Code"] == ticker]
                if not row.empty:
                    r = row.iloc[0]
                    snap.company_name = r.get("Name", ticker)
                    market_raw = str(r.get("Market", "KR")).upper()
                    if "KOSPI" in market_raw:
                        snap.market = "KOSPI"
                    elif "KOSDAQ" in market_raw:
                        snap.market = "KOSDAQ"
                    else:
                        snap.market = market_raw or "KR"
                    snap.industry = r.get("Industry")
                    # 시가총액 + 발행주식수 (FDR listing 기준)
                    if "Marcap" in r and pd.notna(r.get("Marcap")):
                        try:
                            snap.market_cap = float(r["Marcap"])
                        except (TypeError, ValueError):
                            pass
                    if "Stocks" in r and pd.notna(r.get("Stocks")):
                        try:
                            snap.shares_outstanding = float(r["Stocks"])
                        except (TypeError, ValueError):
                            pass

            hist = fdr.DataReader(ticker)
            if hist is not None and not hist.empty:
                hist = hist.reset_index().rename(columns={"index": "Date"})
                if "Date" not in hist.columns:
                    hist = hist.rename(columns={hist.columns[0]: "Date"})
                hist["Date"] = pd.to_datetime(hist["Date"])
                # 최근 5년만
                cutoff = hist["Date"].max() - pd.DateOffset(years=5)
                hist = hist[hist["Date"] >= cutoff].reset_index(drop=True)
                snap.price_history = hist
                if not hist.empty:
                    last = hist.iloc[-1]
                    snap.current_price = float(last.get("Close", 0)) or None
                    if len(hist) >= 2:
                        prev = hist.iloc[-2]
                        snap.previous_close = float(prev.get("Close", 0)) or None
        except Exception:
            pass

        # 2) DART: 공시, 재무제표, 사업부문
        api_key = os.getenv("DART_API_KEY", "").strip()
        if api_key:
            try:
                _enrich_from_dart(snap, api_key)
            except Exception as exc:
                snap.raw["dart_error"] = str(exc)
        else:
            snap.raw["dart_warning"] = "DART_API_KEY 미설정 — 공시/재무 데이터 누락"

        # 3) 멀티플 계산 (가능한 경우)
        _compute_multiples(snap)

        return snap


def _enrich_from_dart(snap: CompanySnapshot, api_key: str) -> None:
    import OpenDartReader

    dart = OpenDartReader(api_key)
    ticker = snap.ticker

    # 회사 기본정보
    try:
        company = dart.company(ticker)
        if isinstance(company, pd.DataFrame) and not company.empty:
            company = company.iloc[0].to_dict()
        if isinstance(company, dict):
            snap.company_name = company.get("corp_name") or snap.company_name
            snap.ceo = company.get("ceo_nm")
            snap.headquarters = company.get("adres")
            snap.industry = snap.industry or company.get("induty_code")
            snap.website = snap.website or company.get("hm_url")
            snap.summary = snap.summary or company.get("est_dt")
            snap.listing_date = snap.listing_date or company.get("list_dt")
    except Exception:
        pass

    # 최근 사업보고서 재무제표 (최근 5년) — 연결(CFS) 우선, 없으면 별도(OFS)
    fs_list = []
    fs_divs_used: dict[int, str] = {}
    current_year = pd.Timestamp.now().year
    for year in range(current_year, current_year - 6, -1):
        fs = _fetch_year_fs(dart, ticker, year, fs_divs_used, reprt_code="11011")
        if fs is not None:
            fs["bsns_year"] = year
            fs_list.append(fs)

    # 최근 분기/반기 보고서 (TTM 계산용 — 가장 최근 연도)
    quarter_fs_list = []
    for year in (current_year, current_year - 1):
        for code, label in (("11013", "Q1"), ("11012", "H1"), ("11014", "Q3")):
            qfs = _fetch_year_fs(dart, ticker, year, {}, reprt_code=code)
            if qfs is not None:
                qfs["bsns_year"] = year
                qfs["reprt_code"] = code
                qfs["period_label"] = label
                quarter_fs_list.append(qfs)

    if fs_list:
        all_fs = pd.concat(fs_list, ignore_index=True)
        # 손익: IS + CIS 병합 — 회사마다 매출/영업이익을 IS 또는 CIS 어느 한쪽에만 둠
        snap.income_statement = _merge_income(all_fs)
        snap.balance_sheet = _pivot_fs(all_fs, "BS")
        snap.cash_flow = _pivot_fs(all_fs, "CF")
        snap.raw["dart_fs_raw"] = True
        snap.raw["dart_fs_div"] = fs_divs_used

        # TTM 계산 — 가장 최근 분기 보고서가 있으면 (FY + 누적분기 - 작년 동기 누적)
        ttm = _compute_kr_ttm(all_fs, quarter_fs_list)
        snap.raw["ttm_revenue"] = ttm.get("revenue")
        snap.raw["ttm_operating_income"] = ttm.get("operating_income")
        snap.raw["ttm_net_income"] = ttm.get("net_income")
        snap.raw["ttm_period"] = ttm.get("period_label")


def _fetch_year_fs(dart, ticker: str, year: int, fs_divs_used: dict,
                   reprt_code: str = "11011") -> Optional[pd.DataFrame]:
    """재무제표 가져오기 — CFS 우선, 비면 OFS fallback.

    reprt_code: 11011=사업보고서, 11013=1Q, 11012=반기, 11014=3Q.
    """
    for fs_div in ("CFS", "OFS"):
        try:
            df = dart.finstate_all(ticker, year, reprt_code=reprt_code, fs_div=fs_div)
        except TypeError:
            if fs_div != "CFS":
                continue
            try:
                df = dart.finstate_all(ticker, year)
            except Exception:
                df = None
        except Exception:
            df = None
        if df is not None and not df.empty:
            if reprt_code == "11011":
                fs_divs_used[year] = fs_div
            return df
    return None


def _compute_kr_ttm(annual_fs: pd.DataFrame, quarter_fs_list: list) -> dict:
    """사업보고서 + 가장 최근 분기보고서를 합쳐 TTM 산출.

    공식 (간단):
      TTM = 최근 FY + 최근 누적분기 - 작년 같은 분기까지 누적
    분기보고서가 없으면 최근 FY 값.
    """
    out = {"revenue": None, "operating_income": None, "net_income": None, "period_label": None}

    annual_pivot = _merge_income(annual_fs)
    if annual_pivot is None or annual_pivot.empty:
        return out

    cols = sorted(annual_pivot.columns, reverse=True)
    if not cols:
        return out

    rev_row = _find_row(annual_pivot, ["매출액", "수익(매출액)", "영업수익", "매출"])
    op_row = _find_row(annual_pivot, ["영업이익(손실)", "영업이익"])
    net_row = _find_row(annual_pivot, ["당기순이익(손실)", "당기순이익", "당기순손익", "순이익"])

    def _latest_value(row):
        """가장 최근 연도부터 보면서 NaN이 아닌 첫 값 + 그 연도를 반환."""
        if row is None:
            return None, None
        for c in cols:
            v = row.get(c)
            if pd.notna(v):
                try:
                    return float(v), c
                except (TypeError, ValueError):
                    continue
        return None, None

    fy_rev, rev_year = _latest_value(rev_row)
    fy_op, _ = _latest_value(op_row)
    fy_net, net_year = _latest_value(net_row)
    latest_fy = rev_year or net_year or cols[0]

    out["revenue"] = fy_rev
    out["operating_income"] = fy_op
    out["net_income"] = fy_net
    out["period_label"] = f"FY{latest_fy}"

    if not quarter_fs_list:
        return out

    # 최근 분기보고서 — bsns_year 가장 큰, period_label 우선순위 Q3 > H1 > Q1
    qdf_all = pd.concat(quarter_fs_list, ignore_index=True)
    if qdf_all.empty or "period_label" not in qdf_all.columns:
        return out
    label_priority = {"Q3": 3, "H1": 2, "Q1": 1}
    qdf_all["_p"] = qdf_all["period_label"].map(label_priority).fillna(0)
    latest_year = qdf_all["bsns_year"].max()
    latest_q = qdf_all[qdf_all["bsns_year"] == latest_year].sort_values("_p", ascending=False)
    if latest_q.empty:
        return out
    latest_label = latest_q.iloc[0]["period_label"]

    cur_q = qdf_all[(qdf_all["bsns_year"] == latest_year) & (qdf_all["period_label"] == latest_label)]
    prior_q = qdf_all[(qdf_all["bsns_year"] == latest_year - 1) & (qdf_all["period_label"] == latest_label)]

    # 누적분기 보고서가 latest_fy 이후에 발표됐는지 확인 — fy 가 latest_year - 1 이상인 경우 fallback
    if int(latest_fy) >= int(latest_year):
        return out

    cur_pivot = _merge_income(cur_q)
    prior_pivot = _merge_income(prior_q)

    def _ttm_from(account_names, fy_val):
        if fy_val is None or cur_pivot is None or prior_pivot is None:
            return None
        cur_row = _find_row(cur_pivot, account_names)
        prior_row = _find_row(prior_pivot, account_names)
        if cur_row is None or prior_row is None:
            return None
        cur_year_col = cur_pivot.columns[0]
        prior_year_col = prior_pivot.columns[0]
        try:
            cur_v = float(cur_row.get(cur_year_col))
            prior_v = float(prior_row.get(prior_year_col))
        except (TypeError, ValueError):
            return None
        if pd.isna(cur_v) or pd.isna(prior_v):
            return None
        return fy_val + cur_v - prior_v

    rev_ttm = _ttm_from(["매출액", "수익(매출액)", "영업수익"], fy_rev)
    op_ttm = _ttm_from(["영업이익", "영업이익(손실)"], fy_op)
    net_ttm = _ttm_from(["당기순이익(손실)", "당기순이익", "당기순손익"], fy_net)

    if rev_ttm is not None:
        out["revenue"] = rev_ttm
    if op_ttm is not None:
        out["operating_income"] = op_ttm
    if net_ttm is not None:
        out["net_income"] = net_ttm
    out["period_label"] = f"TTM ({latest_year}{latest_label})"

    return out


def _merge_income(all_fs: pd.DataFrame) -> Optional[pd.DataFrame]:
    """IS + CIS pivot을 병합. 같은 항목명 충돌 시 IS 우선(더 표준).

    이유: 회사마다 매출액/영업이익은 IS 또는 CIS 어느 한 곳에만 있음.
    삼성전자 = IS, SK하이닉스 = CIS. 둘 다 살려야 함.
    """
    is_pivot = _pivot_fs(all_fs, "IS")
    cis_pivot = _pivot_fs(all_fs, "CIS")
    if is_pivot is None and cis_pivot is None:
        return None
    if is_pivot is None:
        return cis_pivot
    if cis_pivot is None:
        return is_pivot
    # CIS의 행 중 IS에 없는 것만 추가
    new_rows = cis_pivot.loc[~cis_pivot.index.isin(is_pivot.index)]
    if new_rows.empty:
        return is_pivot
    # 컬럼 정렬 통일
    common_cols = sorted(set(is_pivot.columns) | set(new_rows.columns), reverse=True)
    is_pivot = is_pivot.reindex(columns=common_cols)
    new_rows = new_rows.reindex(columns=common_cols)
    return pd.concat([is_pivot, new_rows])


def _pivot_fs(df: pd.DataFrame, sj_div: str) -> Optional[pd.DataFrame]:
    """Pivot DART finstate_all into rows=항목, cols=연도."""
    if df.empty:
        return None
    sub = df[df["sj_div"] == sj_div].copy() if "sj_div" in df.columns else df.copy()
    if sub.empty:
        return None
    if "thstrm_amount" in sub.columns:
        sub["amount"] = pd.to_numeric(sub["thstrm_amount"].astype(str).str.replace(",", ""), errors="coerce")
    else:
        return None
    if "account_nm" not in sub.columns:
        return None
    pivot = sub.pivot_table(index="account_nm", columns="bsns_year", values="amount", aggfunc="first")
    return pivot.sort_index(axis=1, ascending=False)


def _compute_multiples(snap: CompanySnapshot) -> None:
    """시가총액만 보장하고, PER/PBR/ROE 자체 계산은 valuation 단계로 위임.

    Fallback 순서:
      1) FDR listing의 Marcap (이미 fetch에서 시도)
      2) current_price × shares_outstanding (둘 다 있을 때)
      3) yfinance ticker.KS / .KQ → marketCap, sharesOutstanding
    """
    if snap.market_cap is None and snap.current_price and snap.shares_outstanding:
        snap.market_cap = snap.current_price * snap.shares_outstanding

    if snap.market_cap is not None:
        return

    # yfinance fallback (KRX 다운 시)
    try:
        import yfinance as yf
        for suffix in (".KS", ".KQ"):
            try:
                info = yf.Ticker(f"{snap.ticker}{suffix}").info or {}
            except Exception:
                continue
            mcap = info.get("marketCap")
            shares = info.get("sharesOutstanding")
            price = info.get("currentPrice") or info.get("regularMarketPrice")
            if mcap:
                snap.market_cap = float(mcap)
                if shares and not snap.shares_outstanding:
                    snap.shares_outstanding = float(shares)
                if price and not snap.current_price:
                    snap.current_price = float(price)
                return
    except Exception:
        pass


def _find_row(df: pd.DataFrame, names: list[str]):
    """후보 이름들에서 '가장 최근 연도에 값이 있는' 행을 우선 반환.

    같은 회사가 옛/신 명칭(예: '당기순이익(손실)' vs '당기순이익')을 동시에 갖고,
    옛 명칭에는 과거 데이터, 신 명칭에는 최근 데이터가 들어 있는 경우가 많음.
    → 정렬 키: (최근 non-NaN 연도, non-NaN 개수). 둘 다 큰 값 우선.
    """
    if df is None:
        return None
    best_row = None
    best_key = (-1, -1)
    for n in names:
        if n in df.index:
            row = df.loc[n]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            non_na = row.dropna()
            if non_na.empty:
                continue
            # 컬럼이 연도 정수일 가능성 + 문자열 가능성 둘 다 처리
            try:
                latest_year = max(int(c) for c in non_na.index)
            except (TypeError, ValueError):
                latest_year = -1
            count = int(non_na.shape[0])
            key = (latest_year, count)
            if key > best_key:
                best_key = key
                best_row = row
    return best_row
