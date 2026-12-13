"""Rene værdiansættelsesfunktioner (ingen netværk, ingen LLM).

Alle beløb skal være i samme valuta og enhed (fx DKK eller USD, hele tal).
"""
from __future__ import annotations


def estimate_wacc(
    beta: float,
    risk_free: float,
    equity_risk_premium: float,
    cost_of_debt: float,
    tax_rate: float,
    market_cap: float,
    total_debt: float,
) -> dict:
    """WACC via CAPM for egenkapitalen og skattejusteret gældsrente."""
    cost_equity = risk_free + beta * equity_risk_premium
    total = market_cap + total_debt
    if total <= 0:
        raise ValueError("market_cap + total_debt skal være positiv")
    we = market_cap / total
    wd = total_debt / total
    wacc = we * cost_equity + wd * cost_of_debt * (1 - tax_rate)
    return {
        "cost_of_equity": cost_equity,
        "weight_equity": we,
        "weight_debt": wd,
        "wacc": wacc,
    }


def dcf_value(
    fcf0: float,
    growth_start: float,
    growth_terminal: float,
    wacc: float,
    net_debt: float,
    shares: float,
    years: int = 10,
) -> dict:
    """DCF hvor væksten aftrappes lineært fra growth_start til growth_terminal.

    fcf0 er seneste realiserede frie pengestrøm (FCFF-approksimation).
    """
    if fcf0 <= 0:
        raise ValueError(
            "Seneste FCF er ikke positiv - en simpel DCF giver ikke mening. "
            "Brug multipler eller normaliser FCF manuelt."
        )
    if wacc <= growth_terminal:
        raise ValueError("WACC skal være større end terminalvæksten")
    if shares <= 0:
        raise ValueError("shares skal være positiv")
    if years < 2:
        raise ValueError("years skal være mindst 2")

    flows, pv_sum, fcf = [], 0.0, fcf0
    for t in range(1, years + 1):
        g = growth_start + (growth_terminal - growth_start) * (t - 1) / (years - 1)
        fcf *= 1 + g
        pv_sum += fcf / (1 + wacc) ** t
        flows.append(round(fcf, 2))

    # fcf er det uafrundede sidste cashflow; flows er kun afrundet til visning
    terminal_value = fcf * (1 + growth_terminal) / (wacc - growth_terminal)
    pv_terminal = terminal_value / (1 + wacc) ** years
    enterprise_value = pv_sum + pv_terminal
    equity_value = enterprise_value - net_debt
    return {
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "value_per_share": equity_value / shares,
        "terminal_share_of_ev": pv_terminal / enterprise_value,
        "projected_fcf": flows,
    }


def multiples_value(
    eps: float | None,
    ebitda: float | None,
    net_debt: float,
    shares: float,
    peer_pe: float | None,
    peer_ev_ebitda: float | None,
) -> dict:
    """Implicit aktiekurs ud fra peer-medianer. Springer over det der mangler."""
    out: dict = {}
    if eps and eps > 0 and peer_pe:
        out["pe_implied_price"] = eps * peer_pe
    if ebitda and ebitda > 0 and peer_ev_ebitda and shares > 0:
        out["ev_ebitda_implied_price"] = (ebitda * peer_ev_ebitda - net_debt) / shares
    if not out:
        raise ValueError("Hverken P/E eller EV/EBITDA kunne beregnes (manglende data)")
    out["average_implied_price"] = sum(out.values()) / len(out)
    return out


def scenario_value(
    scenarios: list[dict],
    fcf0: float,
    net_debt: float,
    shares: float,
    current_price: float | None = None,
    years: int = 10,
) -> dict:
    """Sandsynlighedsvægtet DCF over bear/base/bull.

    Hvert scenarie: {name, probability, growth_start, growth_terminal, wacc}
    """
    total_p = sum(s["probability"] for s in scenarios)
    if abs(total_p - 1.0) > 1e-6:
        raise ValueError(f"Sandsynlighederne skal summe til 1 (nu {total_p:.3f})")

    results, weighted = [], 0.0
    for s in scenarios:
        r = dcf_value(
            fcf0, s["growth_start"], s["growth_terminal"], s["wacc"],
            net_debt, shares, years,
        )
        weighted += s["probability"] * r["value_per_share"]
        results.append({
            "name": s["name"],
            "probability": s["probability"],
            "value_per_share": r["value_per_share"],
        })
    out = {"scenarios": results, "probability_weighted_value": weighted}
    if current_price:
        out["upside_vs_price"] = weighted / current_price - 1
    return out
