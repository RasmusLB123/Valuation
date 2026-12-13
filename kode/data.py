"""Datahentning via yfinance (gratis, uofficiel Yahoo Finance-kilde).

Danske tickers har suffikset .CO (fx NOVO-B.CO, MAERSK-B.CO), tyske .DE.
US-tickers bruges direkte (fx AAPL).
"""
from __future__ import annotations

import statistics

import yfinance as yf

from tal import som_tal


def _series(df, names, n=4):
    """Op til n seneste årsværdier (nyeste først) for første matchende rækkenavn."""
    if df is None or df.empty:
        return []
    for name in names:
        if name in df.index:
            vals = [som_tal(v) for v in df.loc[name].tolist()[:n]]
            return [v for v in vals if v is not None]
    return []


def get_company_data(ticker: str) -> dict:
    t = yf.Ticker(ticker)
    info = t.info or {}
    cf, fin, bs = t.cashflow, t.financials, t.balance_sheet

    ocf = _series(cf, ["Operating Cash Flow", "Total Cash From Operating Activities"])
    capex = _series(cf, ["Capital Expenditure", "Capital Expenditures"])
    fcf = _series(cf, ["Free Cash Flow"])
    if not fcf and ocf and capex:
        fcf = [o - abs(c) for o, c in zip(ocf, capex)]

    revenue = _series(fin, ["Total Revenue", "Operating Revenue"])
    ebitda = _series(fin, ["EBITDA", "Normalized EBITDA"])

    debt = _series(bs, ["Total Debt"], 1)
    cash = _series(bs, [
        "Cash Cash Equivalents And Short Term Investments",
        "Cash And Cash Equivalents",
    ], 1)
    total_debt = debt[0] if debt else som_tal(info.get("totalDebt"))
    total_cash = cash[0] if cash else som_tal(info.get("totalCash"))
    net_debt = None
    if total_debt is not None and total_cash is not None:
        net_debt = total_debt - total_cash

    rev_cagr = None
    if len(revenue) >= 2 and revenue[-1] > 0 and revenue[0] > 0:
        rev_cagr = (revenue[0] / revenue[-1]) ** (1 / (len(revenue) - 1)) - 1

    price_ccy, fin_ccy = info.get("currency"), info.get("financialCurrency")
    warnings = []
    if price_ccy and fin_ccy and price_ccy != fin_ccy:
        warnings.append(
            f"Valutamismatch: kurs i {price_ccy}, regnskab i {fin_ccy}. "
            "Værdi pr. aktie kan ikke sammenlignes direkte med kursen uden omregning."
        )
    if net_debt is None:
        warnings.append("Nettogæld kunne ikke beregnes - antog ikke noget.")

    return {
        "ticker": ticker,
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "price": som_tal(info.get("currentPrice") or info.get("regularMarketPrice")),
        "price_currency": price_ccy,
        "financial_currency": fin_ccy,
        "market_cap": som_tal(info.get("marketCap")),
        "shares_outstanding": som_tal(info.get("sharesOutstanding")),
        # alle aktieklasser (det antal markedsværdien bygger på); sharesOutstanding er ofte kun én klasse
        "implied_shares": som_tal(info.get("impliedSharesOutstanding")),
        "beta": som_tal(info.get("beta")),
        "trailing_eps": som_tal(info.get("trailingEps")),
        "trailing_pe": som_tal(info.get("trailingPE")),
        "ev_to_ebitda": som_tal(info.get("enterpriseToEbitda")),
        "price_to_book": som_tal(info.get("priceToBook")),
        "total_debt": total_debt,
        "total_cash": total_cash,
        "net_debt": net_debt,
        "latest_ebitda": ebitda[0] if ebitda else None,
        "fcf_history_newest_first": fcf,
        "revenue_cagr": rev_cagr,
        "warnings": warnings,
    }


def get_peer_multiples(tickers: list[str]) -> dict:
    rows = []
    for tk in tickers:
        try:
            info = yf.Ticker(tk).info or {}
        except Exception as e:  # netværksfejl for enkelt peer må ikke vælte alt
            rows.append({"ticker": tk, "error": str(e)})
            continue
        rows.append({
            "ticker": tk,
            "name": info.get("shortName"),
            "trailing_pe": som_tal(info.get("trailingPE")),
            "ev_to_ebitda": som_tal(info.get("enterpriseToEbitda")),
            "price_to_book": som_tal(info.get("priceToBook")),
        })

    def med(key):
        vals = [r[key] for r in rows if r.get(key) and r[key] > 0]
        return statistics.median(vals) if vals else None

    return {
        "peers": rows,
        "median_trailing_pe": med("trailing_pe"),
        "median_ev_to_ebitda": med("ev_to_ebitda"),
        "median_price_to_book": med("price_to_book"),
        "peers_used": len([r for r in rows if "error" not in r]),
    }
