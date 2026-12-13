"""Den simple model: FCF-DCF med faste regler. Reserve, hvis den dybe model ikke kan køre.

Bruger kun data.py (yfinance) og valuation.py. Antagelserne vælges af faste regler,
og rapporten skrives ud fra en skabelon.

Brug:
    python3 analyse.py AAPL --peers MSFT,GOOGL,AMZN
    python3 analyse.py NOVO-B.CO --peers LLY,PFE,AZN.L --out novo.md
    python3 analyse.py VWS.CO --peers SIEGY --rf 0.025 --tax 0.22
"""
from __future__ import annotations

import argparse
from datetime import date

import data
import valuation
from tal import big, clamp, num, pct


def analyze(ticker: str, peers: list[str], rf: float, erp: float, kd: float, tax: float) -> str:
    c = data.get_company_data(ticker)
    if c["price"] is None and c["market_cap"] is None:
        raise ValueError("Yahoo har hverken kurs eller markedsværdi for tickeren")
    notes = list(c["warnings"])
    ccy_mismatch = bool(
        c["price_currency"] and c["financial_currency"]
        and c["price_currency"] != c["financial_currency"]
    )

    # ---- nøgletal der skal bruges ----
    price = c["price"]
    shares = c["shares_outstanding"] or (
        c["market_cap"] / price if c["market_cap"] and price else None
    )
    net_debt = c["net_debt"]
    fcf_hist = c["fcf_history_newest_first"][:3]
    fcf0 = sum(fcf_hist) / len(fcf_hist) if fcf_hist else None

    # ---- antagelser ----
    beta = c["beta"] if c["beta"] else 1.0
    if not c["beta"]:
        notes.append("Beta mangler - brugte 1,0.")
    cagr = c["revenue_cagr"]
    base_growth = clamp(cagr, 0.0, 0.12) if cagr is not None else 0.03
    if cagr is None:
        notes.append("Historisk omsætningsvækst mangler - brugte 3 % som startvækst.")

    wacc_info = None
    if c["market_cap"]:
        wacc_info = valuation.estimate_wacc(
            beta, rf, erp, kd, tax, c["market_cap"], c["total_debt"] or 0.0
        )
    wacc = clamp(wacc_info["wacc"], 0.06, 0.14) if wacc_info else 0.09
    if not wacc_info:
        notes.append("Markedsværdi mangler - brugte WACC på 9 %.")
    g_term = 0.02

    out = []
    out.append(f"# Værdiansættelse: {c['name'] or ticker} ({ticker})")
    out.append(f"*Dato: {date.today().isoformat()} · Modelbaseret illustration, ikke investeringsrådgivning.*\n")

    # ---- overblik ----
    out.append("## Overblik")
    out.append(f"- Branche: {c['sector'] or 'n/a'} / {c['industry'] or 'n/a'}")
    out.append(f"- Kurs: {num(price)} {c['price_currency'] or ''} · Markedsværdi: {big(c['market_cap'])}")
    out.append(f"- P/E: {num(c['trailing_pe'], 1)} · EV/EBITDA: {num(c['ev_to_ebitda'], 1)} · P/B: {num(c['price_to_book'], 1)}")
    out.append(f"- Omsætningsvækst (CAGR): {pct(cagr)} · Nettogæld: {big(net_debt)} {c['financial_currency'] or ''}")
    out.append(f"- Fri pengestrøm (seneste år, nyeste først): {', '.join(big(x) for x in c['fcf_history_newest_first']) or 'n/a'}\n")

    # ---- antagelser ----
    out.append("## Antagelser")
    out.append(f"- Risikofri rente {pct(rf)}, markedsrisikopræmie {pct(erp)}, beta {num(beta)}, gældsrente {pct(kd)}, skat {pct(tax)}")
    out.append(f"- **WACC: {pct(wacc)}** (afgrænset til 6-14 %)")
    out.append(f"- Startvækst i FCF: {pct(base_growth)} (omsætningsvækst afgrænset til 0-12 %), terminalvækst: {pct(g_term)}")
    out.append(f"- Udgangspunkt for FCF: gennemsnit af op til 3 år = {big(fcf0)}\n")

    # ---- DCF + scenarier + følsomhed ----
    dcf_price = None
    scen_price = None
    scen_vals: dict = {}
    terminal_share = None
    pe_price = ev_price = None
    pm = None
    out.append("## DCF og scenarier")
    dcf_ok = all(x is not None for x in (fcf0, net_debt, shares)) and fcf0 > 0
    if not dcf_ok:
        why = []
        if fcf0 is None or fcf0 <= 0:
            why.append("fri pengestrøm er negativ eller mangler")
        if net_debt is None:
            why.append("nettogæld mangler")
        if not shares:
            why.append("antal aktier mangler")
        out.append(f"DCF er sprunget over: {', '.join(why)}. Se multipler nedenfor.\n")
    else:
        d = valuation.dcf_value(fcf0, base_growth, g_term, wacc, net_debt, shares)
        dcf_price = d["value_per_share"]
        terminal_share = d["terminal_share_of_ev"]
        out.append(f"- **Basis-DCF: {num(dcf_price)} pr. aktie** ({pct(d['terminal_share_of_ev'])} af værdien ligger i terminalværdien)")
        scenarios = [
            {"name": "Bear", "probability": 0.25, "growth_start": base_growth * 0.4,
             "growth_terminal": 0.01, "wacc": wacc + 0.01},
            {"name": "Base", "probability": 0.50, "growth_start": base_growth,
             "growth_terminal": g_term, "wacc": wacc},
            {"name": "Bull", "probability": 0.25, "growth_start": clamp(base_growth * 1.5, 0.0, 0.15),
             "growth_terminal": 0.025, "wacc": max(wacc - 0.005, 0.05)},
        ]
        s = valuation.scenario_value(scenarios, fcf0, net_debt, shares)
        scen_price = s["probability_weighted_value"]
        scen_vals = {r["name"]: r["value_per_share"] for r in s["scenarios"]}
        out.append("\n| Scenarie | Sandsynlighed | Værdi pr. aktie |\n|---|---|---|")
        for r in s["scenarios"]:
            out.append(f"| {r['name']} | {pct(r['probability'])} | {num(r['value_per_share'])} |")
        out.append(f"\n**Sandsynlighedsvægtet værdi: {num(scen_price)}**\n")

        # følsomhedstabel
        out.append("### Følsomhed (værdi pr. aktie)")
        gs = [g_term - 0.005, g_term, g_term + 0.005]
        ws = [wacc - 0.01, wacc, wacc + 0.01]
        out.append("| WACC \\ Terminalvækst | " + " | ".join(pct(g) for g in gs) + " |")
        out.append("|---|" + "---|" * len(gs))
        for w in ws:
            row = []
            for g in gs:
                try:
                    row.append(num(valuation.dcf_value(fcf0, base_growth, g, w, net_debt, shares)["value_per_share"]))
                except ValueError:
                    row.append("n/a")
            out.append(f"| {pct(w)} | " + " | ".join(row) + " |")
        out.append("")

    # ---- multipler ----
    mult_price = None
    out.append("## Multipler (peers)")
    if not peers:
        out.append("Ingen peers angivet (brug `--peers`), så multipler er sprunget over.\n")
    else:
        pm = data.get_peer_multiples(peers)
        out.append(f"Peers: {', '.join(peers)} · medianer: P/E {num(pm['median_trailing_pe'], 1)}, "
                   f"EV/EBITDA {num(pm['median_ev_to_ebitda'], 1)} ({pm['peers_used']} af {len(peers)} peers med data)")
        try:
            m = valuation.multiples_value(
                c["trailing_eps"], c["latest_ebitda"], net_debt or 0.0, shares or 1.0,
                pm["median_trailing_pe"], pm["median_ev_to_ebitda"],
            )
            mult_price = m["average_implied_price"]
            pe_price = m.get("pe_implied_price")
            ev_price = m.get("ev_ebitda_implied_price")
            if "pe_implied_price" in m:
                out.append(f"- Værdi ud fra P/E: {num(m['pe_implied_price'])}")
            if "ev_ebitda_implied_price" in m:
                out.append(f"- Værdi ud fra EV/EBITDA: {num(m['ev_ebitda_implied_price'])}")
            out.append(f"- **Gennemsnit: {num(mult_price)}**\n")
        except ValueError as e:
            out.append(f"Multipler kunne ikke beregnes: {e}\n")

    # ---- samlet vurdering ----
    out.append("## Samlet vurdering")
    estimates = [x for x in (scen_price, mult_price) if x is not None]
    if not estimates:
        out.append("Ingen metode kunne beregnes med de tilgængelige data.\n")
    else:
        lo, hi = min(estimates), max(estimates)
        mid = sum(estimates) / len(estimates)
        ccy = c["financial_currency"] or ""
        out.append(f"- Værdi pr. aktie: **{num(mid)} {ccy}** (interval {num(lo)} - {num(hi)})")
        if ccy_mismatch or not price:
            out.append(f"- Kurs ({c['price_currency']}) og regnskab ({ccy}) er i forskellig valuta, "
                       "så der laves ingen direkte sammenligning med kursen.")
        else:
            up = mid / price - 1
            label = ("under modellens værdi" if up > 0.15
                     else "over modellens værdi" if up < -0.15
                     else "tæt på modellens værdi")
            out.append(f"- Kurs: {num(price)} {ccy} → potentiale {pct(up)}. Kursen ligger **{label}**.")
        out.append("")

    out.append("## Datakvalitet og forbehold")
    for n in notes:
        out.append(f"- {n}")
    out.append("- Data kommer fra Yahoo Finance (uofficiel, kan være mangelfuld eller forsinket).")
    out.append("- FCF er driftens pengestrøm minus investeringer og er ikke en ren FCFF.")
    out.append("- Antagelserne er faste regler og ikke en individuel vurdering af selskabet. "
               "Tjek især vækst, WACC og peers manuelt, før du bruger tallene.")
    out.append("- Banker, forsikring og selskaber med negativ FCF egner sig dårligt til denne model.")
    # Tal til Excel-oversigten (oversigt.py). Ændrer ikke rapportteksten.
    analyze.last = {
        "ticker": ticker,
        "navn": c["name"],
        "sektor": c["sector"],
        "branche": c["industry"],
        "dato": date.today().isoformat(),
        "kurs": price,
        "kurs_valuta": c["price_currency"],
        "regnskab_valuta": c["financial_currency"],
        "markedsvaerdi": c["market_cap"],
        "pe": c["trailing_pe"],
        "ev_ebitda": c["ev_to_ebitda"],
        "cagr": cagr,
        "wacc": wacc,
        "startvaekst": base_growth,
        "terminal_andel": terminal_share,
        "bear": scen_vals.get("Bear"),
        "base": scen_vals.get("Base"),
        "bull": scen_vals.get("Bull"),
        "dcf": dcf_price,
        "scen_vaegtet": scen_price,
        "mult": mult_price,
        "mult_pe": pe_price,
        "mult_ev": ev_price,
        "peers": list(peers),
        "peers_brugt": pm["peers_used"] if pm else 0,
        "noter": notes,
    }
    return "\n".join(out)


def main() -> None:
    p = argparse.ArgumentParser(description="Gratis aktieværdiansættelse uden AI/API-nøgle")
    p.add_argument("ticker", help="fx NOVO-B.CO eller AAPL")
    p.add_argument("--peers", default="", help="kommasepareret liste af peer-tickers")
    p.add_argument("--rf", type=float, default=0.03, help="risikofri rente (default 0.03)")
    p.add_argument("--erp", type=float, default=0.05, help="markedsrisikopræmie (default 0.05)")
    p.add_argument("--kd", type=float, default=0.045, help="gældsrente før skat (default 0.045)")
    p.add_argument("--tax", type=float, default=0.22, help="skattesats (default 0.22)")
    p.add_argument("--out", default="", help="gem rapport som markdown-fil")
    a = p.parse_args()

    peers = [x.strip() for x in a.peers.split(",") if x.strip()]
    report = analyze(a.ticker, peers, a.rf, a.erp, a.kd, a.tax)
    print(report)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
