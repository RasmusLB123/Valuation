"""Værdiansæt en eller flere aktier. Startpunktet for hele projektet.

Brug:
    python3 vaerdi.py MU                 # Micron med den dybe model
    python3 vaerdi.py NKE ADS.DE PUM.DE  # flere ad gangen
    python3 vaerdi.py                    # spørger efter tickers
    python3 vaerdi.py MU --simpel        # den simple model (faste vækst- og WACC-regler)

Peers findes automatisk ud fra selskabets branche på Yahoo Finance, medmindre research-filen
angiver dem ("peers"). Ligger der en fil antagelser/TICKER.json, bruges de researchede
antagelser derfra. Rapporten printes og gemmes i rapporter/, og aktien lægges ind i
Excel-oversigten Vaerdiansaettelser.xlsx sammen med et teknisk lag (trend, 200-dages
gennemsnit, RSI og nærmeste støtte). Ingen API-nøgle og ingen betaling.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

import yfinance as yf

PROJEKT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(PROJEKT, "kode"))

import analyse  # noqa: E402  (modulerne ligger i kode/)
import bank  # noqa: E402
import dyb  # noqa: E402
import teknisk  # noqa: E402

RF, ERP, KD, TAX = 0.03, 0.05, 0.045, 0.22  # standardtal (den simple model; ERP også i den dybe)


def find_peers(ticker: str, n: int = 5) -> list[str]:
    """De største selskaber i samme branche (ellers samme sektor), uden selskabet selv."""
    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        return []
    own = ticker.upper()
    for kind, key_name in ((yf.Industry, "industryKey"), (yf.Sector, "sectorKey")):
        key = info.get(key_name)
        if not key:
            continue
        try:
            top = kind(key).top_companies
            symbols = [str(s) for s in top.index if str(s).upper() != own]
        except Exception:
            continue
        if len(symbols) >= 3:
            return symbols[:n]
    return []


def analyser(ticker: str, peers: list[str], simpel: bool, er_bank: bool):
    """Bankmodellen, hvis research-filen siger det; ellers den dybe model med den simple som reserve."""
    if er_bank:
        try:
            return bank.analyze_bank(ticker, peers, None, ERP), bank.analyze_bank.last
        except Exception as e:
            print(f"Bankmodellen kunne ikke køre ({type(e).__name__}: {e}).")
    if not simpel:
        try:
            return dyb.analyze_deep(ticker, peers, None, ERP), dyb.analyze_deep.last
        except Exception as e:
            print(f"Den dybe model kunne ikke køre ({type(e).__name__}: {e}).")
            print("Bruger den simple model i stedet.")
    rapport = analyse.analyze(ticker, peers, RF, ERP, KD, TAX)
    last = dict(analyse.analyze.last)
    last.update({"model": "Simpel", "kursmaal": None, "implied_vaekst": None})
    return rapport, last


def run(ticker: str, simpel: bool = False) -> None:
    ticker = ticker.strip().upper()
    if not ticker:
        return
    try:
        ov = dyb.load_overrides(ticker)
    except ValueError as e:  # ugyldig JSON
        print(f"\nResearch-filen antagelser/{ticker}.json kan ikke læses: {e}")
        return
    if ov:
        print(f"\nBruger research-antagelser fra antagelser/{ticker}.json")
    print(f"Henter data for {ticker} ...")
    peers = ov.get("peers") if isinstance(ov.get("peers"), list) else find_peers(ticker)
    if peers:
        print(f"Sammenligner med: {', '.join(peers)}")
    else:
        print("Kunne ikke finde peers automatisk - multipler springes over.")
    try:
        rapport, last = analyser(ticker, peers, simpel, str(ov.get("model", "")).lower() == "bank")
    except Exception as e:
        print(f"\nKunne ikke analysere {ticker}: {type(e).__name__}: {e}")
        print("Tjek at tickeren er skrevet rigtigt (danske aktier slutter på .CO, fx NOVO-B.CO), "
              "at du har internet, og prøv igen om et minut.")
        return

    print("\n" + rapport)
    mappe = os.path.join(PROJEKT, "rapporter")
    os.makedirs(mappe, exist_ok=True)
    sti = os.path.join(mappe, f"{ticker}_{date.today().isoformat()}.md")
    with open(sti, "w", encoding="utf-8") as f:
        f.write(rapport)
    print(f"\nRapport gemt: {sti}")

    # Teknisk lag til Excel (trend, 200-dages gns., RSI, støtte); fejl her må ikke vælte analysen
    try:
        tek = teknisk.hent(ticker)
        last.update(tek)
        print(teknisk.beskriv(tek))
    except Exception as e:
        print(f"Teknisk lag kunne ikke beregnes: {e}")

    # Opdater Excel-oversigten (fejl her må ikke vælte selve analysen)
    try:
        import oversigt
        print(f"Excel-oversigt opdateret: {oversigt.opdater(last, PROJEKT)}")
    except ImportError:
        print("Excel springes over. Installér med: python3 -m pip install openpyxl")
    except Exception as e:
        print(f"Excel kunne ikke opdateres: {e}")


def main() -> None:
    p = argparse.ArgumentParser(description="Værdiansæt aktier med DCF, multipler og scenarier "
                                            "(data fra Yahoo Finance, ingen API-nøgle).")
    p.add_argument("tickers", nargs="*", help="fx MU, NOVO-B.CO, ADS.DE (udelad for at blive spurgt)")
    p.add_argument("--simpel", action="store_true", help="brug den simple model (faste vækst- og WACC-regler)")
    a = p.parse_args()
    if a.tickers:
        for t in a.tickers:
            run(t, a.simpel)
        return
    print("Skriv en ticker (fx MU, AAPL, NOVO-B.CO). Tom linje afslutter.")
    while True:
        try:
            t = input("\nTicker: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not t.strip():
            break
        run(t, a.simpel)


if __name__ == "__main__":
    main()
