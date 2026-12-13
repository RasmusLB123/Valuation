"""Datakontrol: tjekker tallene fra Yahoo Finance, før den dybe model stoler på dem.

Yahoo er gratis, men ikke altid rigtig. Eksempler fra vores egne analyser:
  - Boeing: engangsposter gør driftsmarginen skæv, Yahoo mangler et kvartal, og en gevinst ved frasalg
    får indtjeningen pr. aktie til at se sund ud, selvom driften giver underskud.
  - Nvidia og Micron: omsætningen springer over 100 % på et år, så den historiske vækst bliver urealistisk.
  - Micron: årsregnskabet var et år bagud, mens kvartalstallene var opdaterede.
  - Novo Nordisk: årsomsætningen er over dobbelt så stor som analytikernes basisår og de seneste kvartaler.
  - Nike, Novo og Coloplast: aktieantallet tæller kun én aktieklasse, så værdien pr. aktie bliver for høj.
  - Microsoft: de automatisk valgte peers handles til en median-P/E over 100.

Hvert tjek får de tal, modellen faktisk bruger (efter research-filen), og svarer med et Fund:
  ADVARSEL   tallet ser forkert eller misvisende ud. Skæve peer-multipler og P/E ved overskud fra
             engangsposter udelades af den samlede værdi; resten bruger modellen, indtil research-filen retter det
  OBS        usædvanligt, men det påvirker kun modellen lidt
  HÅNDTERET  problemet findes, men research-filen eller modellen tager højde for det
Kun advarsler tæller i 'Data-advarsler' og sænker 'Tillid' i Excel-oversigten.

Modulet henter ingen data og kan testes uden netværk (tests/test_datakontrol.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from tal import big, num, pct

ADVARSEL, OBS, HAANDTERET = "ADVARSEL", "OBS", "HÅNDTERET"
_RAEKKEFOELGE = {ADVARSEL: 0, OBS: 1, HAANDTERET: 2}

# Grænser, kalibreret på Yahoo-data for ca. 25 aktier (december 2026)
SPRING_OP = 0.50               # omsætningen stiger mere end 50 % på et år ...
SPRING_NED = -0.25             # ... eller falder mere end 25 %
MARGIN_SPRING = 0.10           # driftsmarginen flytter sig mere end 10 procentpoint
BASISAAR_BAAND = (0.80, 1.25)  # startomsætning i forhold til analytikernes basisår
TTM_TOLERANCE = 0.20           # seneste 4 kvartaler skal ligge mellem basisår og prognoseår 1 (± 20 %)
AKTIE_TOLERANCE = 0.05         # Yahoos aktieantal mod det samlede antal bag markedsværdien
AKTIE_MAKS_FAKTOR = 20         # større forskel ligner en enhedsfejl og rettes ikke automatisk
PEER_PE_MAKS = 60              # median-P/E for peers over dette er ikke en normal værdiansættelse
PEER_EV_MAKS = 40              # det samme for EV/EBITDA
PEER_FAKTOR = 2.5              # værdi ud fra en multipel over 2,5 gange (eller under 1/2,5 af) kursen
SKAEVE_MULTIPLER = "Multiplerne ser skæve ud"  # starten af advarslen; så tæller multiplerne ikke med
ENGANGS_FAKTOR = 1.25          # nettoresultat over 1,25 gange driftsresultatet kommer ikke fra driften


@dataclass
class Fund:
    niveau: str  # ADVARSEL, OBS eller HÅNDTERET
    emne: str    # fx "Omsætning", "Margin", "Aktier", "Peers"
    tekst: str


# --------------------------------------------------------------------------- hjælpere
def _dato(s: str) -> date:
    return date.fromisoformat(str(s)[:10])


def _aar(s: str) -> str:
    return str(s)[:4]


def _dage(nyere: str, aeldre: str) -> int:
    return (_dato(nyere) - _dato(aeldre)).days


def _liste(dele) -> str:
    """['a', 'b', 'c'] -> 'a, b og c'."""
    dele = list(dele)
    if len(dele) <= 1:
        return "".join(dele)
    return ", ".join(dele[:-1]) + " og " + dele[-1]


def _fortegn(x: float) -> str:
    return ("+" if x > 0 else "") + pct(x)


def _punktum(tekst: str) -> str:
    """Afslut med punktum, men ikke to (beløb som '1,2 mia.' har allerede et)."""
    return tekst if tekst.endswith(".") else tekst + "."


def fortloebende_kvartaler(datoer: list[str]) -> bool:
    """Ligger de fire nyeste kvartaler lige efter hinanden? Yahoo springer af og til et kvartal over."""
    if len(datoer) < 4:
        return False
    try:
        return all(75 <= _dage(a, b) <= 105 for a, b in zip(datoer[:3], datoer[1:4]))
    except ValueError:
        return False


# --------------------------------------------------------------------------- de enkelte tjek
def huller_i_aarsregnskab(datoer: list[str]) -> Fund | None:
    """Regnskabsår, der mangler midt i rækken (set for Coloplast, hvor 2025 mangler)."""
    huller = []
    for ny, gl in zip(datoer, datoer[1:]):
        try:
            if _dage(ny, gl) > 400:
                huller.append(f"mellem {_aar(gl)} og {_aar(ny)}")
        except ValueError:
            continue
    if not huller:
        return None
    return Fund(OBS, "Regnskabsår", f"Yahoo mangler et regnskabsår ({', '.join(huller)}). "
                "Den historiske vækst er regnet over den faktiske periode.")


def kvartalshul(datoer: list[str]) -> Fund | None:
    """Kvartaler, der ikke ligger lige efter hinanden (set for Boeing, hvor 2. kvartal 2026 mangler)."""
    if len(datoer) < 4 or fortloebende_kvartaler(datoer):
        return None
    return Fund(OBS, "Kvartaler",
                f"Yahoos fire nyeste kvartaler ({', '.join(str(d)[:10] for d in reversed(datoer[:4]))}) ligger ikke "
                "tre måneder fra hinanden: der mangler et kvartal, eller selskabet aflægger kun halvårsregnskaber. "
                "Summen af de seneste 4 kvartaler bruges derfor ikke.")


def omsaetningsspring(datoer: list[str], omsaetning: list[float], cagr: float | None,
                      vaekst_fra_research: bool) -> Fund | None:
    """Store spring i årsomsætningen (nyeste først). De trækker den historiske vækst, modellen blander ind."""
    spring = []
    for i in range(min(len(datoer), len(omsaetning)) - 1):
        ny, gl = omsaetning[i], omsaetning[i + 1]
        if ny and gl and ny > 0 and gl > 0:
            g = ny / gl - 1
            if g > SPRING_OP or g < SPRING_NED:
                spring.append(f"{_fortegn(g)} ({_aar(datoer[i + 1])} → {_aar(datoer[i])})")
    if not spring:
        return None
    tekst = f"Omsætningen springer {_liste(spring[::-1])}. "
    if vaekst_fra_research:
        return Fund(HAANDTERET, "Omsætning",
                    tekst + "Research-filen sætter vækstforløbet, så modellen bruger ikke den historiske vækst.")
    if cagr is None:
        return Fund(OBS, "Omsætning", tekst + "Der er for få år til, at den historiske vækst indgår i modellen.")
    return Fund(ADVARSEL, "Omsætning",
                tekst + f"Den historiske vækst (CAGR {pct(cagr)}) bygger på de år og trækker i modellens vækst "
                "for år 1-2. Sæt evt. 'g_forloeb' i research-filen.")


def marginsving(datoer: list[str], marginer: list[float], gennemsnit: float | None,
                margin_fra_research: bool) -> Fund | None:
    """Store udsving i driftsmarginen (nyeste først). Målmarginen bygger halvt på gennemsnittet."""
    sving = []
    for i in range(min(len(datoer), len(marginer)) - 1):
        ny, gl = marginer[i], marginer[i + 1]
        if abs(ny - gl) > MARGIN_SPRING:
            sving.append(f"{pct(gl)} → {pct(ny)} ({_aar(datoer[i + 1])} → {_aar(datoer[i])})")
    if not sving:
        return None
    tekst = f"Driftsmarginen svinger: {_liste(sving[::-1])}. "
    if margin_fra_research:
        return Fund(HAANDTERET, "Margin",
                    tekst + "Research-filen sætter marginforløbet, så modellen bruger ikke historikken.")
    if len(marginer) < 3:
        return Fund(OBS, "Margin", tekst + "Med under 3 års historik bruger modellen kun den nuværende margin.")
    return Fund(ADVARSEL, "Margin",
                tekst + f"Målmarginen er halvt nuværende margin og halvt gennemsnittet af {min(len(marginer), 10)} år "
                f"({pct(gennemsnit)}), så et enkelt usædvanligt år trækker den. Engangsposter kan også stå bag. "
                "Sæt evt. 'margin_forloeb' i research-filen.")


def margin_mod_kvartaler(margin_nu: float | None, ebit_ttm: float | None, omsaetning_ttm: float | None,
                         margin_fra_research: bool) -> Fund | None:
    """Modellens nuværende margin mod de seneste 4 kvartaler."""
    if margin_fra_research or margin_nu is None or not omsaetning_ttm or ebit_ttm is None:
        return None
    m_ttm = ebit_ttm / omsaetning_ttm
    if abs(m_ttm - margin_nu) <= MARGIN_SPRING:
        return None
    return Fund(ADVARSEL, "Margin",
                f"Modellen bruger {pct(margin_nu)} som nuværende driftsmargin, men de seneste 4 kvartaler giver "
                f"{pct(m_ttm)}. Angiv evt. 'margin_nu' i research-filen.")


def basisaar(omsaetning: float, kilde: str, yahoo_omsaetning: float | None, konsensus_basis: float | None,
             omsaetning_ttm: float | None, prognose_aar1: float | None, aar_dato: str | None,
             kvartal_dato: str | None) -> Fund | None:
    """Passer modellens startomsætning med analytikernes basisår og de seneste 4 kvartaler?

    kilde: 'yahoo' (seneste årsregnskab), 'konsensus' (modellen skiftede selv til analytikernes
    basisår, fordi årsregnskabet var forældet) eller 'research' (angivet i research-filen).
    De seneste 4 kvartaler bør ligge mellem basisåret og modellens første prognoseår.
    """
    if not omsaetning:
        return None
    grunde = []
    if konsensus_basis and not BASISAAR_BAAND[0] <= omsaetning / konsensus_basis <= BASISAAR_BAAND[1]:
        grunde.append(f"analytikernes basisår har omsætning {big(konsensus_basis)}")
    if omsaetning_ttm and prognose_aar1:
        lo = min(omsaetning, prognose_aar1) * (1 - TTM_TOLERANCE)
        hi = max(omsaetning, prognose_aar1) * (1 + TTM_TOLERANCE)
        if not lo <= omsaetning_ttm <= hi:
            grunde.append(f"de seneste 4 kvartaler giver {big(omsaetning_ttm)}")
    foraeldet = None
    try:
        if kilde == "yahoo" and aar_dato and kvartal_dato and _dage(kvartal_dato, aar_dato) >= 350:
            foraeldet = (f"Yahoos årsregnskab slutter {str(aar_dato)[:10]}, men der er kvartalstal til "
                         f"{str(kvartal_dato)[:10]}, så et helt regnskabsår mangler.")
    except ValueError:
        pass
    hvorfra = {"yahoo": "Yahoos seneste årsregnskab", "konsensus": "analytikernes basisår",
               "research": "research-filen"}.get(kilde, kilde)
    if grunde:
        tekst = _punktum(f"Modellen starter fra omsætning {big(omsaetning)} ({hvorfra}), men {_liste(grunde)}")
        if foraeldet:
            tekst += " " + foraeldet
        return Fund(ADVARSEL, "Omsætning",
                    tekst + " Tjek basisåret, og angiv evt. 'rev0' og 'margin_nu' i research-filen.")
    if kilde == "konsensus":
        return Fund(HAANDTERET, "Omsætning",
                    f"Yahoos seneste årsregnskab ({big(yahoo_omsaetning)}) er forældet: analytikernes vækst gælder "
                    f"et år med omsætning {big(omsaetning)}, så modellen starter fra analytikernes basisår.")
    if foraeldet:
        return Fund(OBS, "Omsætning", foraeldet + " Marginer og balance kan være et år gamle.")
    return None


def vaelg_aktieantal(yahoo: float | None, samlet: float | None,
                     research: float | None) -> tuple[float | None, Fund | None]:
    """Aktieantal til værdi pr. aktie. Returnerer (antal, fund eller None).

    samlet er Yahoos 'impliedSharesOutstanding': alle aktieklasser, det antal markedsværdien bygger på.
    'sharesOutstanding' tæller ofte kun den noterede klasse (Nike, Novo, Coloplast, Alphabet), og så
    bliver værdien pr. aktie for høj. Research-filens antal vinder altid, men tjekkes også.
    """
    if research:
        if samlet and abs(research / samlet - 1) >= AKTIE_TOLERANCE:
            return research, Fund(
                ADVARSEL, "Aktier",
                f"Research-filens aktieantal ({big(research)}) passer ikke med det antal, markedsværdien bygger på "
                f"({big(samlet)}). Værdien pr. aktie skalerer direkte med tallet, så tjek det.")
        return research, None
    if not yahoo or not samlet:
        return yahoo or samlet, None
    r = samlet / yahoo
    if abs(r - 1) < AKTIE_TOLERANCE:
        return yahoo, None
    if 1 / AKTIE_MAKS_FAKTOR <= r <= AKTIE_MAKS_FAKTOR:
        retning = f"{pct(r - 1)} for høj" if r > 1 else f"{pct(1 - r)} for lav"
        return samlet, Fund(
            HAANDTERET, "Aktier",
            f"Yahoos aktieantal ({big(yahoo)}) passer ikke med markedsværdi/kurs ({big(samlet)}). Typisk tæller "
            "Yahoo kun én aktieklasse (fx kun B-aktierne) eller de underliggende aktier bag en ADR. Modellen bruger "
            f"det samlede antal; med Yahoos tal ville værdien pr. aktie være {retning}. Angiv 'aktier' i "
            "research-filen, hvis det er forkert.")
    return yahoo, Fund(
        ADVARSEL, "Aktier",
        f"Yahoos aktieantal ({big(yahoo)}) og markedsværdi/kurs ({big(samlet)}) er en faktor "
        f"{num(max(r, 1 / r), 1)} fra hinanden. Det ligner en enheds- eller valutafejl, så modellen retter det "
        "ikke selv. Angiv 'aktier' i research-filen.")


def peer_kontrol(pe_median: float | None, ev_median: float | None, brugt: int, antal: int,
                 pe_vaerdi: float | None, ev_vaerdi: float | None, kurs: float | None,
                 fra_research: bool) -> list[Fund]:
    """Er peer-multiplerne til at bruge? kurs er None, hvis kurs og værdier er i forskellig valuta."""
    grunde = []
    if pe_median and pe_median > PEER_PE_MAKS:
        grunde.append(f"peernes median-P/E er {num(pe_median, 1)}")
    if ev_median and ev_median > PEER_EV_MAKS:
        grunde.append(f"peernes median-EV/EBITDA er {num(ev_median, 1)}")
    if kurs:
        for navn, v in (("P/E", pe_vaerdi), ("EV/EBITDA", ev_vaerdi)):
            if v and v > 0 and not 1 / PEER_FAKTOR <= v / kurs <= PEER_FAKTOR:
                grunde.append(f"værdien ud fra {navn} ({num(v)}) er {num(v / kurs, 1)} gange kursen")
    fund = []
    if grunde:
        if fra_research:
            hvem = "Peers er angivet i research-filen, men er måske ikke sammenlignelige"
            raad = "Overvej andre peers, og vurder DCF'en for sig."
        else:
            hvem = "Peers er valgt automatisk ud fra Yahoos branche og er måske ikke sammenlignelige"
            raad = "Angiv evt. egne 'peers' i research-filen, og vurder DCF'en for sig."
        fund.append(Fund(ADVARSEL, "Peers", f"{SKAEVE_MULTIPLER}: {_liste(grunde)}. {hvem}, "
                                            f"eller selskabets indtjening er unormal lige nu. Multiplerne tæller "
                                            f"derfor ikke med i den samlede værdi. {raad}"))
    if antal and brugt < 3:
        fund.append(Fund(OBS, "Peers", f"Kun {brugt} af {antal} peers havde data, så medianerne er usikre."))
    return fund


def engangsposter(eps: float | None, aktier: float | None, driftsresultat: float | None,
                  pe_vaerdi: float | None, periode: str = "seneste årsregnskab") -> Fund | None:
    """Overskud, der ikke kommer fra driften, gør P/E-værdien misvisende (set for Boeing og Alphabet).

    Normalt er nettoresultatet mindre end driftsresultatet (der betales renter og skat). Er det
    større, eller er driften i underskud, skyldes overskuddet fx en gevinst ved frasalg eller
    kursgevinster på investeringer. Kræver, at kurs og regnskab er i samme valuta.
    """
    if not pe_vaerdi or not eps or eps <= 0 or not aktier or driftsresultat is None:
        return None
    netto = eps * aktier
    if driftsresultat > 0 and netto <= ENGANGS_FAKTOR * driftsresultat:
        return None
    return Fund(ADVARSEL, "Indtjening",
                f"Indtjeningen pr. aktie ({num(eps)}) svarer til et nettoresultat på {big(netto)}, men "
                f"driftsresultatet er kun {big(driftsresultat)} ({periode}). Overskuddet kommer altså ikke kun fra "
                "driften (fx en gevinst ved frasalg eller kursgevinster på investeringer), så værdien ud fra P/E "
                f"({num(pe_vaerdi)}) er misvisende og tæller ikke med i den samlede værdi.")


# --------------------------------------------------------------------------- samlet
def kontroller(F: dict, ov: dict, p: dict | None = None, info: dict | None = None,
               peers: dict | None = None, ekstra: list[Fund] | None = None) -> list[Fund]:
    """Kører alle tjek og returnerer fundene sorteret med advarsler først.

    F: fundamentals.get_fundamentals(); ov: research-filen; p og info: dyb.build_params() (None, hvis
    DCF'en ikke kunne bygges); peers: argumenter til peer_kontrol; ekstra: fund fra tidligere trin.
    """
    vaekst_fra_research = bool(ov.get("g_forloeb")) or ("g1" in ov and "g2" in ov)
    margin_fra_research = bool(ov.get("margin_forloeb")) or "margin_mal" in ov
    q_datoer = F.get("q_datoer") or []
    fund = list(ekstra or [])
    fund.append(huller_i_aarsregnskab(F.get("rev_aar") or []))
    fund.append(kvartalshul(q_datoer))
    if p and info:
        ya = (F.get("est") or {}).get("0y", {}).get("year_ago")
        fund.append(basisaar(p["rev0"], info.get("rev0_kilde", "yahoo"), F.get("rev0"), ya, F.get("rev_ttm"),
                             p["rev0"] * (1 + p["g1"]), F.get("aar_dato"), q_datoer[0] if q_datoer else None))
        fund.append(omsaetningsspring(F.get("rev_aar") or [], F.get("rev_hist") or [], info.get("g_hist"),
                                      vaekst_fra_research))
        fund.append(marginsving(F.get("margin_aar") or [], F.get("margins") or [], info.get("mh"),
                                margin_fra_research))
        fund.append(margin_mod_kvartaler(info.get("m0"), F.get("ebit_ttm"), F.get("rev_ttm"),
                                         margin_fra_research or "margin_nu" in ov))
    if peers:
        fund += peer_kontrol(**peers)
        if F.get("price_ccy") and F.get("price_ccy") == F.get("fin_ccy"):
            if F.get("ebit_ttm") is not None:
                drift, periode = F["ebit_ttm"], "seneste 4 kvartaler"
            else:
                drift, periode = F.get("ebit0"), "seneste årsregnskab"
            fund.append(engangsposter(F.get("eps"), F.get("shares"), drift, peers.get("pe_vaerdi"), periode))
    return sorted((f for f in fund if f), key=lambda f: _RAEKKEFOELGE.get(f.niveau, 9))


def multipler_skaeve(fund: list[Fund]) -> bool:
    """Har peer-kontrollen afvist multiplerne? Så bygger den samlede værdi kun på DCF'en."""
    return any(f.niveau == ADVARSEL and f.emne == "Peers" and f.tekst.startswith(SKAEVE_MULTIPLER) for f in fund)


def pe_misvisende(fund: list[Fund]) -> bool:
    """Kommer overskuddet ikke fra driften (fx Boeings frasalg)? Så udelades værdien ud fra P/E."""
    return any(f.niveau == ADVARSEL and f.emne == "Indtjening" for f in fund)


def antal_advarsler(fund: list[Fund]) -> int:
    return sum(1 for f in fund if f.niveau == ADVARSEL)


def som_markdown(fund: list[Fund]) -> list[str]:
    """Afsnittet 'Datakontrol' til rapporten."""
    linjer = ["## Datakontrol"]
    if not fund:
        linjer.append("Ingen af tjekkene slog ud: omsætning, marginer, aktieantal og peers ser ud til at hænge sammen.\n")
        return linjer
    n = antal_advarsler(fund)
    status = "ingen advarsler" if n == 0 else ("**1 advarsel**" if n == 1 else f"**{n} advarsler**")
    linjer.append(f"Yahoo-tallene er tjekket for spring, huller og tal, der ikke passer sammen: {status}.\n")
    navn = {ADVARSEL: "**ADVARSEL**", OBS: "OBS", HAANDTERET: "Håndteret"}
    for f in fund:
        linjer.append(f"- {navn.get(f.niveau, f.niveau)} · {f.emne}: {f.tekst}")
    linjer.append("")
    return linjer
