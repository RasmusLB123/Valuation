"""Track record: gemmer hver analyse (dato, kurs, værdi, signal) og følger kursen frem i tiden.

Filer (i mappen 'rapporter'):
  _historik.json    en linje pr. aktie pr. dato, med kursen og signalet på analysedagen
  _opfoelgning.json seneste kurser (aktier og indeks), hentet af 'python3 kode/historik.py'

Signalet regnes her med samme regler og standardtal som Excel-arket Antagelser (vægte 25/50/25,
50 % DCF, tærskel 15 %, uenig ved faktor 2). Ændrer du tallene i Excel, ændrer det ikke gamle
signaler her: de er et fotografi af dagen. Afkast er rent kursafkast uden udbytte.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta

HISTORIK = os.path.join("rapporter", "_historik.json")
OPFOELG = os.path.join("rapporter", "_opfoelgning.json")

INDEKS = {"USD": "^GSPC", "DKK": "^OMXC25", "EUR": "^STOXX50E", "HKD": "^HSI", "GBP": "^FTSE", "SEK": "^OMX"}
INDEKS_NAVN = {"^GSPC": "S&P 500", "^OMXC25": "OMX Copenhagen 25", "^STOXX50E": "Euro Stoxx 50",
               "^HSI": "Hang Seng", "^FTSE": "FTSE 100", "^OMX": "OMX Stockholm 30"}


def _laes(sti, standard):
    try:
        with open(sti, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return standard


def _gem(sti, data):
    os.makedirs(os.path.dirname(sti), exist_ok=True)
    with open(sti, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def signal(res: dict) -> tuple[str, float | None, float | None]:
    """(signal, samlet værdi, potentiale) efter Excel-reglerne."""
    kurs = res.get("kurs")
    bear, base, bull = res.get("bear"), res.get("base"), res.get("bull")
    dcf = (bear * .25 + base * .5 + bull * .25) if None not in (bear, base, bull) else None
    mult = res.get("mult")
    if dcf is not None and mult is not None:
        samlet = dcf * .5 + mult * .5
    else:
        samlet = dcf if dcf is not None else mult
    if samlet is None or not kurs or res.get("kurs_valuta") != res.get("regnskab_valuta"):
        return "INGEN DATA", samlet, None
    pot = samlet / kurs - 1
    if dcf is not None and mult is not None and (min(dcf, mult) <= 0 or max(dcf, mult) / min(dcf, mult) > 2):
        return "USIKKER", samlet, pot
    return ("KØB" if pot > .15 else "SÆLG" if pot < -.15 else "HOLD"), samlet, pot


def _pris(sym: str, fra: str | None = None):
    """Seneste lukkekurs (eller første lukkekurs fra og med datoen 'fra'). None hvis ikke fundet."""
    try:
        import yfinance as yf
        if fra:
            d0 = datetime.fromisoformat(fra)
            h = yf.Ticker(sym).history(start=d0.strftime("%Y-%m-%d"),
                                       end=(d0 + timedelta(days=10)).strftime("%Y-%m-%d"))["Close"].dropna()
            return float(h.iloc[0]) if len(h) else None
        h = yf.Ticker(sym).history(period="5d")["Close"].dropna()
        return float(h.iloc[-1]) if len(h) else None
    except Exception:
        return None


def log(res: dict, mappe: str) -> None:
    """Gem analysen i historikken (samme aktie, samme dag = overskrives) og husk dagens kurs."""
    if not res or not res.get("ticker"):
        return
    sig, samlet, pot = signal(res)
    idx = INDEKS.get(res.get("kurs_valuta"), "^GSPC")
    post = {
        "ticker": res["ticker"], "navn": res.get("navn"), "dato": res.get("dato") or date.today().isoformat(),
        "kurs": res.get("kurs"), "valuta": res.get("kurs_valuta"), "vaerdi": samlet, "potentiale": pot,
        "signal": sig, "dcf_bear": res.get("bear"), "dcf_base": res.get("base"), "dcf_bull": res.get("bull"),
        "mult": res.get("mult"), "model": res.get("model"), "indeks": idx,
        "indeks_start": _pris(idx, res.get("dato")),
    }
    sti = os.path.join(mappe, HISTORIK)
    hist = [p for p in _laes(sti, []) if not (p["ticker"] == post["ticker"] and p["dato"] == post["dato"])]
    hist.append(post)
    _gem(sti, sorted(hist, key=lambda p: (p["dato"], p["ticker"])))
    # dagens kurs for aktien er også den seneste kurs
    ost = os.path.join(mappe, OPFOELG)
    o = _laes(ost, {"kurser": {}, "indeks": {}})
    if res.get("kurs"):
        o["kurser"][res["ticker"]] = res["kurs"]
    ip = _pris(idx)
    if ip:
        o["indeks"][idx] = ip
    o["hentet"] = date.today().isoformat()
    _gem(ost, o)


def opdater_kurser(mappe: str) -> str:
    """Hent seneste kurser for alle aktier i historikken og udfyld manglende indeksstart."""
    sti = os.path.join(mappe, HISTORIK)
    hist = _laes(sti, [])
    if not hist:
        return "Historikken er tom: analyser en aktie først (python3 vaerdi.py TICKER)."
    ost = os.path.join(mappe, OPFOELG)
    o = _laes(ost, {"kurser": {}, "indeks": {}})
    fundet = 0
    for t in sorted({p["ticker"] for p in hist}):
        k = _pris(t)
        if k:
            o["kurser"][t] = k
            fundet += 1
    for p in hist:
        idx = p["indeks"]
        if idx not in o["indeks"]:
            ip = _pris(idx)
            if ip:
                o["indeks"][idx] = ip
        if p.get("indeks_start") is None:
            p["indeks_start"] = _pris(idx, p["dato"])
    o["hentet"] = date.today().isoformat()
    _gem(ost, o)
    _gem(sti, hist)
    return f"Hentede kurser for {fundet} af {len({p['ticker'] for p in hist})} aktier."


if __name__ == "__main__":
    her = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(opdater_kurser(her))
    try:
        import oversigt
        print("Excel opdateret:", oversigt.opdater(None, her))
    except PermissionError as e:
        print(e)
