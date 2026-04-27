"""상장사 마스터 데이터 다운로드/갱신.

- 한국: DART corpCode.xml (전체 등록 회사) + FinanceDataReader KRX listing(시세 보강)
- 미국: SEC EDGAR company_tickers.json + company_tickers_exchange.json (거래소 정보)

캐시 정책: 7일 단위 자동 갱신, 또는 사용자가 수동으로 강제 갱신.
"""

from __future__ import annotations

import io
import os
import zipfile
from datetime import datetime, timedelta
from typing import Optional

import requests

from .storage import db

REFRESH_DAYS = 7

DART_CORP_CODE_URL = "https://opendart.fss.or.kr/api/corpCode.xml"
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_TICKERS_EXCHANGE_URL = "https://www.sec.gov/files/company_tickers_exchange.json"


def _is_stale(source: str) -> bool:
    meta = db.get_meta(source)
    if not meta or not meta.get("updated_at"):
        return True
    try:
        ts = datetime.fromisoformat(meta["updated_at"])
    except Exception:
        return True
    return datetime.now() - ts > timedelta(days=REFRESH_DAYS)


def ensure_kr(force: bool = False) -> dict:
    """KR corp master를 필요 시 갱신. 결과 메타 반환."""
    if force or _is_stale("kr_corp"):
        try:
            count = _refresh_kr_corp()
            return {"refreshed": True, "rows": count}
        except Exception as exc:
            return {"refreshed": False, "error": str(exc)}
    return {"refreshed": False, "rows": (db.get_meta("kr_corp") or {}).get("row_count", 0)}


def ensure_us(force: bool = False) -> dict:
    if force or _is_stale("us_tickers"):
        try:
            count = _refresh_us_tickers()
            return {"refreshed": True, "rows": count}
        except Exception as exc:
            return {"refreshed": False, "error": str(exc)}
    return {"refreshed": False, "rows": (db.get_meta("us_tickers") or {}).get("row_count", 0)}


def _refresh_kr_corp() -> int:
    """DART corpCode.xml 다운로드 → 파싱 → SQLite 저장."""
    api_key = os.getenv("DART_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DART_API_KEY가 설정되지 않았습니다 (.env).")

    # API는 zip 파일을 반환 (안에 CORPCODE.xml)
    resp = requests.get(DART_CORP_CODE_URL, params={"crtfc_key": api_key}, timeout=60)
    resp.raise_for_status()
    content = resp.content
    if not content.startswith(b"PK"):
        # 에러 응답일 가능성 (JSON으로 status code)
        try:
            txt = content.decode("utf-8", errors="ignore")
        except Exception:
            txt = ""
        raise RuntimeError(f"DART API가 zip이 아닌 응답을 보냄: {txt[:200]}")

    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        # 안의 첫 xml 파일 (CORPCODE.xml)
        xml_name = next((n for n in zf.namelist() if n.lower().endswith(".xml")), None)
        if xml_name is None:
            raise RuntimeError("DART zip에 xml이 없음")
        xml_bytes = zf.read(xml_name)

    rows = _parse_dart_corp_xml(xml_bytes)
    return db.replace_kr_corp(rows)


def _parse_dart_corp_xml(xml_bytes: bytes) -> list[dict]:
    """DART corpCode.xml은 다음 컬럼: corp_code, corp_name, corp_eng_name, stock_code, modify_date.

    lxml/xml.etree 둘 다 사용 가능. 표준 라이브러리만 사용.
    """
    import xml.etree.ElementTree as ET

    root = ET.fromstring(xml_bytes)
    rows = []
    for el in root.findall("./list"):
        rows.append({
            "corp_code": (el.findtext("corp_code") or "").strip(),
            "corp_name": (el.findtext("corp_name") or "").strip(),
            "corp_eng_name": (el.findtext("corp_eng_name") or "").strip() or None,
            "stock_code": (el.findtext("stock_code") or "").strip() or None,
            "modify_date": (el.findtext("modify_date") or "").strip() or None,
        })
    return rows


def _refresh_us_tickers() -> int:
    """SEC EDGAR company_tickers_exchange.json 우선 시도, 실패 시 company_tickers.json."""
    headers = {"User-Agent": os.getenv("SEC_USER_AGENT", "Folio Analyzer eounjee@gmail.com")}

    rows = []
    # 1) exchange 정보 포함 버전
    try:
        resp = requests.get(SEC_TICKERS_EXCHANGE_URL, headers=headers, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        # data = {"fields": ["cik","name","ticker","exchange"], "data": [[...], ...]}
        fields = data.get("fields") or []
        idx_cik = fields.index("cik") if "cik" in fields else 0
        idx_name = fields.index("name") if "name" in fields else 1
        idx_tic = fields.index("ticker") if "ticker" in fields else 2
        idx_exc = fields.index("exchange") if "exchange" in fields else 3
        for r in data.get("data", []):
            try:
                rows.append({
                    "ticker": str(r[idx_tic]).upper(),
                    "cik": str(r[idx_cik]).zfill(10),
                    "company_name": str(r[idx_name]),
                    "exchange": (r[idx_exc] if idx_exc < len(r) else None) or None,
                })
            except (IndexError, TypeError):
                continue
    except Exception:
        rows = []

    # 2) Fallback — exchange 없는 버전
    if not rows:
        resp = requests.get(SEC_TICKERS_URL, headers=headers, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        # data = {"0": {"cik_str": int, "ticker": str, "title": str}, ...}
        for _, r in data.items():
            rows.append({
                "ticker": str(r.get("ticker", "")).upper(),
                "cik": str(r.get("cik_str", "")).zfill(10),
                "company_name": r.get("title"),
                "exchange": None,
            })

    rows = [r for r in rows if r.get("ticker")]
    return db.replace_us_tickers(rows)
