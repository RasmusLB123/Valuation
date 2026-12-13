"""Dyb værdiansættelse: FCFF-DCF bygget på omsætning, driftsmargin og geninvestering.

I stedet for at gætte en vækstrate og en WACC henter modellen regnskaber (yfinance og
evt. SEC EDGAR), analytikernes forventninger, selskabets egen beta og gældsrente, og
udleder antagelserne derfra. Hver antagelse forklares i rapporten.

Research-antagelser: lægger du en fil 'antagelser/TICKER.json' i mappen, overstyrer den
de beregnede antagelser (og begrundelsen vises i rapporten). Se antagelser/_EKSEMPEL.json.

Brug (normalt via vaerdi.py):
    python3 dyb.py MU --peers NVDA,AVGO,AMD
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
from dataclasses import asdict
from datetime import date

import data
import datakontrol
import fundamentals
import valuation
from tal import big, clamp, num, pct

PROJEKTMAPPE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # en mappe over kode/
N = 10
PROB = {"Bear": 0.25, "Base": 0.50, "Bull": 0.25}
OVERRIDE_KEYS = {"g1": "g1", "g2": "g2", "g_term": "g_term", "margin_mal": "m_target",
                 "margin_aar": "m_years", "wacc": "wacc", "s2c": "s2c",
                 "roic_term": "roic_term", "skat": "tax",
                 "g_forloeb": "g_path", "margin_forloeb": "m_path"}
ALLE_NOEGLER = set(OVERRIDE_KEYS) | {"beta", "rf", "erp", "kd", "begrundelse", "kilder", "bear", "bull",
                                     "rev0", "margin_nu", "basis_regnskab", "valutakurs", "aktier", "rf_us",
                                     "vaekst_analyse", "vaekst_konklusion", "peers"}


# --------------------------------------------------------------------------- matematik
def growth_path(g1: float, g2: float, g_term: float, n: int = N, g_path=None) -> list[float]:
    """År 1 = g1, år 2 = g2, derefter lineær aftrapning til g_term i år n.
    Med g_path (liste af årlige vækstrater) bruges den, og resten aftrappes lineært til g_term i år n."""
    if g_path:
        out = list(g_path[:n])
        k = len(out)
        for t in range(k + 1, n + 1):
            out.append(out[-1] + (g_term - out[-1]) * (t - k) / (n - k))
        return out
    out = []
    for t in range(1, n + 1):
        if t == 1:
            out.append(g1)
        elif t == 2:
            out.append(g2)
        else:
            out.append(g2 + (g_term - g2) * (t - 2) / (n - 2))
    return out


def project(rev0, growth, m0, m_target, m_years, tax, s2c, m_path=None):
    rows, prev = [], rev0
    for t, g in enumerate(growth, start=1):
        rev = prev * (1 + g)
        w = min(t / m_years, 1.0) if m_years > 0 else 1.0
        margin = m0 + (m_target - m0) * w
        if m_path:
            margin = m_path[t - 1] if t <= len(m_path) else m_path[-1]
        ebit = rev * margin
        nopat = ebit * (1 - tax) if ebit > 0 else ebit
        reinv = max((rev - prev) / s2c, 0.0)  # faldende omsætning frigiver ikke kapital
        rows.append({"t": t, "rev": rev, "g": g, "margin": margin, "ebit": ebit,
                     "nopat": nopat, "reinv": reinv, "fcff": nopat - reinv})
        prev = rev
    return rows


MIDTAAR = 0.5  # pengestrømmene kommer i løbet af året, i gennemsnit midt i det (midtårskonvention)


def dcf_fcff(p: dict, net_debt: float, shares: float) -> dict:
    """Værdi pr. aktie for et sæt parametre p (se build_params).

    Midtårskonvention: årets pengestrøm diskonteres t - 0,5 år, og terminalværdien (værdien af
    pengestrømmene fra år 11 og frem, som også kommer løbende) n - 0,5 år. Det svarer til at gange
    hele virksomhedsværdien med (1 + WACC)^0,5.
    """
    if p["wacc"] <= p["g_term"]:
        raise ValueError("WACC skal være større end terminalvæksten")
    if shares <= 0:
        raise ValueError("antal aktier skal være positivt")
    rows = project(p["rev0"], growth_path(p["g1"], p["g2"], p["g_term"], g_path=p.get("g_path")),
                   p["m0"], p["m_target"], p["m_years"], p["tax"], p["s2c"], p.get("m_path"))
    pv = sum(r["fcff"] / (1 + p["wacc"]) ** (r["t"] - MIDTAAR) for r in rows)
    last = rows[-1]
    nopat_next = last["nopat"] * (1 + p["g_term"])
    reinv_rate = p["g_term"] / p["roic_term"] if p["roic_term"] > 0 else 0.0
    tv = nopat_next * (1 - reinv_rate) / (p["wacc"] - p["g_term"])
    pv_tv = tv / (1 + p["wacc"]) ** (len(rows) - MIDTAAR)
    ev = pv + pv_tv
    eq = ev - net_debt
    return {"rows": rows, "ev": ev, "equity": eq, "per_share": eq / shares,
            "terminal_share": pv_tv / ev if ev else None}


def implied_growth(p: dict, net_debt: float, shares: float, price: float):
    """Flad startvækst (år 1 og 2), der får basismodellen til at ramme kursen. None hvis umuligt."""
    def v(g):
        q = dict(p)
        q.pop("g_path", None)
        q["g1"] = q["g2"] = g
        return dcf_fcff(q, net_debt, shares)["per_share"]
    lo, hi = -0.10, 0.80
    try:
        if v(lo) > price or v(hi) < price:
            return None
        for _ in range(60):
            mid = (lo + hi) / 2
            if v(mid) < price:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    except ValueError:
        return None


def hist_cagr(rev_hist: list[float], max_intervals: int = 5, datoer: list[str] | None = None):
    """Årlig vækst over op til 5 intervaller (nyeste først). Med datoer tælles manglende år med."""
    k = min(max_intervals, len(rev_hist) - 1)
    if k < 2 or rev_hist[0] <= 0 or rev_hist[k] <= 0:
        return None
    aar = k
    if datoer and len(datoer) > k:
        try:
            dage = (date.fromisoformat(datoer[0][:10]) - date.fromisoformat(datoer[k][:10])).days
            aar = max(k, round(dage / 365.25))
        except ValueError:
            pass
    return (rev_hist[0] / rev_hist[k]) ** (1 / aar) - 1


# --------------------------------------------------------------------------- antagelser
def load_overrides(ticker: str) -> dict:
    sti = os.path.join(PROJEKTMAPPE, "antagelser", f"{ticker.upper()}.json")
    if not os.path.exists(sti):
        return {}
    with open(sti, encoding="utf-8") as f:
        ov = json.load(f)

    def rens(d):
        # felter der starter med _ og felter sat til null tæller ikke som angivet
        return {k: (rens(v) if isinstance(v, dict) else v) for k, v in d.items()
                if not k.startswith("_") and v is not None}
    return rens(ov)


def build_params(F: dict, ov: dict, erp_default: float):
    """Udleder alle antagelser. Returnerer (params, info) hvor info forklarer hver enkelt."""
    notes = []
    rev0, ebit0 = F["rev0"], F["ebit0"]
    margins = F["margins"]
    ttm, ebit_ttm = F.get("rev_ttm"), F.get("ebit_ttm")
    rev0_kilde = "yahoo"
    if "rev0" in ov:
        rev0, rev0_kilde = float(ov["rev0"]), "research"
        ebit0 = None
        notes.append(f"Startomsætning ({big(rev0)}) er angivet i research-filen"
                     + (f" ({ov['basis_regnskab']})." if ov.get("basis_regnskab") else "."))
    else:
        ya = F["est"].get("0y", {}).get("year_ago")
        if ya and rev0 and rev0 < ya * 0.8:
            # årsregnskabet er forældet: start fra analytikernes basisår (forklares i datakontrollen)
            rev0, rev0_kilde = ya, "konsensus"
            if ttm and abs(ttm / ya - 1) < 0.10 and ebit_ttm is not None:
                ebit0 = ebit_ttm
                notes.append("Nuværende margin er beregnet ud fra de seneste 4 kvartaler.")
            else:
                ebit0 = rev0 * margins[0] if margins else None
                notes.append("Nuværende margin er den seneste årsmargin fra regnskabet og kan være forældet.")
    m0 = ebit0 / rev0 if ebit0 is not None else (margins[0] if margins else None)
    if "margin_nu" in ov:
        m0 = float(ov["margin_nu"])
        ebit0 = rev0 * m0
    if m0 is None:
        raise ValueError("Driftsresultat (EBIT) mangler - DCF kan ikke bygges")
    tax = ov.get("skat", F["tax"])
    nopat0 = ebit0 * (1 - tax) if ebit0 and ebit0 > 0 else ebit0

    ic = F["invested_capital"]
    roic = clamp(nopat0 / ic, 0.0, 0.5) if ic and ic > 0 and nopat0 else None
    if ic and ic > 0:
        s2c = clamp(rev0 / ic, 0.3, 5.0)
        s2c_kilde = f"omsætning / investeret kapital ({big(ic)})"
    else:
        s2c, s2c_kilde = 1.5, "standard (investeret kapital kunne ikke beregnes)"
        notes.append("Investeret kapital mangler - brugte 1,5 kr. omsætning pr. investeret krone.")

    # ---- vækst ----
    cons0 = F["est"].get("0y", {}).get("growth")
    cons1 = F["est"].get("+1y", {}).get("growth")
    g_hist = hist_cagr(F["rev_hist"], datoer=F.get("rev_aar"))
    rr = None
    if F["capex0"] is not None and F["da0"] is not None and nopat0 and nopat0 > 0:
        rr = clamp((abs(F["capex0"]) - F["da0"]) / nopat0, 0.0, 0.9)
    g_fund = roic * rr if roic is not None and rr is not None else None
    parts = [(g_hist, 0.75), (g_fund, 0.25)]
    avail = [(g, w) for g, w in parts if g is not None]
    if avail:
        other = sum(g * w for g, w in avail) / sum(w for _, w in avail)
    else:
        other = 0.03
        notes.append("Ingen historisk vækst at bygge på - brugte 3 %.")
    if cons0 is not None:
        c1 = cons1 if cons1 is not None else cons0
        g1 = 0.75 * cons0 + 0.25 * other
        g2 = 0.75 * c1 + 0.25 * other
        vaekst_kilde = "75 % analytikerkonsensus (omsætning) + 25 % historik/fundamental"
    else:
        g1 = g2 = other
        vaekst_kilde = "75 % historisk CAGR + 25 % fundamental vækst (ingen analytikerestimater fundet)"
    if cons0 is not None:
        g1, g2 = clamp(g1, -0.10, 0.90), clamp(g2, -0.10, 0.90)
        if max(g1, g2) > 0.35:
            notes.append("Høj vækst: modellen følger analytikerkonsensus over 35 %. Tjek at det er rimeligt.")
    else:
        g1, g2 = clamp(g1, -0.05, 0.35), clamp(g2, -0.05, 0.35)

    # ---- margin ----
    mh = statistics.mean(margins[:10]) if len(margins) >= 3 else m0
    if len(margins) < 3:
        notes.append("Under 3 års marginhistorik - målmargin sat lig nuværende margin.")
    m_target = 0.5 * m0 + 0.5 * mh

    # ---- WACC ----
    beta = ov.get("beta", F["beta"])
    rf = ov.get("rf", F["rf"])
    erp = ov.get("erp", erp_default)
    ke = rf + beta * erp
    kd = ov.get("kd")
    if kd is None:
        kd = clamp(F["kd"], rf + 0.01, rf + 0.06) if F["kd"] else rf + 0.02
    E = F["mcap"] or (F["price"] * F["shares"] if F["price"] and F["shares"] else None)
    D = F["debt"] or 0.0
    if E:
        wacc = E / (E + D) * ke + D / (E + D) * kd * (1 - tax)
    else:
        wacc = ke
        notes.append("Markedsværdi mangler - brugte egenkapitalomkostningen som WACC.")
    wacc = clamp(wacc, 0.06, 0.13)
    g_term = min(0.025, rf)
    roic_term = clamp(wacc + 0.25 * (roic - wacc), wacc, 0.15) if roic is not None else wacc

    p = {"rev0": rev0, "m0": m0, "m_target": m_target, "m_years": 5, "tax": tax, "s2c": s2c,
         "wacc": wacc, "g_term": g_term, "g1": g1, "g2": g2, "roic_term": roic_term}
    for k, dest in OVERRIDE_KEYS.items():
        if k in ov:
            p[dest] = ov[k]
    _sync(p)
    info = {"cons0": cons0, "cons1": cons1, "g_hist": g_hist, "g_fund": g_fund, "other": other,
            "vaekst_kilde": vaekst_kilde, "mh": mh, "m0": m0, "roic": roic, "s2c_kilde": s2c_kilde,
            "beta": beta, "rf": rf, "erp": erp, "ke": ke, "kd": kd, "E": E, "D": D, "notes": notes,
            "rev0_kilde": rev0_kilde}
    return p, info


def _sync(p: dict) -> None:
    """Har man angivet årlige forløb, vises år 1 og 2 som g1/g2."""
    gp = p.get("g_path")
    if gp:
        p["g1"] = gp[0]
        p["g2"] = gp[1] if len(gp) > 1 else gp[0]
    mp = p.get("m_path")
    if mp:
        p["m_target"] = mp[min(4, len(mp) - 1)]  # vises som 'målmargin om 5 år' i rapporten


def scenario_params(base: dict, kind: str, mh: float, rf: float, ov_scen: dict | None) -> dict:
    p = dict(base)
    gp = base.get("g_path")
    mp = base.get("m_path")
    if kind == "Bear":
        for k in ("g1", "g2"):
            p[k] = clamp(base[k] - max(0.5 * abs(base[k]), 0.01), -0.10, 0.90)
        if gp:
            p["g_path"] = [g - max(0.5 * abs(g), 0.01) for g in gp]
        if mp:
            p["m_path"] = [m * 0.85 for m in mp]
        lo = min(base["m0"], mh)
        p["m_target"] = min(base["m_target"], lo * 0.9 if lo > 0 else lo * 1.1)
        p["wacc"] = base["wacc"] + 0.01
        p["g_term"] = max(base["g_term"] - 0.005, 0.01)
        p["roic_term"] = p["wacc"]
    elif kind == "Bull":
        for k in ("g1", "g2"):
            p[k] = clamp(base[k] + max(0.3 * abs(base[k]), 0.01), -0.10, 0.90)
        if gp:
            p["g_path"] = [g + max(0.3 * abs(g), 0.01) for g in gp]
        p["m_target"] = max(base["m_target"], base["m0"], mh)
        p["wacc"] = max(base["wacc"] - 0.005, base["g_term"] + 0.02)
        p["g_term"] = min(base["g_term"] + 0.0025, rf)
    for k, dest in OVERRIDE_KEYS.items():
        if ov_scen and k in ov_scen:
            p[dest] = ov_scen[k]
    if ov_scen and "g_forloeb" in ov_scen:
        _sync(p)
    elif p.get("g_path"):
        _sync(p)
    return p


# --------------------------------------------------------------------------- hovedfunktion
DCF_TEKST = "en DCF på {v} (hvad de penge, selskabet ventes at tjene, er værd i dag)"


def _kort_fortalt(samlet, kurs, ccy, dcf, mult, bear, bull, uenig: bool, advarsler: int | None,
                  metode_tekst: str = DCF_TEKST, scenarie_navn: str = "DCF-værdien") -> list[str]:
    """Rapportens første afsnit: konklusionen i almindeligt sprog, så man ikke skal læse det hele.

    advarsler=None betyder, at datakontrollen ikke har kørt (fx bankmodellen)."""
    o = ["## Kort fortalt"]
    if samlet is None:
        return o + ["Modellen kunne ikke beregne en værdi med de tilgængelige data.", ""]
    if kurs:
        op = samlet / kurs - 1
        dom = "billig" if op > 0.15 else "dyr" if op < -0.15 else "rimeligt prissat"
        o.append(f"- Modellen vurderer aktien til **{num(samlet)} {ccy}**. Kursen er {num(kurs)} {ccy}, "
                 f"så aktien ser **{dom}** ud: værdien er {pct(abs(op))} {'over' if op >= 0 else 'under'} kursen.")
    else:
        o.append(f"- Modellen vurderer aktien til **{num(samlet)} {ccy}**. Kursen er i en anden valuta, "
                 "så de to sammenlignes ikke direkte.")
    metoder = []
    if dcf is not None:
        metoder.append(metode_tekst.format(v=num(dcf)))
    if mult is not None:
        metoder.append(f"en sammenligning med lignende selskaber på {num(mult)} (multipler)")
    if metoder:
        o.append("- Værdien bygger på " + " og ".join(metoder) + (". Modellen bruger gennemsnittet." if len(metoder) == 2 else "."))
    if bear is not None and bull is not None:
        o.append(f"- Går det dårligt for selskabet (bear), er {scenarie_navn} {num(bear)}. Går det godt (bull), er den {num(bull)}.")
    if uenig:
        o.append("- **De to metoder er uenige**, så værdien er usikker. Se hver metode for sig længere nede.")
    if advarsler == 0:
        o.append("- Datakontrol: ingen advarsler om Yahoos tal.")
    elif advarsler:
        o.append(f"- Datakontrol: **{advarsler} {'advarsel' if advarsler == 1 else 'advarsler'}** om Yahoos tal. "
                 "Tallene ovenfor kan derfor være forkerte. Læs advarslerne under Datakontrol, før du stoler på dem.")
    return o + [""]


def analyze_deep(ticker: str, peers: list[str] | None = None, rf: float | None = None,
                 erp: float = 0.05) -> str:
    ov = load_overrides(ticker)
    peers = list(peers or ov.get("peers") or [])
    peers_fra_research = bool(ov.get("peers")) and [x.upper() for x in peers] == [x.upper() for x in ov["peers"]]
    if rf is None and ov.get("rf_us"):
        rf = fundamentals.live_rf()  # fx Hongkong-dollar er bundet til USD, så amerikansk rente passer bedre end standard
    F = dict(fundamentals.get_fundamentals(ticker, rf_override=rf))
    notes = list(F["notes"])
    if ov.get("rf_us") and rf is not None:
        notes.append(f"Risikofri rente er den amerikanske 10-årige ({pct(rf)}), angivet i research-filen.")
    research_aktier = float(ov["aktier"]) if ov.get("aktier") else None
    F["shares"], aktie_fund = datakontrol.vaelg_aktieantal(F["shares_yahoo"], F["shares_implied"], research_aktier)
    if research_aktier:
        notes.append(f"Antal aktier ({big(research_aktier)}) er angivet i research-filen (pr. handlet enhed/ADR).")
    ukendte = sorted(set(ov) - ALLE_NOEGLER)
    if ukendte:
        notes.append(f"Ukendte felter i antagelser/{ticker.upper()}.json blev ignoreret: {', '.join(ukendte)}")

    price, shares = F["price"], F["shares"]
    net_debt = F["net_debt"] if F["net_debt"] is not None else (
        (F["debt"] or 0.0) - (F["cash"] or 0.0) if F["debt"] is not None or F["cash"] is not None else None)
    ccy_mismatch = bool(F["price_ccy"] and F["fin_ccy"] and F["price_ccy"] != F["fin_ccy"])
    bank = (F["sector"] == "Financial Services" and any(
        w in (F["industry"] or "") for w in ("Bank", "Insurance", "Credit", "Capital Markets")))

    # ---- valuta: regnskab (fx EUR) og kurs (fx DKK) kan være forskellige ----
    fx = None
    if ccy_mismatch:
        fx = ov.get("valutakurs") or fundamentals.live_fx(F["fin_ccy"], F["price_ccy"])
        if fx:
            kilde = "research-filen" if ov.get("valutakurs") else "Yahoo"
            notes.append(f"Regnskabet er i {F['fin_ccy']}, kursen i {F['price_ccy']}. Værdier er omregnet til "
                         f"{F['price_ccy']} med kurs {num(fx, 4)} ({kilde}).")
        else:
            notes.append(f"Regnskabet er i {F['fin_ccy']}, kursen i {F['price_ccy']}, og valutakursen kunne ikke hentes. "
                         "Angiv 'valutakurs' i research-filen for at få en sammenligning.")
    kan_sammenlignes = (not ccy_mismatch) or bool(fx)
    conv = fx if (ccy_mismatch and fx) else 1.0
    sh = shares / conv if shares else shares  # aktier 'omregnet': giver værdi pr. aktie i kursens valuta
    F_model = dict(F)
    if ccy_mismatch and fx:
        F_model["mcap"] = F["mcap"] / fx if F["mcap"] else None
        F_model["price"] = price / fx if price else None

    base = info = None
    scen = {}
    dcf_msg = None
    if bank:
        dcf_msg = ("Banker og forsikring kan ikke værdiansættes med en FCFF-DCF (gæld er råvare, ikke finansiering). "
                   "Brug P/B og P/E.")
    elif not shares or net_debt is None:
        dcf_msg = "antal aktier eller nettogæld mangler"
    else:
        try:
            base, info = build_params(F_model, ov, erp)
            notes += info["notes"]
            if base["m_target"] <= 0 or base["rev0"] <= 0:
                dcf_msg = "målmarginen er negativ - selskabet tjener ikke penge nok til en DCF"
                base = None
        except ValueError as e:
            dcf_msg = str(e)
    if base:
        for kind in ("Bear", "Base", "Bull"):
            ps = base if kind == "Base" else scenario_params(
                base, kind, info["mh"], info["rf"], ov.get(kind.lower()))
            res = dcf_fcff(ps, net_debt, sh)
            scen[kind] = {"p": ps, "res": res}

    out = []
    out.append(f"# Værdiansættelse (dyb model): {F['name'] or ticker} ({ticker})")
    out.append(f"*Dato: {date.today().isoformat()} · Modelbaseret illustration, ikke investeringsrådgivning.*\n")

    out.append("## Overblik")
    out.append(f"- Branche: {F['sector'] or 'n/a'} / {F['industry'] or 'n/a'}")
    out.append(f"- Kurs: {num(price)} {F['price_ccy'] or ''} · Markedsværdi: {big(F['mcap'])}")
    out.append(f"- P/E: {num(F['pe'], 1)} · EV/EBITDA: {num(F['ev_ebitda'], 1)}")
    out.append(f"- Omsætning (seneste år): {big(F['rev0'])} {F['fin_ccy'] or ''} · Nettogæld: {big(net_debt)}\n")
    datakontrol_plads = len(out)  # afsnittet indsættes her, når multiplerne også er tjekket

    out.append("## Datagrundlag")
    out.append("*Hvor tallene kommer fra.*\n")
    out.append(f"- Regnskaber: {F['hist_kilde']}")
    e0, e1 = F["est"].get("0y"), F["est"].get("+1y")
    if e0 and e0.get("growth") is not None:
        n = int(e0["n"]) if e0.get("n") else "?"
        out.append(f"- Analytikernes forventede omsætningsvækst: {pct(e0['growth'])} i indeværende regnskabsår"
                   + (f" og {pct(e1['growth'])} næste år" if e1 and e1.get("growth") is not None else "")
                   + f" ({n} analytikere)")
    else:
        out.append("- Analytikerestimater for omsætning: ikke tilgængelige")
    tg = F["targets"]
    if tg.get("mean"):
        pot = f" ({pct(tg['mean'] / price - 1)} ift. kurs)" if price and not ccy_mismatch else ""
        out.append(f"- Analytikernes kursmål: gns. {num(tg['mean'])}{pot}, interval {num(tg.get('low'))} - {num(tg.get('high'))}")
    out.append(f"- Beta: {num(F['beta'])} ({F['beta_kilde']}) · Risikofri rente: {pct(F['rf'])} ({F['rf_kilde']})\n")

    scen_price = None
    dcf_base = None
    out.append("## Antagelser og hvordan de er fundet")
    out.append("*De tal, modellen regner med, og hvor hvert tal kommer fra.*\n")
    if not base:
        out.append(f"DCF er sprunget over: {dcf_msg}. Se multipler nedenfor.\n")
    else:
        b = base

        def kilde(beregnet: str, *noegler: str) -> str:
            """Hvor tallet kommer fra: research-filen, hvis en af nøglerne står der, ellers modellens metode."""
            return "research-filen" if any(k in ov for k in noegler) else beregnet

        ke_tekst = f"rf {pct(info['rf'])} + beta {num(info['beta'])} × præmie {pct(info['erp'])}"
        wacc_tekst = f"vægtet efter markedsværdi {big(info['E'])} og gæld {big(info['D'])} (afgrænset til 6-13 %)"
        out.append("| Parameter | Værdi | Sådan er den fundet |\n|---|---|---|")
        out.append(f"| Vækst år 1 | {pct(b['g1'])} | {kilde(info['vaekst_kilde'], 'g1', 'g_forloeb')} |")
        out.append(f"| Vækst år 2 | {pct(b['g2'])} | {kilde('samme metode, næste regnskabsår', 'g2', 'g_forloeb')} |")
        out.append(f"| Vækst aftrappes til (år 10) | {pct(b['g_term'])} | "
                   f"{kilde('lineært fra år 3; terminalvækst = min(2,5 %, risikofri rente)', 'g_term')} |")
        out.append(f"| Komponenter | konsensus {pct(info['cons0'])} · historik {pct(info['g_hist'])} · fundamental {pct(info['g_fund'])} | "
                   "historik = CAGR op til 5 år; fundamental = ROIC × netto-geninvestering |")
        out.append(f"| Driftsmargin nu | {pct(info['m0'])} | {kilde('seneste regnskabsår', 'margin_nu')} |")
        out.append(f"| Historisk gennemsnitsmargin | {pct(info['mh'])} | {len(F['margins'])} år |")
        out.append(f"| Målmargin (om {b['m_years']} år) | {pct(b['m_target'])} | "
                   f"{kilde('halvt nuværende, halvt historisk gennemsnit (mean reversion)', 'margin_mal', 'margin_forloeb')} |")
        out.append(f"| Skat | {pct(b['tax'])} | {kilde(F['tax_kilde'], 'skat')} |")
        out.append(f"| Omsætning pr. investeret krone | {num(b['s2c'])} | {kilde(info['s2c_kilde'], 's2c')} |")
        out.append(f"| ROIC nu / i terminalperioden | {pct(info['roic'])} / {pct(b['roic_term'])} | "
                   f"{kilde('overnormalt afkast aftager 75 %', 'roic_term')} |")
        out.append(f"| Egenkapitalomkostning | {pct(info['ke'])} | "
                   f"{ke_tekst + (' (research-filen)' if any(k in ov for k in ('beta', 'rf', 'erp')) else '')} |")
        out.append(f"| Gældsrente før skat | {pct(info['kd'])} | {kilde('rentekostning / gæld (afgrænset)', 'kd')} |")
        out.append(f"| **WACC** | **{pct(b['wacc'])}** | {kilde(wacc_tekst, 'wacc')} |\n")

        out.append("## Prognose, basis-scenarie")
        out.append("*Modellens bud på de næste 10 år. Fri pengestrøm er de penge, der er tilbage, når selskabet har betalt skat og investeret i vækst.*\n")
        out.append(f"| År | Omsætning | Vækst | EBIT-margin | EBIT | Fri pengestrøm (FCFF) |\n|---|---|---|---|---|---|")
        rows = scen["Base"]["res"]["rows"]
        for r in rows:
            if r["t"] in (1, 2, 3, 5, 7, 10):
                out.append(f"| {r['t']} | {big(r['rev'])} | {pct(r['g'])} | {pct(r['margin'])} | {big(r['ebit'])} | {big(r['fcff'])} |")
        out.append("")

        out.append("## Værdiansættelse")
        out.append("*Tre scenarier: dårligt (bear), forventet (base) og godt (bull). WACC er det årlige afkast, investorerne kræver. Jo højere WACC, jo mindre er fremtidens penge værd i dag.*\n")
        out.append("| Scenarie | Sandsynlighed | Startvækst | Målmargin | WACC | Værdi pr. aktie |\n|---|---|---|---|---|---|")
        for kind in ("Bear", "Base", "Bull"):
            s = scen[kind]
            out.append(f"| {kind} | {pct(PROB[kind])} | {pct(s['p']['g1'])} | {pct(s['p']['m_target'])} | "
                       f"{pct(s['p']['wacc'])} | {num(s['res']['per_share'])} |")
        scen_price = sum(PROB[k] * scen[k]["res"]["per_share"] for k in PROB)
        dcf_base = scen["Base"]["res"]["per_share"]
        ts = scen["Base"]["res"]["terminal_share"]
        if ts is not None and ts > 1.0:
            notes.append(f"Terminalværdien udgør {pct(ts)} af basisværdien: de 10 prognoseår er samlet negative, "
                         "og værdien hviler helt på det, der sker efter år 10.")
        out.append(f"\n**Sandsynlighedsvægtet værdi: {num(scen_price)}** · "
                   f"{pct(scen['Base']['res']['terminal_share'])} af basisværdien ligger i terminalværdien\n")

        out.append("### Følsomhed 1: WACC og terminalvækst (basis)")
        out.append("*Hvor meget værdien flytter sig, hvis antagelserne er lidt forkerte. Terminalvækst er den vækst, modellen antager for altid efter år 10.*\n")
        gs = [b["g_term"] - 0.005, b["g_term"], b["g_term"] + 0.005]
        ws = [b["wacc"] - 0.01, b["wacc"], b["wacc"] + 0.01]
        out.append("| WACC \\ terminalvækst | " + " | ".join(pct(g) for g in gs) + " |\n|---|---|---|---|")
        for w in ws:
            cells = []
            for g in gs:
                q = dict(b); q["wacc"], q["g_term"] = w, g
                try:
                    cells.append(num(dcf_fcff(q, net_debt, sh)["per_share"]))
                except ValueError:
                    cells.append("n/a")
            out.append(f"| {pct(w)} | " + " | ".join(cells) + " |")
        out.append("\n### Følsomhed 2: vækst og målmargin (basis)")
        dgs = [-0.03, 0.0, 0.03]
        dms = [-0.05, 0.0, 0.05]
        out.append("| Vækst \\ målmargin | " + " | ".join(pct(b["m_target"] + d) for d in dms) + " |\n|---|---|---|---|")
        for dg in dgs:
            cells = []
            for dm in dms:
                q = dict(b); q["g1"] += dg; q["g2"] += dg; q["m_target"] += dm
                if q.get("g_path"):
                    q["g_path"] = [g + dg for g in q["g_path"]]
                if q.get("m_path"):
                    q["m_path"] = [m + dm for m in q["m_path"]]
                cells.append(num(dcf_fcff(q, net_debt, sh)["per_share"]))
            out.append(f"| {pct(b['g1'] + dg)} (år 1) | " + " | ".join(cells) + " |")
        out.append("")

    implied = None
    out.append("## Hvad forudsætter kursen?")
    out.append("*Regnestykket baglæns: hvilken vækst skal selskabet levere, for at dagens kurs er rimelig?*\n")
    if base and price and kan_sammenlignes:
        implied = implied_growth(base, net_debt, sh, price)
        if implied is None:
            out.append("Kursen kan ikke forklares med nogen startvækst mellem -10 % og 80 % i denne model.\n")
        else:
            out.append(f"Med modellens øvrige antagelser kræver kursen {num(price)} en omsætningsvækst på "
                       f"**{pct(implied)}** i år 1-2 (derefter aftrappet), mod modellens {pct(base['g1'])}. "
                       "Spørgsmålet er, om du tror på mere eller mindre.\n")
    else:
        out.append("Ikke beregnet (DCF mangler, eller kurs og regnskab er i forskellig valuta).\n")

    out.append("## Vækstanalyse: alle kilder side om side")
    out.append("*De forskellige bud på væksten side om side.*\n")
    rows_v = []
    if info:
        rows_v.append(("Analytikerkonsensus (Yahoo)", info["cons0"], info["cons1"], "mekanisk"))
        rows_v.append(("Historisk CAGR (op til 5 år)", info["g_hist"], None, "mekanisk"))
        rows_v.append(("Fundamental (ROIC x geninvestering)", info["g_fund"], None, "mekanisk"))
    if implied is not None:
        rows_v.append(("Hvad kursen forudsætter (flad vækst år 1-2)", implied, implied, "mekanisk"))
    for r in ov.get("vaekst_analyse", []):
        rows_v.append((r.get("kilde", "?"), r.get("aar1"), r.get("aar2"), r.get("type", "research")
                       + (f": {r['kommentar']}" if r.get("kommentar") else "")))
    if base:
        rows_v.append(("**Modellens base-antagelse**", base["g1"], base["g2"],
                       "research-vurdering" if ov.get("g_forloeb") else "mekanisk blanding"))
    out.append("| Kilde | År 1 | År 2 | Type / kommentar |\n|---|---|---|---|")
    for k, a1, a2, t in rows_v:
        out.append(f"| {k} | {pct(a1) if a1 is not None else '-'} | {pct(a2) if a2 is not None else '-'} | {t} |")
    if ov.get("vaekst_konklusion"):
        out.append("\n**Min samlede vurdering:** " + ov["vaekst_konklusion"])
    elif not ov.get("vaekst_analyse"):
        out.append("\n**OBS: Ingen research-fil for denne aktie.** Væksten er kun en mekanisk blanding af konsensus og "
                   f"historik. Lav antagelser/{ticker.upper()}.json (se _EKSEMPEL.json) for at sætte vækst og margin "
                   "ud fra selskabets egne forhold.")
    out.append("")

    mult_price = pe_price = ev_price = None
    pm = None
    out.append("## Multipler (peers)")
    out.append("*Sammenligning med lignende selskaber (peers): hvad ville aktien koste, hvis den blev prissat som dem? P/E er kursen i forhold til overskuddet pr. aktie. EV/EBITDA er virksomhedens samlede værdi i forhold til driftsindtjeningen før afskrivninger.*\n")
    if not peers:
        out.append("Ingen peers angivet, så multipler er sprunget over.\n")
    else:
        pm = data.get_peer_multiples(peers)
        out.append(f"Peers: {', '.join(peers)} · medianer: P/E {num(pm['median_trailing_pe'], 1)}, "
                   f"EV/EBITDA {num(pm['median_ev_to_ebitda'], 1)} ({pm['peers_used']} af {len(peers)} med data)")
        try:
            eps_m = (price / F["pe"]) if (ccy_mismatch and fx and F["pe"] and price) else (None if ccy_mismatch else F["eps"])
            m = valuation.multiples_value(eps_m, F["ebitda"], net_debt or 0.0, sh or 1.0,
                                          pm["median_trailing_pe"], pm["median_ev_to_ebitda"])
            mult_price = m["average_implied_price"]
            pe_price, ev_price = m.get("pe_implied_price"), m.get("ev_ebitda_implied_price")
            if pe_price is not None:
                out.append(f"- Værdi ud fra P/E: {num(pe_price)}")
            if ev_price is not None:
                out.append(f"- Værdi ud fra EV/EBITDA: {num(ev_price)}")
            out.append(f"- **Gennemsnit: {num(mult_price)}**\n")
        except ValueError as e:
            out.append(f"Multipler kunne ikke beregnes: {e}\n")

    peer_data = None
    if pm:
        peer_data = {"pe_median": pm["median_trailing_pe"], "ev_median": pm["median_ev_to_ebitda"],
                     "brugt": pm["peers_used"], "antal": len(peers), "pe_vaerdi": pe_price, "ev_vaerdi": ev_price,
                     "kurs": price if kan_sammenlignes else None, "fra_research": peers_fra_research}
    fund = datakontrol.kontroller(F, ov, base, info, peer_data, ekstra=[aktie_fund] if aktie_fund else None)
    out[datakontrol_plads:datakontrol_plads] = datakontrol.som_markdown(fund)

    # Multipler, som datakontrollen ikke stoler på, må ikke trække den samlede værdi:
    #  - skæve peer-multipler (fx Microsoft mod PLTR og CRWD): hele multipel-metoden udelades
    #  - overskud fra engangsposter (fx Boeings frasalg): kun værdien ud fra P/E udelades
    mult_brugt, udeladt = mult_price, None
    if mult_price is not None and datakontrol.multipler_skaeve(fund):
        mult_brugt = None
        udeladt = (f"Multiplerne ({num(mult_price)}) er udeladt, fordi peernes multipler ser skæve ud "
                   "(se Datakontrol). Værdien bygger kun på DCF'en.")
    elif pe_price is not None and datakontrol.pe_misvisende(fund):
        mult_brugt = ev_price
        udeladt = (f"Værdien ud fra P/E ({num(pe_price)}) er udeladt, fordi overskuddet ikke kommer fra driften "
                   "(se Datakontrol). " + (f"Multiplerne bygger kun på EV/EBITDA ({num(ev_price)})."
                                           if ev_price is not None else "Værdien bygger kun på DCF'en."))
    if udeladt:
        notes.append(udeladt)

    out.append("## Samlet vurdering")
    estimates = [x for x in (scen_price, mult_brugt) if x is not None]
    samlet = None
    uenig_flag = False
    if not estimates:
        out.append("Ingen metode kunne beregnes med de tilgængelige data.\n")
    else:
        lo, hi = min(estimates), max(estimates)
        samlet = sum(estimates) / len(estimates)
        ccy = (F["price_ccy"] if (ccy_mismatch and fx) else F["fin_ccy"]) or ""
        out.append(f"- Værdi pr. aktie: **{num(samlet)} {ccy}**"
                   + (f" (gennemsnit af {num(lo)} og {num(hi)})" if len(estimates) == 2 else ""))
        if udeladt:
            out.append(f"- {udeladt}")
        if len(estimates) == 2 and min(estimates) > 0 and max(estimates) / min(estimates) > 2:
            uenig_flag = True
            uenig = (f"Metoderne er uenige: DCF {num(scen_price)} mod multipler {num(mult_brugt)} "
                     f"(faktor {num(max(estimates) / min(estimates), 1)}). Gennemsnittet er derfor kun vejledende; "
                     "vurder hver metode for sig.")
            out.append(f"- **ADVARSEL: {uenig}**")
            notes.append(uenig)
        elif len(estimates) == 2 and min(estimates) <= 0 and max(estimates) > 0:
            uenig_flag = True
            uenig = (f"Metoderne er uenige: DCF {num(scen_price)} mod multipler {num(mult_brugt)} "
                     "(den ene er negativ). Gennemsnittet er kun vejledende.")
            out.append(f"- **ADVARSEL: {uenig}**")
            notes.append(uenig)
        if not kan_sammenlignes or not price:
            out.append(f"- Kurs ({F['price_ccy']}) og regnskab ({ccy}) er i forskellig valuta, så der laves ingen direkte sammenligning.")
        else:
            up = samlet / price - 1
            label = ("under modellens værdi" if up > 0.15 else "over modellens værdi" if up < -0.15
                     else "tæt på modellens værdi")
            out.append(f"- Kurs: {num(price)} {ccy} → potentiale {pct(up)}. Kursen ligger **{label}**.")
        out.append("")

    if ov.get("begrundelse") or ov.get("kilder"):
        out.append("## Research-antagelser (indlæst fra antagelser/" + ticker.upper() + ".json)")
        for t in ov.get("begrundelse", []):
            out.append(f"- {t}")
        if ov.get("kilder"):
            out.append("\nKilder:")
            for t in ov["kilder"]:
                out.append(f"- {t}")
        out.append("")

    out[2:2] = _kort_fortalt(samlet, price if kan_sammenlignes else None,
                             (F["price_ccy"] if (ccy_mismatch and fx) else F["fin_ccy"]) or "",
                             scen_price, mult_brugt, scen["Bear"]["res"]["per_share"] if base else None,
                             scen["Bull"]["res"]["per_share"] if base else None, uenig_flag,
                             datakontrol.antal_advarsler(fund))

    out.append("## Datakvalitet og forbehold")
    for n in notes:
        out.append(f"- {n}")
    out.append("- Data kommer fra Yahoo Finance (uofficiel, kan være mangelfuld eller forsinket)"
               + (" og SEC EDGAR (officielle 10-K-regnskaber)." if "EDGAR" in F["hist_kilde"] else "."))
    out.append("- Analytikernes tal afspejler ofte allerede markedets forventninger, så de trækker modellen mod kursen.")
    out.append("- Modellen ser ikke tekst i årsrapporter (guidance, strategi, retssager, opkøb). Det kan research-filen dække.")
    out.append("- Leasing, minoritetsinteresser og aktieudvandning er ikke modelleret.")
    out.append("- Banker, forsikring og selskaber med negativ driftsmargin egner sig dårligt.")

    analyze_deep.last = {
        "ticker": ticker, "navn": F["name"], "sektor": F["sector"], "branche": F["industry"],
        "dato": date.today().isoformat(), "kurs": price, "kurs_valuta": F["price_ccy"],
        "regnskab_valuta": (F["price_ccy"] if (ccy_mismatch and fx) else F["fin_ccy"]), "markedsvaerdi": F["mcap"], "pe": F["pe"],
        "ev_ebitda": F["ev_ebitda"], "cagr": info["g_hist"] if info else None,
        "wacc": base["wacc"] if base else None, "startvaekst": base["g1"] if base else None,
        "terminal_andel": scen["Base"]["res"]["terminal_share"] if base else None,
        "bear": scen["Bear"]["res"]["per_share"] if base else None,
        "base": dcf_base, "bull": scen["Bull"]["res"]["per_share"] if base else None,
        "dcf": dcf_base, "scen_vaegtet": scen_price, "mult": mult_brugt,
        "mult_udeladt": mult_price if mult_brugt != mult_price else None, "mult_pe": pe_price, "mult_ev": ev_price, "peers": list(peers),
        "peers_brugt": pm["peers_used"] if pm else 0, "noter": notes,
        "model": "Dyb + research" if (ov.get("begrundelse") or ov.get("kilder")) else "Dyb",
        "kursmaal": tg.get("mean"), "implied_vaekst": implied,
        "vaekst_konklusion": ov.get("vaekst_konklusion"),
        "datakontrol": [asdict(f) for f in fund], "data_advarsler": datakontrol.antal_advarsler(fund),
    }
    return "\n".join(out)


def main() -> None:
    p = argparse.ArgumentParser(description="Dyb aktieværdiansættelse uden API-nøgle")
    p.add_argument("ticker")
    p.add_argument("--peers", default="")
    p.add_argument("--rf", type=float, default=None, help="risikofri rente (overstyrer automatisk)")
    p.add_argument("--erp", type=float, default=0.05, help="markedsrisikopræmie (default 0.05)")
    p.add_argument("--out", default="")
    a = p.parse_args()
    peers = [x.strip() for x in a.peers.split(",") if x.strip()]
    rep = analyze_deep(a.ticker.upper(), peers, a.rf, a.erp)
    print(rep)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(rep)


if __name__ == "__main__":
    main()
