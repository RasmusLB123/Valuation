"""Teknisk lag: trend, 200-dages gennemsnit, RSI og nærmeste støtte for hver aktie.

Excel-arket viser tallene ved siden af værdiansættelsen, så fundamental og teknisk analyse kan
læses samlet, fx "billig, men i nedtrend". Beregningerne er rene funktioner af kurshistorikken
og kan testes uden netværk. Kun hent() bruger yfinance.

Definitioner:
  Trend     Optrend, når kursen og 50-dages gennemsnittet begge ligger over 200-dages gennemsnittet.
            Nedtrend, når begge ligger under. Ellers Sidelæns (signalerne peger hver sin vej).
  RSI (14)  Wilders RSI over 14 dage. Over 70 kaldes overkøbt, under 30 oversolgt.
  Støtte    Den højeste bund under kursen inden for de seneste to år. En bund er en dag, hvor
            dagens laveste kurs er den laveste i 10 handelsdage før og efter. Findes ingen bund
            under kursen, handles aktien på sit laveste niveau i perioden, og feltet står tomt.

Opdatér det tekniske lag for alle aktier i Excel uden at værdiansætte igen:
    python3 kode/teknisk.py
"""
from __future__ import annotations

import json
import os
from datetime import date

RSI_DAGE = 14
BUND_VINDUE = 10  # handelsdage på hver side af en bund


def sma(kurser: list[float], n: int) -> float | None:
    """Simpelt gennemsnit af de seneste n kurser (None, hvis der er for få)."""
    if n <= 0 or len(kurser) < n:
        return None
    return sum(kurser[-n:]) / n


def rsi(kurser: list[float], n: int = RSI_DAGE) -> float | None:
    """Wilders RSI: gennemsnitlig stigning mod gennemsnitligt fald, udglattet over n dage."""
    if len(kurser) < n + 1:
        return None
    skift = [b - a for a, b in zip(kurser, kurser[1:])]
    op = sum(max(d, 0.0) for d in skift[:n]) / n
    ned = sum(max(-d, 0.0) for d in skift[:n]) / n
    for d in skift[n:]:
        op = (op * (n - 1) + max(d, 0.0)) / n
        ned = (ned * (n - 1) + max(-d, 0.0)) / n
    if ned == 0:
        return 100.0 if op > 0 else 50.0
    return 100 - 100 / (1 + op / ned)


def bunde(lavest: list[float], vindue: int = BUND_VINDUE) -> list[float]:
    """Dage, hvor den laveste kurs er den laveste i 'vindue' dage før og efter."""
    return [lavest[i] for i in range(vindue, len(lavest) - vindue)
            if lavest[i] == min(lavest[i - vindue:i + vindue + 1])]


def stoette(lavest: list[float], kurs: float, vindue: int = BUND_VINDUE) -> float | None:
    """Nærmeste støtte: den højeste bund under kursen (None, hvis kursen ligger under alle bunde)."""
    under = [b for b in bunde(lavest, vindue) if b < kurs]
    return max(under) if under else None


def trend(kurs: float, sma50: float | None, sma200: float | None) -> str | None:
    if sma50 is None or sma200 is None:
        return None
    if kurs > sma200 and sma50 > sma200:
        return "Optrend"
    if kurs < sma200 and sma50 < sma200:
        return "Nedtrend"
    return "Sidelæns"


def beregn(lukkekurser: list[float], lavest: list[float] | None = None) -> dict:
    """Alle tekniske nøgletal ud fra lukkekurser (ældste først) og dagens laveste kurser."""
    if not lukkekurser:
        return {}
    kurs = lukkekurser[-1]
    s50, s200 = sma(lukkekurser, 50), sma(lukkekurser, 200)
    st = stoette(lavest if lavest else lukkekurser, kurs)
    return {
        "tek_kurs": kurs,
        "tek_trend": trend(kurs, s50, s200),
        "tek_sma50": s50,
        "tek_sma200": s200,
        "tek_vs_200": kurs / s200 - 1 if s200 else None,
        "tek_rsi": rsi(lukkekurser),
        "tek_stoette": st,
        "tek_til_stoette": st / kurs - 1 if st else None,
    }


def hent(ticker: str) -> dict:
    """Hent to års dagskurser fra Yahoo og beregn det tekniske lag. Tom dict ved fejl."""
    try:
        import yfinance as yf
        h = yf.Ticker(ticker).history(period="2y", auto_adjust=True)
        h = h.dropna(subset=["Close", "Low"])
    except Exception:
        return {}
    if h.empty:
        return {}
    res = beregn([float(x) for x in h["Close"]], [float(x) for x in h["Low"]])
    res["tek_dato"] = h.index[-1].date().isoformat() if hasattr(h.index[-1], "date") else date.today().isoformat()
    return res


def beskriv(t: dict) -> str:
    """Én linje til terminalen, fx 'Nedtrend · kurs -8,1 % under 200d · RSI 34 · støtte 120,50 (-4,2 %)'."""
    if not t:
        return "Teknisk lag: kunne ikke hente kurshistorik."
    from tal import num, pct
    dele = [t.get("tek_trend") or "for kort historik til trend"]
    if t.get("tek_vs_200") is not None:
        dele.append(f"kurs {pct(t['tek_vs_200'])} mod 200d-gns.")
    if t.get("tek_rsi") is not None:
        dele.append(f"RSI {num(t['tek_rsi'], 0)}")
    if t.get("tek_stoette") is not None:
        dele.append(f"støtte {num(t['tek_stoette'])} ({pct(t['tek_til_stoette'])})")
    else:
        dele.append("ingen støtte under kursen (laveste niveau i 2 år)")
    return "Teknisk lag: " + " · ".join(dele)


def opdater_alle(mappe: str) -> str:
    """Hent det tekniske lag igen for alle aktier i oversigten og gem det i lageret."""
    import oversigt
    lager = os.path.join(mappe, oversigt.LAGER)
    try:
        with open(lager, encoding="utf-8") as f:
            gemt = json.load(f)
    except (OSError, ValueError):
        return "Oversigten er tom: analyser en aktie først (python3 vaerdi.py TICKER)."
    fundet = 0
    for ticker, rec in gemt.items():
        t = hent(ticker)
        if t:
            rec.update(t)
            fundet += 1
    with open(lager, "w", encoding="utf-8") as f:
        json.dump(gemt, f, ensure_ascii=False, indent=1)
    return f"Teknisk lag opdateret for {fundet} af {len(gemt)} aktier."


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    her = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(opdater_alle(her))
    try:
        import oversigt
        print("Excel opdateret:", oversigt.opdater(None, her))
    except PermissionError as e:
        print(e)
