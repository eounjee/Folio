"""SQLite 분석 이력 저장소."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "analyses.db"


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.row_factory = sqlite3.Row
    return c


def init() -> None:
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS analyses (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ticker TEXT NOT NULL,
              company_name TEXT,
              market TEXT,
              currency TEXT,
              analyzed_at TEXT,
              snapshot_json TEXT,
              user_edits_json TEXT
            );
            CREATE TABLE IF NOT EXISTS favorites (
              ticker TEXT,
              market TEXT,
              company_name TEXT,
              region TEXT,
              added_at TEXT,
              PRIMARY KEY (ticker, market)
            );
            CREATE TABLE IF NOT EXISTS kr_corp (
              corp_code TEXT,
              stock_code TEXT,
              corp_name TEXT,
              corp_eng_name TEXT,
              modify_date TEXT,
              PRIMARY KEY (corp_code)
            );
            CREATE INDEX IF NOT EXISTS idx_kr_corp_stock ON kr_corp(stock_code);
            CREATE INDEX IF NOT EXISTS idx_kr_corp_name ON kr_corp(corp_name);
            CREATE TABLE IF NOT EXISTS us_tickers (
              ticker TEXT PRIMARY KEY,
              cik TEXT,
              company_name TEXT,
              exchange TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_us_name ON us_tickers(company_name);
            CREATE TABLE IF NOT EXISTS data_meta (
              source TEXT PRIMARY KEY,
              updated_at TEXT,
              row_count INTEGER
            );
            """
        )


# ---- 종목 마스터 데이터 ----

def replace_kr_corp(rows: list[dict]) -> int:
    init()
    with _conn() as c:
        c.execute("DELETE FROM kr_corp")
        c.executemany(
            "INSERT OR REPLACE INTO kr_corp "
            "(corp_code, stock_code, corp_name, corp_eng_name, modify_date) "
            "VALUES (?, ?, ?, ?, ?)",
            [(r.get("corp_code"), r.get("stock_code") or None,
              r.get("corp_name"), r.get("corp_eng_name"), r.get("modify_date"))
             for r in rows],
        )
        c.execute("INSERT OR REPLACE INTO data_meta (source, updated_at, row_count) "
                  "VALUES ('kr_corp', ?, ?)",
                  (datetime.now().isoformat(timespec="seconds"), len(rows)))
    return len(rows)


def replace_us_tickers(rows: list[dict]) -> int:
    init()
    with _conn() as c:
        c.execute("DELETE FROM us_tickers")
        c.executemany(
            "INSERT OR REPLACE INTO us_tickers "
            "(ticker, cik, company_name, exchange) VALUES (?, ?, ?, ?)",
            [(r["ticker"], r.get("cik"), r.get("company_name"), r.get("exchange"))
             for r in rows],
        )
        c.execute("INSERT OR REPLACE INTO data_meta (source, updated_at, row_count) "
                  "VALUES ('us_tickers', ?, ?)",
                  (datetime.now().isoformat(timespec="seconds"), len(rows)))
    return len(rows)


def get_meta(source: str) -> Optional[dict]:
    init()
    with _conn() as c:
        row = c.execute(
            "SELECT source, updated_at, row_count FROM data_meta WHERE source = ?",
            (source,),
        ).fetchone()
    return dict(row) if row else None


def search_kr_corp(query: str, limit: int = 30) -> list[dict]:
    """DB에서 한국 상장사를 검색. 종목코드/이름(한글/영문) 부분 일치."""
    init()
    q = (query or "").strip()
    if not q:
        return []
    pat = f"%{q}%"
    with _conn() as c:
        rows = c.execute(
            "SELECT corp_code, stock_code, corp_name, corp_eng_name FROM kr_corp "
            "WHERE stock_code IS NOT NULL AND stock_code != '' "
            "  AND (stock_code LIKE ? OR corp_name LIKE ? "
            "       OR corp_eng_name LIKE ? COLLATE NOCASE) "
            "ORDER BY "
            "  CASE WHEN stock_code = ? THEN 0 "
            "       WHEN corp_name = ? THEN 1 "
            "       WHEN corp_name LIKE ? THEN 2 "
            "       ELSE 3 END, "
            "  LENGTH(corp_name) "
            "LIMIT ?",
            (pat, pat, pat, q, q, f"{q}%", limit),
        ).fetchall()
    return [dict(r) for r in rows]


def search_us_tickers(query: str, limit: int = 30) -> list[dict]:
    init()
    q = (query or "").strip()
    if not q:
        return []
    pat = f"%{q}%"
    with _conn() as c:
        rows = c.execute(
            "SELECT ticker, cik, company_name, exchange FROM us_tickers "
            "WHERE ticker LIKE ? COLLATE NOCASE OR company_name LIKE ? COLLATE NOCASE "
            "ORDER BY "
            "  CASE WHEN UPPER(ticker) = UPPER(?) THEN 0 "
            "       WHEN UPPER(ticker) LIKE UPPER(?) THEN 1 "
            "       WHEN company_name LIKE ? THEN 2 "
            "       ELSE 3 END, "
            "  LENGTH(ticker) "
            "LIMIT ?",
            (pat, pat, q, f"{q}%", f"{q}%", limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_analysis(ticker: str, company_name: str, market: str, currency: str,
                  snapshot: dict, user_edits: Optional[dict] = None) -> int:
    init()
    with _conn() as c:
        cur = c.execute(
            """INSERT INTO analyses
               (ticker, company_name, market, currency, analyzed_at, snapshot_json, user_edits_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (ticker, company_name, market, currency,
             datetime.now().isoformat(timespec="seconds"),
             json.dumps(snapshot, ensure_ascii=False, default=str),
             json.dumps(user_edits or {}, ensure_ascii=False)),
        )
        return cur.lastrowid


def list_analyses(limit: int = 50) -> list[dict]:
    init()
    with _conn() as c:
        rows = c.execute(
            "SELECT id, ticker, company_name, market, currency, analyzed_at "
            "FROM analyses ORDER BY analyzed_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_favorite(ticker: str, market: str, company_name: str, region: str) -> None:
    init()
    with _conn() as c:
        c.execute(
            """INSERT OR REPLACE INTO favorites (ticker, market, company_name, region, added_at)
               VALUES (?, ?, ?, ?, ?)""",
            (ticker, market, company_name, region, datetime.now().isoformat(timespec="seconds")),
        )


def remove_favorite(ticker: str, market: str) -> None:
    init()
    with _conn() as c:
        c.execute("DELETE FROM favorites WHERE ticker = ? AND market = ?", (ticker, market))


def list_favorites() -> list[dict]:
    init()
    with _conn() as c:
        rows = c.execute(
            "SELECT ticker, market, company_name, region, added_at "
            "FROM favorites ORDER BY added_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def is_favorite(ticker: str, market: str) -> bool:
    init()
    with _conn() as c:
        row = c.execute(
            "SELECT 1 FROM favorites WHERE ticker = ? AND market = ?",
            (ticker, market),
        ).fetchone()
    return row is not None
