"""Bankmodel (residualindkomst). Bruges i stedet for FCFF-DCF, når antagelsesfilen har "model": "bank".

Idé: en banks råvare er gæld og renter, så frie pengestrømme giver ikke mening. I stedet:
  værdi pr. aktie = bogført egenkapital pr. aktie + nutidsværdi af (ROE - egenkapitalomkostning) x egenkapital.
Banken er altså værd mere end bogført værdi, hvis den tjener mere end investorernes krav.
Egenkapitalen vokser med det, der tilbageholdes (1 - udlodning), hvor udlodning = udbytte + aktietilbagekøb.
Modellen leverer samme resultat-ordbog som dyb.py, så Excel-oversigten virker uændret.
"""
from __future__ import annotations

import statistics
from datetime import date

import yfinance as yf

import data
from tal import num, pct
from dyb import _kort_fortalt, load_overrides

DEFAULT_RF = 0.03


def _ri(bv0, roe_path, payout, ke, g_term, roe_term):
    """Residualindkomst-værdi pr. aktie. Returnerer (værdi, terminalandel, [(år, roe, egenkapital_start, ri, nv)])."""
    bv, pv, rows = bv0, 0.0, []
    for t, roe in enumerate(roe_path, 1):
        ri = (roe - ke) * bv
        nv = ri / (1 + ke) ** t
        rows.append((t, roe, bv, ri, nv))
        pv += nv
        bv = bv + roe * bv * (1 - payout)
    n = len(roe_path)
    tv = (roe_term - ke) * bv / (ke - g_term) if ke > g_term else 0.0
    tv_pv = tv / (1 + ke) ** n
    value = bv0 + pv + tv_pv
    return value, (tv_pv / value if value > 0 else None), rows


def _peer_info(peers):
    pb, pe = [], []
    for p in peers:
        try:
            i = yf.Ticker(p).info or {}
        except Exception:
            continue
        b, e = i.get("priceToBook"), i.get("trailingPE")
        if b and 0 < b < 10:
            pb.append(float(b))
        if e and 0 < e < 60:
            pe.append(float(e))
    return (statistics.median(pb) if len(pb) >= 2 else None,
            statistics.median(pe) if len(pe) >= 2 else None, len(pb))


def analyze_bank(ticker: str, peers: list, rf_override=None, erp: float = 0.05) -> str:
    ticker = ticker.upper()
    c = data.get_company_data(ticker)
    ov = load_overrides(ticker)
    info = yf.Ticker(ticker).info or {}
    notes = list(c["warnings"])
    price, ccy = c["price"], c["price_currency"]

    bvps = ov.get("bvps") or info.get("bookValue")
    if not bvps:
        raise ValueError("Bogført egenkapital pr. aktie mangler (Yahoo). Angiv 'bvps' i antagelsesfilen.")
    bv_kilde = "research-filen" if ov.get("bvps") else "Yahoo, seneste kvartal"
    roe_nu = info.get("returnOnEquity")
    eps = c["trailing_eps"]

    rf = ov.get("rf", rf_override if rf_override is not None else DEFAULT_RF)
    beta = ov.get("beta") or c["beta"] or 1.0
    beta = min(1.6, max(0.5, beta))
    erp = ov.get("erp", erp)
    ke = ov.get("ke") or (rf + beta * erp)
    g_term = ov.get("g_term", 0.02)
    payout = ov.get("udlodning", 0.8)
    roe_term = ov.get("roe_term", 0.09)
    path = ov.get("roe_forloeb")
    mekanisk = not path
    if mekanisk:
        start = roe_nu if roe_nu and 0 < roe_nu < 0.3 else 0.09
        path = [start + (roe_term - start) * min(1, t / 5) for t in range(10)]
        notes.append("Ingen research: ROE-forløbet er mekanisk (seneste ROE falder jævnt mod langsigtet niveau).")
    bear = {**ov.get("bear", {})}
    bull = {**ov.get("bull", {})}
    sc = {
        "Bear": (bear.get("roe_forloeb", [r - 0.025 for r in path]), bear.get("roe_term", roe_term - 0.02), 0.25),
        "Base": (path, roe_term, 0.50),
        "Bull": (bull.get("roe_forloeb", [r + 0.015 for r in path]), bull.get("roe_term", roe_term + 0.015), 0.25),
    }
    res = {k: _ri(bvps, p, payout, ke, g_term, rt) for k, (p, rt, _w) in sc.items()}
    vaegtet = sum(res[k][0] * sc[k][2] for k in sc)
    base_v, tshare, rows = res["Base"]

    peers = ov.get("peers") or peers
    pb_med, pe_med, n_pb = _peer_info(peers) if peers else (None, None, 0)
    mult_pb = pb_med * bvps if pb_med else None
    mult_pe = pe_med * eps if (pe_med and eps and eps > 0) else None
    mults = [x for x in (mult_pb, mult_pe) if x]
    mult = sum(mults) / len(mults) if mults else None

    # omvendt: hvilken langsigtet ROE kræver kursen?
    implied = None
    if price:
        lo, hi = ke - 0.02, 0.30
        for _ in range(60):
            mid = (lo + hi) / 2
            v = _ri(bvps, [mid] * 10, payout, ke, g_term, mid)[0]
            lo, hi = (mid, hi) if v < price else (lo, mid)
        implied = (lo + hi) / 2

    o = []
    o.append(f"# Bankværdiansættelse: {c['name']} ({ticker})")
    o.append(f"*{date.today().isoformat()} - residualindkomstmodel (ikke FCFF-DCF, som ikke passer til banker)*\n")
    o.append("@@KORT@@")
    o.append("## Nøgletal")
    o.append(f"- Kurs: {num(price)} {ccy} | Bogført egenkapital pr. aktie: {num(bvps)} ({bv_kilde}) | "
             f"Kurs/bogført: {num(price / bvps) if price else 'n/a'}")
    o.append(f"- Seneste ROE (Yahoo): {pct(roe_nu)} | Indtjening pr. aktie (12 mdr.): {num(eps)} | P/E: {num(c['trailing_pe'], 1)}")
    o.append(f"- Egenkapitalomkostning: **{pct(ke)}** = rente {pct(rf)} + beta {num(beta)} x risikopræmie {pct(erp)}")
    o.append(f"- Udlodning (udbytte + tilbagekøb): {pct(payout)} af overskuddet | langsigtet vækst {pct(g_term)} | langsigtet ROE {pct(roe_term)}\n")
    o.append("## Værdi pr. aktie (" + str(ccy) + ")")
    for k in ("Bear", "Base", "Bull"):
        o.append(f"- {k} ({int(sc[k][2] * 100)} %): **{num(res[k][0])}**  (ROE år 1: {pct(sc[k][0][0])}, år 10: {pct(sc[k][0][-1])})")
    o.append(f"- Sandsynlighedsvægtet: **{num(vaegtet)}**")
    if price:
        o.append(f"- Kurs {num(price)} -> potentiale {pct(vaegtet / price - 1)}")
        o.append(f"- Omvendt model: kursen kræver en vedvarende ROE på ca. **{pct(implied)}** (mod research-forløbet {pct(path[0])} -> {pct(roe_term)})")
    if tshare is not None:
        o.append(f"- Slutværdien udgør {pct(tshare)} af Base-værdien.")
    o.append("\n## Base: år for år (pr. aktie)")
    o.append("| År | ROE | Egenkapital start | Residualindkomst | Nutidsværdi |")
    o.append("|---|---|---|---|---|")
    for t, roe, bv, ri, nv in rows:
        o.append(f"| {t} | {pct(roe)} | {num(bv, 1)} | {num(ri, 1)} | {num(nv, 1)} |")
    o.append("\n## Følsomhed: Base-værdi ved ændret egenkapitalomkostning og langsigtet ROE")
    kes = [ke - 0.01, ke, ke + 0.01]
    rts = [roe_term - 0.02, roe_term, roe_term + 0.02]
    o.append("| ROE langsigtet \\ ke | " + " | ".join(pct(x) for x in kes) + " |")
    o.append("|---|---|---|---|")
    for rt in rts:
        o.append(f"| {pct(rt)} | " + " | ".join(num(_ri(bvps, path, payout, k, g_term, rt)[0], 0) for k in kes) + " |")
    o.append("\n## Multipler")
    if mults:
        o.append(f"- Peers ({', '.join(peers)}): median kurs/bogført {num(pb_med)} -> {num(mult_pb)}; "
                 f"median P/E {num(pe_med, 1)} -> {num(mult_pe)}")
        o.append(f"- Gennemsnit af multipler: **{num(mult)}**")
    else:
        o.append("- Ingen brugbare peers (angiv fx \"peers\": [\"DANSKE.CO\",\"RILBA.CO\"] i antagelsesfilen).")
    est = [x for x in (vaegtet, mult) if x]
    uenig = len(est) == 2 and max(est) / min(est) > 1.6
    if uenig:
        u = f"Metoderne er uenige: residualindkomst {num(vaegtet)} mod multipler {num(mult)}. Vurder hver for sig."
        o.append(f"- **ADVARSEL: {u}**")
        notes.append(u)
    kort = _kort_fortalt(sum(est) / len(est) if est else None, price, ccy, vaegtet, mult,
                         res["Bear"][0], res["Bull"][0], uenig, None,
                         metode_tekst=("en residualindkomstmodel på {v} (bankens egenkapital plus det overskud ud "
                                       "over afkastkravet, banken ventes at tjene)"),
                         scenarie_navn="værdien")
    i = o.index("@@KORT@@")
    o[i:i + 1] = kort
    if ov.get("vaekst_analyse"):
        o.append("\n## Indtjeningsanalyse: alle kilder side om side")
        for r in ov["vaekst_analyse"]:
            o.append(f"- **{r.get('kilde')}** [{r.get('type')}]: {r.get('kommentar')}")
        if ov.get("vaekst_konklusion"):
            o.append(f"\n**Min samlede vurdering:** {ov['vaekst_konklusion']}")
    if ov.get("begrundelse"):
        o.append("\n## Research-begrundelse (FAKTA / SKØN / BEMÆRK)")
        o += [f"- {b}" for b in ov["begrundelse"]]
    if ov.get("kilder"):
        o.append("\n## Kilder")
        o += [f"- {k}" for k in ov["kilder"]]
    o.append("\n## Forbehold")
    o.append("- Bogført egenkapital pr. aktie fra Yahoo kan afvige (AT1-kapital, tilbagekøb). Tjek mod bankens seneste regnskab.")
    o.append("- Modellen ser ikke kreditrisiko, regulering eller renteudvikling direkte; de ligger i ROE-forløbet, som er et skøn.")
    o.append("- Ikke investeringsrådgivning.")

    analyze_bank.last = {
        "ticker": ticker, "navn": c["name"], "sektor": c["sector"], "branche": c["industry"],
        "dato": date.today().isoformat(), "kurs": price, "kurs_valuta": ccy, "regnskab_valuta": ccy,
        "markedsvaerdi": c["market_cap"], "pe": c["trailing_pe"], "ev_ebitda": None, "cagr": None,
        "wacc": ke, "startvaekst": None, "terminal_andel": tshare,
        "bear": res["Bear"][0], "base": base_v, "bull": res["Bull"][0],
        "dcf": base_v, "scen_vaegtet": vaegtet, "mult": mult, "mult_pe": mult_pe, "mult_ev": mult_pb,
        "peers": list(peers), "peers_brugt": n_pb, "noter": notes,
        "model": "Bank + research" if not mekanisk else "Bank",
        "kursmaal": (info.get("targetMeanPrice")), "implied_vaekst": implied,
        "vaekst_konklusion": ov.get("vaekst_konklusion"),
    }
    return "\n".join(o)
