"""SEC Form 4 insider transactions for the insider-founder-innovation strategy (second paper account).

Lists each company's Form 4 filings with data.sec.gov's submissions API, then reads each filing's XML from www.sec.gov,
using the User-Agent in insider_founder/config.yaml (the SEC requires a contact address; the user authorized theirs for
sec.gov only). Stays under the SEC's 10 requests/second limit. Parsed filings are cached by accession number, so daily
updates only fetch new ones.

  .venv/bin/python insider_founder/sec_form4.py update [days]    fetch Form 4s filed in the last `days` (default 190)
"""
import os
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
CACHE = DATA / "form4_filings.pkl"          # {accession: [transaction rows]} (empty list = parsed, no table rows)
TICKERS = DATA / "company_tickers.json"
PAUSE = 0.12


def ua():
    # SEC requires a contact address in the User-Agent. Set SEC_USER_AGENT, or copy
    # config.example.yaml to config.yaml (git-ignored) and fill it in.
    env = os.environ.get("SEC_USER_AGENT")
    if env:
        return env
    return yaml.safe_load((HERE / "config.yaml").read_text())["sec_user_agent"]


_last = [0.0]
_lock = threading.Lock()


def _pace():
    """Global pacing across threads: at most one request start every PAUSE seconds (under the SEC's 10/second)."""
    with _lock:
        wait = PAUSE - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()


def get(url, tries=4):
    for k in range(tries):
        _pace()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua(), "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k < tries - 1:
                time.sleep(2 ** k)
                continue
            if e.code == 404:
                return None
            raise
        except (urllib.error.URLError, TimeoutError):
            if k < tries - 1:
                time.sleep(2 ** k)
                continue
            raise


def ticker_ciks(refresh=False):
    """{ticker: cik} from the SEC's company_tickers.json (class shares use '-' as Yahoo does, e.g. BRK-B)."""
    if refresh or not TICKERS.exists():
        DATA.mkdir(exist_ok=True)
        TICKERS.write_bytes(get("https://www.sec.gov/files/company_tickers.json"))
    js = json.loads(TICKERS.read_text())
    return {v["ticker"].replace(".", "-").upper(): int(v["cik_str"]) for v in js.values()}


def form4_list(cik, since):
    """[(accession, filing date, primary document)] for Forms 4 and 4/A filed on or after `since`."""
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    rec = sub["filings"]["recent"]
    out = [(a, d, p) for a, d, f, p in zip(rec["accessionNumber"], rec["filingDate"], rec["form"], rec["primaryDocument"])
           if f in ("4", "4/A") and d >= since]
    older = [x for x in sub["filings"].get("files", []) if x.get("filingTo", "") >= since]
    for x in older:
        js = json.loads(get("https://data.sec.gov/submissions/" + x["name"]))
        out += [(a, d, p) for a, d, f, p in zip(js["accessionNumber"], js["filingDate"], js["form"], js["primaryDocument"])
                if f in ("4", "4/A") and d >= since]
    return out


def _t(node, path):
    x = node.find(path)
    return x.text.strip() if x is not None and x.text else None


def parse(xml_bytes, issuer_cik, accession, filed):
    """Non-derivative transaction rows from one Form 4 XML document."""
    root = ET.fromstring(xml_bytes)
    owners = []
    for o in root.findall("reportingOwner"):
        rel = o.find("reportingOwnerRelationship")
        owners.append({"owner": _t(o, "reportingOwnerId/rptOwnerName"), "owner_cik": _t(o, "reportingOwnerId/rptOwnerCik"),
                       "director": _t(rel, "isDirector") in ("1", "true") if rel is not None else False,
                       "officer": _t(rel, "isOfficer") in ("1", "true") if rel is not None else False,
                       "ten_pct": _t(rel, "isTenPercentOwner") in ("1", "true") if rel is not None else False,
                       "title": _t(rel, "officerTitle") if rel is not None else None})
    text = xml_bytes.decode("utf-8", "replace").lower()
    plan_box = _t(root, "aff10b5One")
    rows = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        fn_ids = [f.get("id") for f in t.iter("footnoteId")]
        fn_text = " ".join((_t(root, f"footnotes/footnote[@id='{i}']") or "") for i in fn_ids).lower()
        rows.append({
            "accession": accession, "filed": filed, "issuer_cik": issuer_cik,
            "issuer_ticker": _t(root, "issuer/issuerTradingSymbol"),
            "date": _t(t, "transactionDate/value"), "code": _t(t, "transactionCoding/transactionCode"),
            "shares": float(_t(t, "transactionAmounts/transactionShares/value") or "nan"),
            "price": float(_t(t, "transactionAmounts/transactionPricePerShare/value") or "nan"),
            "acq_disp": _t(t, "transactionAmounts/transactionAcquiredDisposedCode/value"),
            "owned_after": float(_t(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value") or "nan"),
            "direct": _t(t, "ownershipNature/directOrIndirectOwnership/value"),
            "plan_10b5_1": (plan_box in ("1", "true")) or ("10b5-1" in fn_text) or ("10b5-1" in text and "plan" in fn_text),
            "amendment": False,
            **({k: v for k, v in owners[0].items()} if owners else {}),
            "n_owners": len(owners),
        })
    return rows


def update(tickers, days=190, log=lambda m: print(m, flush=True)):
    cache = pd.read_pickle(CACHE) if CACHE.exists() else {}
    since = (pd.Timestamp.today() - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    cmap = ticker_ciks()
    missing = [t for t in tickers if t not in cmap]
    done_ciks, new = set(), 0
    for n, t in enumerate(tickers):
        cik = cmap.get(t)
        if cik is None or cik in done_ciks:
            continue
        done_ciks.add(cik)
        try:
            filings = form4_list(cik, since)
        except Exception as e:  # noqa: BLE001 - keep going; report at the end
            log(f"{t}: submissions failed ({e})")
            continue
        todo = [(acc, filed, doc) for acc, filed, doc in filings if acc not in cache]

        def one(item, cik=cik):
            acc, filed, doc = item
            body = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc.split('/')[-1]}")
            try:
                return acc, (parse(body, cik, acc, filed) if body else [])
            except ET.ParseError:
                return acc, []
        with ThreadPoolExecutor(max_workers=6) as ex:
            for acc, rows in ex.map(one, todo):
                cache[acc] = rows
                new += 1
                if new % 500 == 0:
                    pd.to_pickle(cache, CACHE)
                    log(f"... {new} new filings parsed ({n + 1}/{len(tickers)} companies)")
    pd.to_pickle(cache, CACHE)
    log(f"done: {new} new filings, {len(cache)} cached; {len(missing)} tickers without a CIK: {missing[:15]}")
    return cache


def transactions():
    cache = pd.read_pickle(CACHE)
    df = pd.DataFrame([r for rows in cache.values() for r in rows])
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["filed"] = pd.to_datetime(df["filed"], errors="coerce")
    df["value"] = df["shares"] * df["price"]
    return df


def universe():
    """Current S&P 500 + S&P 400 members from the lab's frozen point-in-time inputs (refresh later from data.py)."""
    sys.path.insert(0, str(ROOT))
    S = pd.read_pickle(ROOT / "research" / "data" / "round1_inputs.pkl")
    d = S["close"].index[-1]
    return sorted(set(S["by_index"]["sp500"].members_on(d)) | set(S["by_index"]["sp400"].members_on(d)))


if __name__ == "__main__":
    if sys.argv[1] == "update":
        update(universe(), int(sys.argv[2]) if len(sys.argv) > 2 else 190)
