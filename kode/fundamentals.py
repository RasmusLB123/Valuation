"""Samler alle inputs til den dybe model: regnskaber, beta, renter, analytikerestimater.

Kilder: yfinance (altid) og SEC EDGAR (valgfrit, kun amerikanske selskaber, se edgar.py).
Alt hentes uden API-nøgle. Mangler noget, falder koden tilbage på rimelige standarder og
skriver en note, så rapporten viser, hvad der er hentet, og hvad der er antaget.
"""
from __future__ import annotations

import statistics

import yfinance as yf

import data
import datakontrol
import edgar
from tal import pct, som_tal

DEFAULT_RF = 0.03
DEFAULT_TAX_USD = 0.21
DEFAULT_TAX_ANDRE = 0.22


def _df(t, attr):
    try:
        df = getattr(t, attr)
    except Exception:
        return None
    if df is None or getattr(df, "empty", False):
        return None
    return df


def _row(df, names, n=10):
    """Op til n årsværdier, nyeste først. Beholder None, så årene forbliver på linje."""
    if df is None:
        return []
    for nm in names:
        if nm in df.index:
            return [som_tal(v) for v in df.loc[nm].tolist()[:n]]
    return []


def _datoer(df, n=10):
    """Periodernes slutdatoer (ÅÅÅÅ-MM-DD), nyeste først, på linje med _row."""
    if df is None:
        return []
    return [str(c)[:10] for c in df.columns[:n]]


def _first(lst):
    return lst[0] if lst and lst[0] is not None else None


def live_rf():
    """10-årig amerikansk statsrente fra Yahoo (^TNX). Kun korrekt for USD-pengestrømme."""
    try:
        h = yf.Ticker("^TNX").history(period="5d")["Close"].dropna()
        v = float(h.iloc[-1]) / 100
        return v if 0.005 < v < 0.15 else None
    except Exception:
        return None


def live_fx(fra: str, til: str):
    """Kurs for 1 enhed 'fra'-valuta i 'til'-valuta (fx EUR -> DKK) fra Yahoo. None hvis ikke fundet."""
    try:
        h = yf.Ticker(f"{fra}{til}=X").history(period="5d")["Close"].dropna()
        v = float(h.iloc[-1])
        return v if v > 0 else None
    except Exception:
        return None


def regress_beta(ticker: str, index: str = "^GSPC") -> float | None:
    """Beta fra ugentlige afkast de seneste 5 år mod et indeks."""
    try:
        import numpy as np
        import pandas as pd

        a = yf.Ticker(ticker).history(period="5y", interval="1wk")["Close"]
        b = yf.Ticker(index).history(period="5y", interval="1wk")["Close"]
        a.index = pd.to_datetime(a.index).tz_localize(None).normalize()
        b.index = pd.to_datetime(b.index).tz_localize(None).normalize()
        df = pd.concat([a, b], axis=1, join="inner").dropna()
        r = df.pct_change().dropna()
        if len(r) < 100:
            return None
        cov = np.cov(r.iloc[:, 0], r.iloc[:, 1])
        return float(cov[0, 1] / cov[1, 1])
    except Exception:
        return None


def get_fundamentals(ticker: str, rf_override: float | None = None) -> dict:
    c = data.get_company_data(ticker)  # kurs, aktier, markedsværdi, gæld, kontanter m.m.
    t = yf.Ticker(ticker)
    notes = list(c["warnings"])

    inc, bal, cf = _df(t, "income_stmt"), _df(t, "balance_sheet"), _df(t, "cashflow")
    aar = _datoer(inc)
    rev = _row(inc, ["Total Revenue", "Operating Revenue"])
    ebit = _row(inc, ["Operating Income", "EBIT"])
    pretax = _row(inc, ["Pretax Income"])
    taxp = _row(inc, ["Tax Provision"])
    intexp = _row(inc, ["Interest Expense", "Interest Expense Non Operating"])
    da = _row(cf, ["Depreciation And Amortization", "Depreciation Amortization Depletion",
                   "Depreciation & Amortization"]) or _row(inc, ["Reconciled Depreciation"])
    capex = _row(cf, ["Capital Expenditure", "Capital Expenditures"])
    debt_l = _row(bal, ["Total Debt"])
    cash_l = _row(bal, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"])
    eq_l = _row(bal, ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])
    ic_l = _row(bal, ["Invested Capital"])

    if not _first(rev):
        raise ValueError("Ingen omsætning fundet i regnskaberne (Yahoo har ikke data for denne ticker)")

    price_ccy = c["price_currency"]
    usd = price_ccy == "USD"
    hist_kilde = f"yfinance ({len([x for x in rev if x])} regnskabsår)"
    # serier med årstal (nyeste først); år uden tal springes over, så datoerne viser eventuelle huller
    rev_par = [(d, r) for d, r in zip(aar, rev) if r]
    rev_aar, rev_hist = [d for d, _ in rev_par], [r for _, r in rev_par]
    m_par = [(d, e / r) for d, r, e in zip(aar, rev, ebit) if r and e is not None]
    margin_aar, margins = [d for d, _ in m_par], [m for _, m in m_par]

    # ---- valgfrit: lange serier fra SEC EDGAR (amerikanske selskaber) ----
    edgar_status = None
    if usd and "." not in ticker:
        if not edgar.kontakt():
            edgar_status = ("SEC EDGAR er ikke brugt. Sæt SEC_KONTAKT (se edgar.py) for at få 10+ års regnskaber "
                            "i stedet for 4 år fra Yahoo.")
        else:
            try:
                e = edgar.aarsserier(ticker)
                if e:
                    ds = sorted(e["rev"], reverse=True)
                    rev_aar, rev_hist = ds, [e["rev"][d] for d in ds]
                    margin_aar = [d for d in ds if d in e["ebit"] and e["rev"][d]]
                    margins = [e["ebit"][d] / e["rev"][d] for d in margin_aar]
                    hist_kilde = f"SEC EDGAR 10-K ({len(ds)} regnskabsår, {ds[-1][:4]}-{ds[0][:4]})"
                else:
                    edgar_status = "SEC EDGAR: ingen brugbare årsdata fundet for tickeren - brugte yfinance."
            except Exception as ex:
                edgar_status = f"SEC EDGAR kunne ikke bruges ({type(ex).__name__}) - brugte yfinance."
    if edgar_status:
        notes.append(edgar_status)

    # ---- skat ----
    rates = [tp / pt for tp, pt in zip(taxp[:3], pretax[:3]) if tp is not None and pt and pt > 0]
    tax_default = DEFAULT_TAX_USD if usd else DEFAULT_TAX_ANDRE
    if rates:
        tax = min(0.30, max(0.10, statistics.mean(rates)))
        tax_kilde = f"effektiv skat, gennemsnit af {len(rates)} år"
    else:
        tax, tax_kilde = tax_default, "standardsats (effektiv skat kunne ikke beregnes)"

    # ---- risikofri rente og beta ----
    if rf_override is not None:
        rf, rf_kilde = rf_override, "angivet af dig"
    else:
        rf = live_rf() if usd else None
        rf_kilde = "10-årig US-statsrente (^TNX, Yahoo)" if rf else ""
        if rf is None:
            rf = DEFAULT_RF
            rf_kilde = f"standard {pct(DEFAULT_RF)}"
            if not usd:
                notes.append(f"Risikofri rente for {c['financial_currency'] or 'regnskabsvalutaen'} er skønnet "
                             f"til {pct(DEFAULT_RF)}. Angiv den selv med 'rf' i antagelser/{ticker}.json.")
    beta_raw = regress_beta(ticker) if usd else None
    if beta_raw is not None:
        beta = (2 / 3) * beta_raw + (1 / 3)
        beta_kilde = "5 års ugentlig regression mod S&P 500, rå " + f"{beta_raw:.2f}".replace(".", ",") + ", justeret mod 1"
    elif c["beta"]:
        beta, beta_kilde = c["beta"], "Yahoo, 5 år månedligt"
    else:
        beta, beta_kilde = 1.0, "standard (ingen data)"
        notes.append("Beta mangler - brugte 1,0.")
    beta = min(2.0, max(0.5, beta))

    # ---- gældsrente ----
    kd = None
    d2 = [x for x in debt_l[:2] if x]
    if intexp and intexp[0] is not None and d2:
        kd = abs(intexp[0]) / (sum(d2) / len(d2))

    # ---- estimater ----
    est: dict = {}
    try:
        re_ = t.revenue_estimate
        if re_ is not None and len(re_) > 0:
            for p in ("0y", "+1y"):
                if p in re_.index:
                    row = re_.loc[p]
                    est[p] = {"growth": som_tal(row.get("growth")), "avg": som_tal(row.get("avg")),
                              "n": som_tal(row.get("numberOfAnalysts")),
                              "year_ago": som_tal(row.get("yearAgoRevenue"))}
    except Exception:
        pass
    targets = {}
    try:
        targets = t.analyst_price_targets or {}
    except Exception:
        pass

    ic = _first(ic_l)
    if not ic and _first(eq_l) is not None and _first(debt_l) is not None:
        ic = _first(eq_l) + _first(debt_l) - (_first(cash_l) or 0.0)

    # ---- seneste kvartaler: Yahoos årsregnskab halter ofte et helt år bagud ----
    rev_ttm = ebit_ttm = None
    q_datoer: list[str] = []
    qb_dato = None
    debt_q = cash_q = ic_q = None
    try:
        qi = _df(t, "quarterly_income_stmt")
        q_datoer = _datoer(qi, 4)
        qr = _row(qi, ["Total Revenue", "Operating Revenue"], 4)
        qe = _row(qi, ["Operating Income", "EBIT"], 4)
        # kun hvis de fire kvartaler ligger lige efter hinanden (Yahoo springer af og til et over)
        if len(qr) == 4 and all(qr) and datakontrol.fortloebende_kvartaler(q_datoer):
            rev_ttm = sum(qr)
            if len(qe) == 4 and all(x is not None for x in qe):
                ebit_ttm = sum(qe)
        qb = _df(t, "quarterly_balance_sheet")
        qb_dato = (_datoer(qb, 1) or [None])[0]
        debt_q = _first(_row(qb, ["Total Debt"], 1))
        cash_q = _first(_row(qb, ["Cash Cash Equivalents And Short Term Investments",
                                   "Cash And Cash Equivalents"], 1))
        ic_q = _first(_row(qb, ["Invested Capital"], 1))
    except Exception:
        pass
    debt_use = debt_q if debt_q is not None else (_first(debt_l) if _first(debt_l) is not None else c["total_debt"])
    cash_use = cash_q if cash_q is not None else (_first(cash_l) if _first(cash_l) is not None else c["total_cash"])
    net_debt_use = (debt_use - cash_use) if (debt_q is not None and cash_q is not None) else c["net_debt"]
    if ic_q:
        ic = ic_q
    if debt_q is not None:
        notes.append(f"Gæld og kontanter er fra seneste kvartalsbalance ({qb_dato or 'nyeste kvartal'}).")

    # ---- aktier: 'sharesOutstanding' er ofte kun én aktieklasse; det samlede antal står i 'implied' ----
    samlet = c["implied_shares"]
    if not samlet and c["market_cap"] and c["price"] and price_ccy not in ("GBp", "GBX", "ZAc", "ILA"):
        samlet = c["market_cap"] / c["price"]  # (London-kurser er i pence, markedsværdien i pund)

    return {
        "rev_ttm": rev_ttm, "ebit_ttm": ebit_ttm, "q_datoer": q_datoer,
        "ticker": ticker, "name": c["name"], "sector": c["sector"], "industry": c["industry"],
        "price": c["price"], "price_ccy": price_ccy, "fin_ccy": c["financial_currency"],
        "mcap": c["market_cap"], "shares": c["shares_outstanding"] or samlet,
        "shares_yahoo": c["shares_outstanding"], "shares_implied": samlet,
        "debt": debt_use,
        "cash": cash_use,
        "net_debt": net_debt_use,
        "pe": c["trailing_pe"], "ev_ebitda": c["ev_to_ebitda"], "eps": c["trailing_eps"],
        "ebitda": c["latest_ebitda"],
        "rev0": _first(rev), "ebit0": _first(ebit), "aar_dato": aar[0] if aar else None,
        "rev_hist": rev_hist, "rev_aar": rev_aar, "margins": margins, "margin_aar": margin_aar,
        "hist_kilde": hist_kilde,
        "da0": _first(da), "capex0": _first(capex),
        "invested_capital": ic,
        "tax": tax, "tax_kilde": tax_kilde,
        "rf": rf, "rf_kilde": rf_kilde, "beta": beta, "beta_kilde": beta_kilde,
        "kd": kd, "est": est, "targets": targets, "notes": notes,
    }
