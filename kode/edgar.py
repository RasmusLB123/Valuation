"""Valgfri: lange regnskabsserier (10+ år) fra SEC EDGAR for amerikanske selskaber.

SEC kræver, at man oplyser kontaktoplysninger i User-Agent. Programmet bruger derfor kun
EDGAR, hvis DU selv har angivet en kontakt, enten:
    export SEC_KONTAKT="dit.navn din@email.dk"        (Mac/Linux, i samme terminal)
eller ved at lægge teksten i en fil, 'sec_kontakt.txt', i samme mappe som scriptet.
Uden kontakt springes EDGAR over, og modellen bruger yfinance (typisk 4 år).
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import date

HER = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HER, "cache")

REV_TAGS = [
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
]
EBIT_TAGS = ["OperatingIncomeLoss"]


def kontakt() -> str | None:
    k = os.environ.get("SEC_KONTAKT", "").strip()
    if not k:
        sti = os.path.join(HER, "sec_kontakt.txt")
        if os.path.exists(sti):
            with open(sti, encoding="utf-8") as f:
                k = f.read().strip()
    return k or None


def _hent(url: str, ua: str):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
    try:  # Python fra python.org på Mac mangler ofte certifikater; certifi følger med yfinance
        import ssl

        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = None
    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
        return json.loads(r.read().decode("utf-8"))


def _cached(navn: str, url: str, ua: str, max_alder_dage: int):
    os.makedirs(CACHE, exist_ok=True)
    sti = os.path.join(CACHE, navn)
    if os.path.exists(sti) and (time.time() - os.path.getmtime(sti)) < max_alder_dage * 86400:
        with open(sti, encoding="utf-8") as f:
            return json.load(f)
    d = _hent(url, ua)
    with open(sti, "w", encoding="utf-8") as f:
        json.dump(d, f)
    time.sleep(0.2)  # SEC beder om max 10 kald i sekundet
    return d


def _aarsserie(facts: dict, tags: list[str]) -> dict[str, float]:
    """{slutdato: værdi} for regnskabsår (10-K, ca. 12 måneder). Flere tags flettes (nyeste tag vinder ikke)."""
    out: dict[str, float] = {}
    gaaet = facts.get("facts", {}).get("us-gaap", {})
    for tag in tags:
        enheder = gaaet.get(tag, {}).get("units", {}).get("USD", [])
        pr_slut: dict[str, dict] = {}
        for e in enheder:
            if not str(e.get("form", "")).startswith("10-K"):
                continue
            start, slut = e.get("start"), e.get("end")
            if not start or not slut:
                continue
            try:
                dage = (date.fromisoformat(slut) - date.fromisoformat(start)).days
            except ValueError:
                continue
            if not 340 <= dage <= 380:
                continue
            if slut not in pr_slut or e.get("filed", "") > pr_slut[slut].get("filed", ""):
                pr_slut[slut] = e
        for slut, e in pr_slut.items():
            if slut not in out and e.get("val") is not None:
                out[slut] = float(e["val"])
    return out


def aarsserier(ticker: str, max_aar: int = 12) -> dict | None:
    """Returnerer {'rev': {...}, 'ebit': {...}} (slutdato -> værdi) eller None."""
    ua = kontakt()
    if not ua:
        return None
    ua = f"vaerdiansaettelse-studieprojekt {ua}"
    tickers = _cached("company_tickers.json", "https://www.sec.gov/files/company_tickers.json", ua, 30)
    cik = None
    for rec in tickers.values():
        if str(rec.get("ticker", "")).upper() == ticker.upper():
            cik = int(rec["cik_str"])
            break
    if cik is None:
        return None
    facts = _cached(f"facts_{cik}.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", ua, 7)
    rev = _aarsserie(facts, REV_TAGS)
    ebit = _aarsserie(facts, EBIT_TAGS)
    if len(rev) < 3:
        return None
    seneste = sorted(rev, reverse=True)[:max_aar]
    return {
        "rev": {d: rev[d] for d in seneste},
        "ebit": {d: ebit[d] for d in seneste if d in ebit},
    }
