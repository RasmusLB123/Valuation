"""Excel-oversigt over alle værdiansættelser (mørkt tema).

Hver gang du analyserer en ticker med vaerdi.py, bliver aktien lagt ind som én række i
'Vaerdiansaettelser.xlsx' (samme ticker igen = rækken opdateres). Arket sorteres efter
potentiale, så de mest undervurderede aktier står øverst.

Kolonnerne til venstre er dem, der bruges til at træffe beslutningen:
  Kurs, Samlet værdi, Potentiale, Signal (KØB / HOLD / SÆLG), Nedside (bear), Opside (bull), Tillid
  og Data-advarsler (antal Yahoo-tal, som datakontrollen ikke stoler på).
Ved siden af står det tekniske lag (se teknisk.py): Samlet billede (fx "Billig, men i nedtrend"),
  Trend, 200-dages gennemsnit, RSI og nærmeste støtte.
Detaljerne (scenarier, forudsætninger, nøgletal) står til højre, og forklaringer på arket 'Noter'.

Kræver:  python3 -m pip install openpyxl
Genopbyg filen uden at analysere noget:  python3 kode/oversigt.py
"""
from __future__ import annotations

import json
import os
from datetime import date

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties
from openpyxl.drawing.text import Font as DFont
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.dimensions import ColumnDimension

FIL = "Vaerdiansaettelser.xlsx"
LAGER = os.path.join("rapporter", "_oversigt.json")
FONT = "Arial"

# ---- farver (VS Code Dark+) ----
BG, PANEL, PANEL2, HEAD, LINE = "1E1E1E", "252526", "2D2D30", "333337", "3C3C3C"
TEXT, MUTED = "D4D4D4", "858585"
INPUT = "9CDCFE"      # værdier indlæst fra modellen
TICK = "DCDCAA"       # gul: ticker
BLUE, GREEN, RED, YEL, ORANGE = "569CD6", "4EC9B0", "F48771", "DCDCAA", "CE9178"
GREEN_BG, RED_BG, YEL_BG, ORANGE_BG = "17382E", "4A2323", "3D3B1F", "4A3420"
BAND = "0E639C"

HEADER_ROW = 8
BAND_ROW = 7
FIRST = HEADER_ROW + 1

# (gruppe, overskrift, nøgle i data / None for formel, bredde, talformat)
G1, G2, G3, G4, G5 = "BESLUTNING", "VÆRDI PR. AKTIE", "FORUDSÆTNINGER", "NØGLETAL", "METADATA"
GT = "TEKNISK"
KOLONNER = [
    (G1, "Ticker", "ticker", 11, "@"),
    (G1, "Selskab", "navn", 28, "@"),
    (G1, "Kurs", "kurs", 11, "#,##0.00"),
    (G1, "Valuta", "kurs_valuta", 7, "@"),
    (G1, "Samlet værdi", None, 13, "#,##0.00"),
    (G1, "Potentiale", None, 12, "+0.0%;-0.0%;0.0%"),
    (G1, "Signal", None, 12, "@"),
    (G1, "Nedside (bear)", None, 12, "+0%;-0%;0%"),
    (G1, "Opside (bull)", None, 12, "+0%;-0%;0%"),
    (G1, "Tillid", None, 10, "@"),
    (G1, "Data-advarsler", "data_advarsler", 10, '0;-0;"OK"'),
    (G1, "Alder", None, 8, '0" d"'),
    (GT, "Samlet billede", None, 31, "@"),
    (GT, "Trend", "tek_trend", 11, "@"),
    (GT, "200-dages gns.", "tek_sma200", 11, "#,##0.00"),
    (GT, "Kurs mod 200d", "tek_vs_200", 11, "+0.0%;-0.0%;0.0%"),
    (GT, "RSI (14)", "tek_rsi", 9, "0"),
    (GT, "Nærmeste støtte", "tek_stoette", 12, "#,##0.00"),
    (GT, "Ned til støtte", "tek_til_stoette", 11, "+0.0%;-0.0%;0.0%"),
    (G2, "Bear", "bear", 11, "#,##0.00"),
    (G2, "Base", "base", 11, "#,##0.00"),
    (G2, "Bull", "bull", 11, "#,##0.00"),
    (G2, "Vægtet DCF", None, 11, "#,##0.00"),
    (G2, "DCF-potentiale", None, 11, "+0%;-0%;0%"),
    (G2, "Multipler", "mult", 11, "#,##0.00"),
    (G2, "Metoder uenige", None, 10, "@"),
    (G3, "Kursen kræver vækst", "implied_vaekst", 12, "0.0%"),
    (G3, "Modellens vækst år 1", "startvaekst", 12, "0.0%"),
    (G3, "WACC", "wacc", 9, "0.0%"),
    (G3, "Terminal-andel", "terminal_andel", 10, "0%"),
    (G4, "P/E", "pe", 8, '0.0"x"'),
    (G4, "EV/EBITDA", "ev_ebitda", 10, '0.0"x"'),
    (G4, "Markedsværdi (mia.)", "mv_mia", 12, "#,##0.0"),
    (G4, "Analytiker-kursmål", "kursmaal", 12, "#,##0.00"),
    (G5, "Model", "model", 15, "@"),
    (G5, "Analysedato", "dato", 12, "@"),
    (G5, "Teknik-dato", "tek_dato", 12, "@"),
    (G5, "Regnskabsvaluta", "regnskab_valuta", 11, "@"),
    (G5, "Peers", "peers_txt", 32, "@"),
]
COL = {h: i + 1 for i, (_g, h, *_r) in enumerate(KOLONNER)}
LASTCOL = len(KOLONNER)


def _sortnoegle(r: dict):
    """Først aktier med klart signal (størst potentiale øverst), så usikre, til sidst dem uden data."""
    dcf, mult = r.get("scen_vaegtet"), r.get("mult")
    est = [x for x in (dcf, mult) if x is not None]
    kurs = r.get("kurs")
    if not est or not kurs or r.get("kurs_valuta") != r.get("regnskab_valuta"):
        return (2, 0.0, r["ticker"])
    uenig = (dcf is not None and mult is not None and
             (min(dcf, mult) <= 0 or max(dcf, mult) / min(dcf, mult) > 2))
    return (1 if uenig else 0, -(sum(est) / len(est) / kurs - 1), r["ticker"])


def _forbered(r: dict) -> dict:
    r = dict(r)
    mv = r.get("markedsvaerdi")
    r["mv_mia"] = mv / 1e9 if mv else None
    r["peers_txt"] = ", ".join(r.get("peers") or []) or None
    return r


def _f(color=TEXT, size=10, bold=False, italic=False):
    return Font(name=FONT, size=size, bold=bold, italic=italic, color=color)


def _fill(hex_):
    return PatternFill("solid", fgColor=hex_, bgColor=hex_)


def _dark(ws, last_row: int, last_col: int, tab: str | None = None) -> None:
    """Mørk baggrund på hele arket: eksplicitte celler i brugt område, kolonnestil resten."""
    ws.sheet_view.showGridLines = False
    if tab:
        ws.sheet_properties.tabColor = tab
    bg = _fill(BG)
    for r in range(1, last_row + 40):
        for c in range(1, last_col + 4):
            cell = ws.cell(row=r, column=c)
            cell.fill = bg
            cell.font = _f()
    for c in range(1, last_col + 4):
        letter = get_column_letter(c)
        ws.column_dimensions[letter].fill = bg
    n = last_col + 4
    cd = ColumnDimension(ws, index=get_column_letter(n), min=n, max=16384, width=9)
    cd.fill = bg
    ws.column_dimensions[get_column_letter(n)] = cd


def _rich(color=TEXT, size=1000, bold=False):
    cp = CharacterProperties(solidFill=color, sz=size, b=bold, latin=DFont(typeface=FONT))
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])


# kolonner med korte koder står i midten, i overskrift og data
MIDT = {"Valuta", "Signal", "Tillid", "Data-advarsler", "Alder", "Trend", "RSI (14)", "Metoder uenige", "Dage",
        "Ramte signalet?"}


def _just(h: str, fmt: str, wrap: bool = False, filter_: bool = False) -> Alignment:
    """Tekst til venstre, tal til højre (begge med lidt luft til kanten), korte koder i midten.

    filter_=True er overskrifter med filterknap: højrestillet tekst rykkes så langt ind, at den
    slutter før knappen i cellens højre side."""
    if h in MIDT:
        return Alignment(horizontal="center", vertical="center", wrap_text=wrap)
    hoejre = fmt != "@"
    return Alignment(horizontal="right" if hoejre else "left", vertical="center",
                     indent=3 if (hoejre and filter_) else 1, wrap_text=wrap)


# sammensatte ord, der må deles med bindestreg i en overskrift
DELING = {"Regnskabsvaluta": "Regnskabs-valuta", "Markedsværdi (mia.)": "Markeds-værdi (mia.)",
          "Analysedato": "Analyse-dato"}
FILTERKNAP = 4  # tegn, som filterknappen og lidt luft optager i en overskriftscelle


def _overskrift(h: str, bredde: float, luft: int, max_linjer: int = 3) -> tuple[str, int]:
    """Overskrift med faste linjeskift og længden af den længste linje.

    Excel bryder selv tekst efter cellens bredde uden at tage højde for filterknappen. Her deles
    overskriften i så få linjer som muligt (højst tre), hvor den længste linje plus 'luft' kan være
    i 'bredde'. Kan ingen deling det, vælges den med den korteste længste linje."""
    tekst = DELING.get(h, h)
    if len(tekst) + luft <= bredde:
        return tekst, len(tekst)
    stykker = []  # (tekst, sluttede med bindestreg)
    for ord_ in tekst.split(" "):
        dele = ord_.split("-")
        for i, d in enumerate(dele):
            stykker.append((d + "-" if i < len(dele) - 1 else d))
    n = len(stykker)
    bedst = None
    for maske in range(1 << max(n - 1, 0)):
        if bin(maske).count("1") > max_linjer - 1:
            continue
        linjer, cur = [], stykker[0]
        for i in range(1, n):
            if maske >> (i - 1) & 1:
                linjer.append(cur)
                cur = stykker[i]
            else:
                cur += stykker[i] if cur.endswith("-") else " " + stykker[i]
        linjer.append(cur)
        laengst = max(len(x) for x in linjer)
        passer = laengst + luft <= bredde
        noegle = (not passer, len(linjer) if passer else laengst, laengst)
        if bedst is None or noegle < bedst[0]:
            bedst = (noegle, linjer)
    return "\n".join(bedst[1]), max(len(x) for x in bedst[1])


def _felt(ws, c1: int, c2: int, label: str, formula, color: str, bg: str, fmt: str | None = None,
          row: int = 4, size: int = 20) -> None:
    """Nøgletalsfelt over kolonne c1-c2: etiket, stort tal, farvet bundkant og luft til venstre."""
    ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)
    ws.merge_cells(start_row=row + 1, start_column=c1, end_row=row + 1, end_column=c2)
    a, b = ws.cell(row=row, column=c1), ws.cell(row=row + 1, column=c1)
    a.value, b.value = label, formula
    a.font, b.font = _f(MUTED, 8, bold=True), _f(color, size, bold=True)
    a.alignment = Alignment(horizontal="left", vertical="bottom", indent=1)
    b.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    if fmt:
        b.number_format = fmt
    luft = Side(style="thick", color=BG)
    for ci in range(c1, c2 + 1):
        for r in (row, row + 1):
            c = ws.cell(row=r, column=ci)
            c.fill = _fill(bg)
            c.border = Border(left=luft if ci == c1 and c1 > 1 else None,
                              bottom=Side(style="medium", color=color) if r == row + 1 else None)
    ws.row_dimensions[row].height = 22
    ws.row_dimensions[row + 1].height = 36


def _bygg(records: list[dict], sti: str, hist: list | None = None, opf: dict | None = None) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Oversigt"
    an = wb.create_sheet("Antagelser")
    nt = wb.create_sheet("Noter")

    tynd = Side(style="thin", color=LINE)
    ramme = Border(bottom=tynd)
    ramme_full = Border(top=tynd, bottom=tynd, left=tynd, right=tynd)
    n = len(records)
    last = FIRST + max(n, 1) - 1

    # =============================== Antagelser ===============================
    _dark(an, 62, 4, "CE9178")
    an["A1"] = "Antagelser og forklaring"
    an["A1"].font = _f(size=16, bold=True)
    an.row_dimensions[1].height = 28
    an["A2"] = "Gule celler kan ændres. Alt på Oversigt regnes om med det samme."
    an["A2"].font = _f(MUTED)
    # Formlerne på Oversigt og Track record peger på B4-B17, så rækkenumrene må ikke flyttes.
    for r, titel in ((3, "SCENARIER"), (8, "SIGNAL"), (12, "TEKNISK LAG"), (15, "TID")):
        c = an.cell(row=r, column=1, value=titel)
        c.font = _f(BLUE, 9, bold=True)
        c.alignment = Alignment(vertical="bottom")
        an.row_dimensions[r].height = 24
    rows = [
        (4, "Sandsynlighed: Bear", 0.25, "0%", "Vægtene bruges i den vægtede DCF"),
        (5, "Sandsynlighed: Base", 0.50, "0%", None),
        (6, "Sandsynlighed: Bull", 0.25, "0%", None),
        (7, "Sum", "=SUM(B4:B6)", "0%", "Skal være 100 % (bliver rød, hvis ikke)"),
        (9, "Tærskel for KØB / SÆLG", 0.15, "0%", "KØB over +tærsklen, SÆLG under -tærsklen, ellers HOLD"),
        (10, "Vægt på DCF i samlet værdi", 0.50, "0%", "Resten er multipler"),
        (11, "Metoderne er uenige ved faktor", 2, '0.0"x"', "USIKKER, når den ene metode er mere end så mange gange den anden"),
        (13, "RSI: overkøbt over", 70, "0", "Står som (overkøbt) i Samlet billede"),
        (14, "RSI: oversolgt under", 30, "0", "Står som (oversolgt) i Samlet billede"),
        (16, "Bedøm et signal efter", 30, '0" dage"', "Før det står der 'for tidligt' i 'Ramte signalet?'"),
        (17, "En analyse er forældet efter", 60, '0" dage"', "Så bliver Alder orange på Oversigt: kør aktien igen"),
    ]
    for r, lab, val, fmt, hjaelp in rows:
        an.cell(row=r, column=1, value=lab).font = _f()
        c = an.cell(row=r, column=2, value=val)
        c.number_format = fmt
        c.border = ramme_full
        c.alignment = Alignment(horizontal="center", vertical="center")
        if r == 7:
            c.font = _f(bold=True)
        else:
            c.font = _f("1E1E1E", bold=True)
            c.fill = _fill("DCDCAA")
        if hjaelp:
            h = an.cell(row=r, column=3, value=hjaelp)
            h.font = _f(MUTED, 9)
            h.alignment = Alignment(indent=1, vertical="center")
        an.row_dimensions[r].height = 18
    an.conditional_formatting.add("B7", FormulaRule(formula=["ROUND($B$7,4)<>1"],
                                                    font=Font(name=FONT, color=RED, bold=True)))
    forklaring = [
        ("Sådan læser du arket", True),
        ("Lyseblå tal = indlæst fra Python-modellen. Hvide tal = formler, der regner i Excel.", False),
        ("Potentiale = samlet værdi / kurs - 1. Samlet værdi = vægtet DCF og multipler (vægten står ovenfor).", False),
        ("Signal: KØB hvis potentiale er over tærsklen, SÆLG hvis under minus tærsklen, ellers HOLD.", False),
        ("USIKKER erstatter signalet, når DCF og multipler er uenige. Så er gennemsnittet ikke til at stole på. Tjek DCF-potentiale og rapporten.", False),
        ("Nedside / Opside = bear- hhv. bull-værdi i forhold til kursen. Det viser, hvor galt og hvor godt det kan gå.", False),
        ("Tillid: 1 point for researchede antagelser og 1 point, når DCF og multipler er enige; 1 point trækkes fra ved", False),
        ("data-advarsler. 2 point = Høj, 1 = Middel, 0 = Lav. Den simple reservemodel er altid Lav.", False),
        ("Data-advarsler = antal Yahoo-tal, der ser forkerte ud og påvirker modellen (se 'Datakontrol' i rapporten). OK = ingen.", False),
        ("Metoder uenige = JA, når DCF og multipler ligger langt fra hinanden. Så er gennemsnittet kun vejledende:", False),
        ("kig på hver metode for sig og læs rapporten i mappen 'rapporter'.", False),
        ("Potentiale, signal, nedside og opside vises kun, når kurs og regnskab er i samme valuta (omregnes automatisk, hvis kursen kan hentes).", False),
        ("'Kursen kræver vækst' = den omsætningsvækst i år 1-2, der får basismodellen til at ramme dagens kurs.", False),
        ("'Analytiker-kursmål' er kun en reference og indgår ikke i den samlede værdi.", False),
        ("Alder = dage siden analysen. Potentiale og signal sammenligner med kursen på analysedagen, så en gammel analyse kan være forældet.", False),
        ("Teknisk lag", True),
        ("Samlet billede = signalet (Billig / Fair pris / Dyr / Usikker værdi) koblet med trenden og RSI, fx 'Billig, men i nedtrend'.", False),
        ("Orange = værdi og trend peger hver sin vej. Grøn = billig og i optrend. Rød = dyr og i nedtrend.", False),
        ("Trend: Optrend, når kursen og 50-dages gns. begge ligger over 200-dages gns. Nedtrend, når begge ligger under. Ellers Sidelæns.", False),
        ("RSI (14) = Wilders RSI over 14 dage. Over/under tærsklerne ovenfor står der (overkøbt) / (oversolgt) i Samlet billede.", False),
        ("Nærmeste støtte = højeste bund under kursen de seneste 2 år (laveste kurs i 10 handelsdage før og efter). Tom = kursen er på 2-års bund.", False),
        ("Det tekniske lag er beregnet ud fra lukkekursen på Teknik-dato. Opdatér alle aktier med 'python3 kode/teknisk.py'.", False),
        ("Teknisk analyse siger noget om kursens retning og stemning, ikke om værdien. Det ændrer ikke signalet.", False),
        ("Track record", True),
        ("Ramte signalet? = JA, når et KØB har slået indekset, eller et SÆLG er sakket bagud (efter mindst så mange dage som ovenfor).", False),
        ("HOLD og USIKKER er ikke et bud på retningen og får 'intet bud'. 'Mangler data' = kurs nu eller indeksets startkurs mangler.", False),
        ("Om data og model", True),
        ("Model '... + research' = antagelser fra antagelser/TICKER.json er brugt. 'Dyb' = kun mekanisk beregning. 'Bank' = residualindkomst. 'Simpel' = reservemodel.", False),
        ("Filen bygges om fra rapporter/_oversigt.json, hver gang du analyserer en aktie. Lav egne ændringer i en kopi.", False),
        ("Kilde: Yahoo Finance via yfinance (uofficiel, kan være mangelfuld eller forsinket).", False),
        ("Modelbaseret illustration, ikke investeringsrådgivning. Signalet er en mekanisk konsekvens af tallene, ikke en anbefaling.", False),
    ]
    r = 18
    for t, overskrift in forklaring:
        if overskrift:
            r += 1  # luft før hver overskrift
        c = an.cell(row=r, column=1, value=t)
        c.font = _f(BLUE, 9, bold=True) if overskrift else _f()
        c.alignment = Alignment(vertical="bottom" if overskrift else "center")
        an.row_dimensions[r].height = 24 if overskrift else 17
        r += 1
    an.column_dimensions["A"].width = 34
    an.column_dimensions["B"].width = 11
    an.column_dimensions["C"].width = 70

    # =============================== Oversigt ===============================
    _dark(ws, last, LASTCOL, "007ACC")
    ws["A1"] = "VÆRDIANSÆTTELSER"
    ws["A1"].font = _f(size=20, bold=True)
    ws["A2"] = (f"Opdateret {date.today().isoformat()}  ·  {n} aktier  ·  sorteret efter potentiale  ·  "
                "modelbaseret illustration, ikke investeringsrådgivning")
    ws["A2"].font = _f(MUTED)
    ws["A3"] = ("Ny her? Hver række er én aktie. Læs Signal og Samlet billede først. "
                "Alle kolonner er forklaret på fanen 'Antagelser'.")
    ws["A3"].font = _f(BLUE, 9, italic=True)
    ws.row_dimensions[1].height = 30

    L = {h: get_column_letter(i) for h, i in COL.items()}

    def rng(h):
        return f"${L[h]}${FIRST}:${L[h]}${last}"

    # ---- KPI-felter (placeret over de kolonner, de handler om) ----
    sig_rng = rng("Signal")
    stoerste = (f'=IF(COUNTIF({sig_rng},"KØB")=0,"-",IFERROR(INDEX({rng("Ticker")},MATCH('
                f'_xlfn.MAXIFS({rng("Potentiale")},{sig_rng},"KØB"),{rng("Potentiale")},0))'
                f'&"   "&TEXT(_xlfn.MAXIFS({rng("Potentiale")},{sig_rng},"KØB"),"+0%;-0%;0%"),"-"))')
    kpi = [
        ("Ticker", "Selskab", "AKTIER ANALYSERET", f"=COUNTA({rng('Ticker')})", TEXT, PANEL2),
        ("Kurs", "Samlet værdi", "KØB", f'=COUNTIF({sig_rng},"KØB")', GREEN, GREEN_BG),
        ("Potentiale", "Signal", "HOLD", f'=COUNTIF({sig_rng},"HOLD")', YEL, YEL_BG),
        ("Nedside (bear)", "Opside (bull)", "SÆLG", f'=COUNTIF({sig_rng},"SÆLG")', RED, RED_BG),
        ("Tillid", "Alder", "USIKKER", f'=COUNTIF({sig_rng},"USIKKER")', ORANGE, ORANGE_BG),
        ("Samlet billede", "Samlet billede", "STØRSTE KØBSMULIGHED", stoerste, BLUE, PANEL2),
        ("Trend", "200-dages gns.", "I OPTREND", f'=COUNTIF({rng("Trend")},"Optrend")', GREEN, PANEL2),
        ("Kurs mod 200d", "RSI (14)", "I NEDTREND", f'=COUNTIF({rng("Trend")},"Nedtrend")', RED, PANEL2),
        ("Nærmeste støtte", "Ned til støtte", "BILLIG, MEN NEDTREND",
         f'=COUNTIF({rng("Samlet billede")},"Billig, men*")', ORANGE, PANEL2),
    ]
    for h1, h2, lab, formula, col, bg in kpi:
        _felt(ws, COL[h1], COL[h2], lab, formula, col, bg)
    ws.row_dimensions[6].height = 12

    # ---- gruppebånd + overskrifter ----
    start = 1
    while start <= LASTCOL:
        g = KOLONNER[start - 1][0]
        end = start
        while end < LASTCOL and KOLONNER[end][0] == g:
            end += 1
        ws.merge_cells(start_row=BAND_ROW, start_column=start, end_row=BAND_ROW, end_column=end)
        c = ws.cell(row=BAND_ROW, column=start, value=g)
        c.font = _f("FFFFFF", 9, bold=True)
        c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        for ci in range(start, end + 1):
            ws.cell(row=BAND_ROW, column=ci).fill = _fill(BAND if g == G1 else "1D5C4F" if g == GT else HEAD)
        start = end + 1
    ws.row_dimensions[BAND_ROW].height = 18

    for i, (g, h, _k, w, _fmt) in enumerate(KOLONNER, start=1):
        luft = FILTERKNAP + (1 if h in MIDT else 0)  # centreret tekst skal have luft i begge sider
        tekst, laengst = _overskrift(h, w, luft)
        c = ws.cell(row=HEADER_ROW, column=i, value=tekst)
        c.font = _f(TEXT if g in (G1, GT) else MUTED, 9, bold=True)
        c.fill = _fill(PANEL2)
        c.alignment = _just(h, _fmt, wrap=True, filter_=True)
        c.border = Border(bottom=Side(style="medium", color=BLUE if g == G1 else GREEN if g == GT else LINE))
        # bred nok til den længste linje plus filterknappen
        ws.column_dimensions[get_column_letter(i)].width = max(w, laengst + luft)
    ws.row_dimensions[HEADER_ROW].height = 44

    # ---- data ----
    A = "Antagelser!"
    for k, rec in enumerate(sorted(records, key=_sortnoegle)):
        row = FIRST + k
        rec = _forbered(rec)
        zebra = _fill(PANEL if k % 2 == 0 else BG)
        ws.row_dimensions[row].height = 24
        for i, (g, h, key, _w, fmt) in enumerate(KOLONNER, start=1):
            c = ws.cell(row=row, column=i)
            c.fill = zebra
            c.border = ramme
            c.number_format = fmt
            c.alignment = _just(h, fmt)
            if key is not None:
                v = rec.get(key)
                c.value = v if v not in ("", []) else None
                # tal fra modellen er lyseblå; tekst er neutral, metadata dæmpet
                farve = TICK if key == "ticker" else INPUT if fmt != "@" else TEXT if key in ("navn", "tek_trend") else MUTED
                c.font = _f(farve, 10, bold=(key == "ticker"))
            else:
                c.font = _f()

        def cell(h):
            return f"{L[h]}{row}"
        bear, base_, bull = cell("Bear"), cell("Base"), cell("Bull")
        dcf, mult, samlet, pot = cell("Vægtet DCF"), cell("Multipler"), cell("Samlet værdi"), cell("Potentiale")
        kurs, kv, rv = cell("Kurs"), cell("Valuta"), cell("Regnskabsvaluta")
        uenig, model = cell("Metoder uenige"), cell("Model")
        ws[dcf] = f'=IF(COUNT({bear}:{bull})=3,{bear}*{A}$B$4+{base_}*{A}$B$5+{bull}*{A}$B$6,"")'
        ws[samlet] = (f'=IF(AND(ISNUMBER({dcf}),ISNUMBER({mult})),{dcf}*{A}$B$10+{mult}*(1-{A}$B$10),'
                      f'IF(ISNUMBER({dcf}),{dcf},IF(ISNUMBER({mult}),{mult},"")))')
        ws[pot] = f'=IF(AND(ISNUMBER({samlet}),ISNUMBER({kurs}),{kv}={rv}),{samlet}/{kurs}-1,"")'
        ws[cell("Signal")] = (f'=IF({pot}="","INGEN DATA",IF({uenig}="JA","USIKKER",'
                              f'IF({pot}>{A}$B$9,"KØB",IF({pot}<-{A}$B$9,"SÆLG","HOLD"))))')
        ws[cell("DCF-potentiale")] = (f'=IF(AND(ISNUMBER({dcf}),ISNUMBER({kurs}),{kv}={rv}),{dcf}/{kurs}-1,"")')
        ws[cell("Nedside (bear)")] = f'=IF(AND(ISNUMBER({bear}),ISNUMBER({kurs}),{kv}={rv}),{bear}/{kurs}-1,"")'
        ws[cell("Opside (bull)")] = f'=IF(AND(ISNUMBER({bull}),ISNUMBER({kurs}),{kv}={rv}),{bull}/{kurs}-1,"")'
        ws[uenig] = (f'=IF(AND(ISNUMBER({dcf}),ISNUMBER({mult})),IF(MIN({dcf},{mult})<=0,"JA",'
                     f'IF(MAX({dcf},{mult})/MIN({dcf},{mult})>{A}$B$11,"JA","nej")),"")')
        # point: research + enige metoder - data-advarsler (0-2) -> Lav / Middel / Høj
        advarsler = cell("Data-advarsler")
        ws[cell("Tillid")] = (f'=IF({samlet}="","",IF({model}="Simpel","Lav",CHOOSE(1+MAX(0,MIN(2,'
                              f'ISNUMBER(SEARCH("research",{model}))+({uenig}<>"JA")-(N({advarsler})>0))),'
                              f'"Lav","Middel","Høj")))')
        # alder: dage siden analysen
        try:
            d0 = date.fromisoformat(str(rec.get("dato")))
            ws[cell("Alder")] = f"=TODAY()-DATE({d0.year},{d0.month},{d0.day})"
        except ValueError:
            pass
        # samlet billede: værdi fra signalet + trend + RSI, fx "Billig, men i nedtrend (oversolgt)"
        sig, tr, rs = cell("Signal"), cell("Trend"), cell("RSI (14)")
        ws[cell("Samlet billede")] = (
            f'=IF(OR({sig}="INGEN DATA",{tr}=""),"",'
            f'IF({sig}="KØB","Billig",IF({sig}="SÆLG","Dyr",IF({sig}="HOLD","Fair pris","Usikker værdi")))'
            f'&IF(OR(AND({sig}="KØB",{tr}="Nedtrend"),AND({sig}="SÆLG",{tr}="Optrend")),", men ",'
            f'IF(OR(AND({sig}="KØB",{tr}="Optrend"),AND({sig}="SÆLG",{tr}="Nedtrend"))," og ",", "))'
            f'&IF({tr}="Optrend","i optrend",IF({tr}="Nedtrend","i nedtrend","uden klar trend"))'
            f'&IF(ISNUMBER({rs}),IF({rs}>{A}$B$13," (overkøbt)",IF({rs}<{A}$B$14," (oversolgt)","")),""))')
        ws[cell("Samlet billede")].font = _f(TEXT, 10, bold=True)
        # fremhævede beslutningskolonner
        ws[samlet].font = _f(TEXT, 11, bold=True)
        ws[pot].font = _f(TEXT, 11, bold=True)
        ws[cell("Signal")].font = _f(TEXT, 10, bold=True)
        ws[kurs].font = _f(INPUT, 11, bold=True)

    # ---- lodrette skillelinjer mellem kolonnegrupperne ----
    skille = Side(style="thin", color="5A5A5A")
    for i in range(2, LASTCOL + 1):
        if KOLONNER[i - 1][0] != KOLONNER[i - 2][0]:
            for r in range(BAND_ROW, last + 1):
                c = ws.cell(row=r, column=i)
                c.border = Border(left=skille, bottom=c.border.bottom)

    # ---- betinget formatering ----
    sc, pc, tc, uc = L["Signal"], L["Potentiale"], L["Tillid"], L["Metoder uenige"]
    f0 = FIRST

    def cf(rng_, formula, fill=None, color=None, bold=True):
        ws.conditional_formatting.add(rng_, FormulaRule(
            formula=[formula], fill=_fill(fill) if fill else None,
            font=Font(name=FONT, color=color, bold=bold) if color else None))

    cf(f"{sc}{f0}:{sc}{last}", f'${sc}{f0}="KØB"', GREEN_BG, GREEN)
    cf(f"{sc}{f0}:{sc}{last}", f'${sc}{f0}="SÆLG"', RED_BG, RED)
    cf(f"{sc}{f0}:{sc}{last}", f'${sc}{f0}="HOLD"', YEL_BG, YEL)
    cf(f"{sc}{f0}:{sc}{last}", f'${sc}{f0}="USIKKER"', ORANGE_BG, ORANGE)
    cf(f"{sc}{f0}:{sc}{last}", f'${sc}{f0}="INGEN DATA"', None, MUTED, False)
    dc = L["DCF-potentiale"]
    cf(f"{dc}{f0}:{dc}{last}", f"AND(ISNUMBER(${dc}{f0}),${dc}{f0}>{A}$B$9)", None, GREEN)
    cf(f"{dc}{f0}:{dc}{last}", f"AND(ISNUMBER(${dc}{f0}),${dc}{f0}<-{A}$B$9)", None, RED)
    cf(f"{pc}{f0}:{pc}{last}", f"AND(ISNUMBER(${pc}{f0}),${pc}{f0}>{A}$B$9)", None, GREEN)
    cf(f"{pc}{f0}:{pc}{last}", f"AND(ISNUMBER(${pc}{f0}),${pc}{f0}<-{A}$B$9)", None, RED)
    cf(f"{pc}{f0}:{pc}{last}", f"ISNUMBER(${pc}{f0})", None, YEL)
    cf(f"{tc}{f0}:{tc}{last}", f'${tc}{f0}="Høj"', None, GREEN)
    cf(f"{tc}{f0}:{tc}{last}", f'${tc}{f0}="Middel"', None, YEL)
    cf(f"{tc}{f0}:{tc}{last}", f'${tc}{f0}="Lav"', None, RED)
    cf(f"{uc}{f0}:{uc}{last}", f'${uc}{f0}="JA"', None, ORANGE)
    ac = L["Data-advarsler"]
    cf(f"{ac}{f0}:{ac}{last}", f"AND(ISNUMBER(${ac}{f0}),${ac}{f0}>0)", ORANGE_BG, ORANGE)
    cf(f"{ac}{f0}:{ac}{last}", f"AND(ISNUMBER(${ac}{f0}),${ac}{f0}=0)", None, GREEN, False)
    alc = L["Alder"]
    cf(f"{alc}{f0}:{alc}{last}", f"AND(ISNUMBER(${alc}{f0}),${alc}{f0}>{A}$B$17)", ORANGE_BG, ORANGE)
    cf(f"{alc}{f0}:{alc}{last}", f"ISNUMBER(${alc}{f0})", None, MUTED, False)
    # teknisk lag: enighed = grøn/rød, modstrid ("men") = orange
    bc, trc, rc = L["Samlet billede"], L["Trend"], L["RSI (14)"]
    cf(f"{bc}{f0}:{bc}{last}", f'ISNUMBER(SEARCH(", men ",${bc}{f0}))', ORANGE_BG, ORANGE)
    cf(f"{bc}{f0}:{bc}{last}", f'LEFT(${bc}{f0},19)="Billig og i optrend"', GREEN_BG, GREEN)
    cf(f"{bc}{f0}:{bc}{last}", f'LEFT(${bc}{f0},17)="Dyr og i nedtrend"', RED_BG, RED)
    cf(f"{trc}{f0}:{trc}{last}", f'${trc}{f0}="Optrend"', None, GREEN)
    cf(f"{trc}{f0}:{trc}{last}", f'${trc}{f0}="Nedtrend"', None, RED)
    cf(f"{trc}{f0}:{trc}{last}", f'${trc}{f0}="Sidelæns"', None, YEL)
    cf(f"{rc}{f0}:{rc}{last}", f"AND(ISNUMBER(${rc}{f0}),${rc}{f0}>{A}$B$13)", None, RED)
    cf(f"{rc}{f0}:{rc}{last}", f"AND(ISNUMBER(${rc}{f0}),${rc}{f0}<{A}$B$14)", None, GREEN)
    # fortegn: plus = grøn, minus = rød
    for h in ("Kurs mod 200d", "Nedside (bear)", "Opside (bull)"):
        x = L[h]
        cf(f"{x}{f0}:{x}{last}", f"AND(ISNUMBER(${x}{f0}),${x}{f0}>0)", None, GREEN, False)
        cf(f"{x}{f0}:{x}{last}", f"AND(ISNUMBER(${x}{f0}),${x}{f0}<0)", None, RED, False)

    ws.freeze_panes = ws.cell(row=FIRST, column=3)
    ws.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(LASTCOL)}{last}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    # fodnote under tabellen
    ws.cell(row=last + 2, column=1,
            value="Signalet er en mekanisk følge af tallene (potentiale mod tærskel på arket 'Antagelser'). "
                  "Læs altid rapporten i 'rapporter' og tjek Tillid og 'Metoder uenige', før du handler.").font = _f(MUTED, 9, italic=True)

    # =============================== Noter ===============================
    last_n = 3 + max(n, 1)
    _dark(nt, last_n, 5, "DCDCAA")
    nt["A1"] = "Noter og vækstvurdering pr. selskab"
    nt["A1"].font = _f(size=16, bold=True)
    nt.row_dimensions[1].height = 28
    nt["A2"] = "Vækstvurderingen kommer fra research-filen, advarslerne fra datakontrollen. Hele forklaringen står i rapporten."
    nt["A2"].font = _f(MUTED)
    for i, (h, w) in enumerate([("Ticker", 11), ("Selskab", 24), ("Model", 15), ("Min vækstvurdering (research)", 70),
                                ("Advarsler og datakvalitet", 90)], start=1):
        c = nt.cell(row=3, column=i, value=h)
        c.font = _f(TEXT, 9, bold=True)
        c.fill = _fill(PANEL2)
        c.alignment = Alignment(vertical="center", indent=1)
        c.border = Border(bottom=Side(style="medium", color=BLUE))
        nt.column_dimensions[get_column_letter(i)].width = w
    nt.row_dimensions[3].height = 26
    for k, rec in enumerate(sorted(records, key=_sortnoegle)):
        row = 4 + k
        vaekst = rec.get("vaekst_konklusion") or "Ingen research-fil: væksten er kun en mekanisk blanding af konsensus og historik."
        kontrol = [f"{f.get('niveau')} ({f.get('emne')}): {f.get('tekst')}" for f in (rec.get("datakontrol") or [])]
        advar = "\n".join("• " + x for x in kontrol + list(rec.get("noter") or [])) or "-"
        vals = [rec["ticker"], rec.get("navn"), rec.get("model"), vaekst, advar]
        for i, v in enumerate(vals, start=1):
            c = nt.cell(row=row, column=i, value=v)
            c.font = _f(TICK if i == 1 else MUTED if i in (3, 5) else TEXT, 10, bold=(i == 1))
            c.fill = _fill(PANEL if k % 2 == 0 else BG)
            c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left", indent=1)
            c.border = Border(bottom=Side(style="thin", color=LINE))
        lines = max(len(vaekst) / 78, sum(len(x) // 100 + 1 for x in advar.split("\n")), 1)
        nt.row_dimensions[row].height = min(400, max(30, 14 * lines + 8))
    nt.freeze_panes = "B4"

    # =============================== Diagram ===============================
    if records:
        ch = wb.create_sheet("Diagram")
        _dark(ch, 40, 20, "4EC9B0")
        ch["A1"] = "Fra bear til bull: hvor galt og hvor godt kan det gå, i forhold til kursen?"
        ch["A1"].font = _f(size=14, bold=True)
        ch["A2"] = "Kun aktier, hvor kurs og regnskab er i samme valuta. Blå = samlet potentiale."
        ch["A2"].font = _f(MUTED)
        chart = BarChart()
        chart.type = "bar"
        chart.grouping = "clustered"
        chart.legend.position = "b"
        chart.legend.txPr = _rich()
        chart.height = max(8, 2.0 * n + 5)
        chart.width = 26
        chart.title = None
        cats = Reference(ws, min_col=1, min_row=FIRST, max_row=last)
        for h, color in (("Nedside (bear)", RED), ("Potentiale", BLUE), ("Opside (bull)", GREEN)):
            ref = Reference(ws, min_col=COL[h], min_row=FIRST, max_row=last)
            chart.add_data(ref, titles_from_data=False)
            s = chart.series[-1]
            s.tx = SeriesLabel(v=h)
            s.graphicalProperties.solidFill = color
            s.graphicalProperties.line.solidFill = color
            s.invertIfNegative = False
        chart.set_categories(cats)
        chart.x_axis.scaling.orientation = "maxMin"
        chart.x_axis.tickLblPos = "low"
        chart.x_axis.delete = False
        chart.y_axis.delete = False
        chart.y_axis.number_format = "0%"
        chart.x_axis.txPr = _rich(size=1000, bold=True)
        chart.y_axis.txPr = _rich()
        chart.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill=LINE))
        chart.x_axis.spPr = GraphicalProperties(ln=LineProperties(solidFill=MUTED))
        chart.y_axis.spPr = GraphicalProperties(ln=LineProperties(solidFill=LINE))
        chart.graphical_properties = GraphicalProperties(solidFill=BG, ln=LineProperties(solidFill=BG))
        chart.plot_area.graphicalProperties = GraphicalProperties(solidFill=PANEL)
        ch.add_chart(chart, "A4")

    _track(wb, hist or [], opf or {})
    order = [x for x in ("Oversigt", "Track record", "Diagram", "Noter", "Antagelser") if x in wb.sheetnames]
    wb._sheets = [wb[x] for x in order]
    wb.active = 0
    wb.save(sti)


def _indeksnavn(sym):
    try:
        import historik
        return historik.INDEKS_NAVN.get(sym, sym)
    except Exception:
        return sym


def _track(wb, hist: list, opf: dict) -> None:
    """Fanen 'Track record': hvad sagde modellen, og hvad er der sket med kursen siden?"""
    ws = wb.create_sheet("Track record")
    n = len(hist)
    last = 9 + max(n, 1) - 1
    _dark(ws, last, 14, "C586C0")
    ws["A1"] = "TRACK RECORD"
    ws["A1"].font = _f(size=20, bold=True)
    ws["A2"] = ("Hvert signal er et fotografi af analysedagen. Kursen nu hentes med 'python3 kode/historik.py' "
                "eller når du analyserer aktien igen.")
    ws["A2"].font = _f(MUTED)
    ws.row_dimensions[1].height = 30
    kurser, indeks = opf.get("kurser", {}), opf.get("indeks", {})
    if opf.get("hentet"):
        ws["A3"] = f"Kurser sidst hentet: {opf['hentet']}"
        ws["A3"].font = _f(MUTED, 9)

    heads = [("Dato", 11, "@"), ("Ticker", 11, "@"), ("Selskab", 22, "@"), ("Signal", 11, "@"),
             ("Kurs ved analyse", 12, "#,##0.00"), ("Valuta", 8, "@"), ("Modelværdi", 12, "#,##0.00"),
             ("Potentiale ved analyse", 12, "+0.0%;-0.0%;0.0%"), ("Kurs nu", 12, "#,##0.00"),
             ("Afkast siden", 11, "+0.0%;-0.0%;0.0%"), ("Indeks", 18, "@"),
             ("Indeksafkast", 11, "+0.0%;-0.0%;0.0%"), ("Over/under indeks", 12, "+0.0%;-0.0%;0.0%"),
             ("Dage", 7, "0"), ("Ramte signalet?", 13, "General")]
    C = {h: get_column_letter(i) for i, (h, _w, _f_) in enumerate(heads, start=1)}
    for i, (h, w, fmt) in enumerate(heads, start=1):
        c = ws.cell(row=8, column=i, value=h)
        c.font = _f(TEXT, 9, bold=True)
        c.fill = _fill(PANEL2)
        c.alignment = _just(h, fmt, wrap=True)
        c.border = Border(bottom=Side(style="medium", color=BLUE))
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[8].height = 36

    def rg(h):
        return f"${C[h]}$9:${C[h]}${last}"

    # ---- nøgletal øverst (formler) ----
    pct = "+0.0%;-0.0%;0.0%"
    ramt = rg("Ramte signalet?")
    felter = [
        ("Dato", "Ticker", "SIGNALER GEMT", f'=COUNTA({rg("Ticker")})', BLUE, "0"),
        ("Selskab", "Signal", "GNS. AFKAST: KØB", f'=IFERROR(AVERAGEIF({rg("Signal")},"KØB",{rg("Afkast siden")}),"-")', GREEN, pct),
        ("Kurs ved analyse", "Modelværdi", "GNS. AFKAST: SÆLG", f'=IFERROR(AVERAGEIF({rg("Signal")},"SÆLG",{rg("Afkast siden")}),"-")', RED, pct),
        ("Potentiale ved analyse", "Afkast siden", "KØB MOD INDEKS",
         f'=IFERROR(AVERAGEIF({rg("Signal")},"KØB",{rg("Over/under indeks")}),"-")', GREEN, pct),
        ("Indeks", "Indeksafkast", "SÆLG MOD INDEKS",
         f'=IFERROR(AVERAGEIF({rg("Signal")},"SÆLG",{rg("Over/under indeks")}),"-")', RED, pct),
        ("Over/under indeks", "Ramte signalet?", "RAMTE SIGNALER",
         f'=IFERROR(COUNTIF({ramt},"JA")/(COUNTIF({ramt},"JA")+COUNTIF({ramt},"NEJ")),"-")', YEL, "0%"),
    ]
    idx = {h: i for i, (h, _w, _f_) in enumerate(heads, start=1)}
    for h1, h2, lab, formula, col, fmt in felter:
        _felt(ws, idx[h1], idx[h2], lab, formula, col, PANEL, fmt, size=18)
    ws.row_dimensions[6].height = 20
    ws["A6"] = ("Gennemsnit er kun et fingerpeg: få aktier og kort tid siger meget lidt. "
                "Et godt signal er KØB, der slår indekset, eller SÆLG, der halter bagud.")
    ws["A6"].font = _f(MUTED, 9, italic=True)

    ramme = Border(bottom=Side(style="thin", color=LINE))
    for k, p in enumerate(hist):
        r = 9 + k
        ws.row_dimensions[r].height = 22
        zebra = _fill(PANEL if k % 2 == 0 else BG)
        for ci in range(1, len(heads) + 1):
            c = ws.cell(row=r, column=ci)
            c.fill, c.border = zebra, ramme
            c.font = _f()
            c.number_format = heads[ci - 1][2]
            c.alignment = _just(heads[ci - 1][0], heads[ci - 1][2])
        vals = {"Dato": p["dato"], "Ticker": p["ticker"], "Selskab": p.get("navn"), "Signal": p.get("signal"),
                "Kurs ved analyse": p.get("kurs"), "Valuta": p.get("valuta"), "Modelværdi": p.get("vaerdi"),
                "Potentiale ved analyse": p.get("potentiale"), "Kurs nu": kurser.get(p["ticker"]),
                "Indeks": _indeksnavn(p.get("indeks"))}
        for h, v in vals.items():
            c = ws[f"{C[h]}{r}"]
            c.value = v
            c.font = _f(TICK if h == "Ticker" else INPUT, 10, bold=(h == "Ticker"))
        a0, nu = f'{C["Kurs ved analyse"]}{r}', f'{C["Kurs nu"]}{r}'
        i0, i1 = p.get("indeks_start"), indeks.get(p.get("indeks"))
        ws[f"{C['Afkast siden']}{r}"] = f'=IF(AND(ISNUMBER({a0}),ISNUMBER({nu})),{nu}/{a0}-1,"")'
        if i0 and i1:
            ws[f"{C['Indeksafkast']}{r}"] = f"={i1}/{i0}-1"
        ws[f"{C['Over/under indeks']}{r}"] = (f'=IF(AND(ISNUMBER({C["Afkast siden"]}{r}),ISNUMBER({C["Indeksafkast"]}{r})),'
                                              f'{C["Afkast siden"]}{r}-{C["Indeksafkast"]}{r},"")')
        try:
            d0 = date.fromisoformat(p["dato"])
            ws[f"{C['Dage']}{r}"] = f"=TODAY()-DATE({d0.year},{d0.month},{d0.day})"
        except ValueError:
            pass
        sg, af, ia = f'{C["Signal"]}{r}', f'{C["Afkast siden"]}{r}', f'{C["Over/under indeks"]}{r}'
        # KØB rammer, når aktien slår indekset; SÆLG, når den halter bagud. Først efter Antagelser!B16 dage.
        dage = f'{C["Dage"]}{r}'
        ramt = ws[f"{C['Ramte signalet?']}{r}"]
        ramt.value = (f'=IF(NOT(ISNUMBER({ia})),"mangler data",IF({dage}<Antagelser!$B$16,"for tidligt",'
                      f'IF({sg}="KØB",IF({ia}>0,"JA","NEJ"),IF({sg}="SÆLG",IF({ia}<0,"JA","NEJ"),"intet bud"))))')
        ramt.font = _f(MUTED)

    if n == 0:
        ws["A9"] = "Ingen analyser gemt endnu. Kør python3 vaerdi.py TICKER, så dukker første række op."
        ws["A9"].font = _f(MUTED, 10, italic=True)
    else:
        def cf(ref, formula, bg, fg):
            ws.conditional_formatting.add(ref, FormulaRule(
                formula=[formula], font=Font(name=FONT, color=fg, bold=True),
                fill=_fill(bg) if bg else None, stopIfTrue=False))
        s_ = C["Signal"]
        cf(f"{s_}9:{s_}{last}", f'${s_}9="KØB"', GREEN_BG, GREEN)
        cf(f"{s_}9:{s_}{last}", f'${s_}9="SÆLG"', RED_BG, RED)
        cf(f"{s_}9:{s_}{last}", f'${s_}9="HOLD"', YEL_BG, YEL)
        cf(f"{s_}9:{s_}{last}", f'${s_}9="USIKKER"', ORANGE_BG, ORANGE)
        for h in ("Afkast siden", "Over/under indeks"):
            x = C[h]
            cf(f"{x}9:{x}{last}", f"AND(ISNUMBER(${x}9),${x}9>0)", None, GREEN)
            cf(f"{x}9:{x}{last}", f"AND(ISNUMBER(${x}9),${x}9<0)", None, RED)
        q = C["Ramte signalet?"]
        cf(f"{q}9:{q}{last}", f'${q}9="JA"', GREEN_BG, GREEN)
        cf(f"{q}9:{q}{last}", f'${q}9="NEJ"', RED_BG, RED)
    ws.freeze_panes = "C9"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.cell(row=last + 2, column=1,
            value=("Rent kursafkast uden udbytte. Indeks: S&P 500 for USD, OMX C25 for DKK, Euro Stoxx 50 for EUR, "
                   "Hang Seng for HKD (kursen i aktiens egen valuta mod et indeks i samme valuta). "
                   "Under 6-12 måneder og med få aktier er et resultat ikke bevis for, at modellen virker.")
            ).font = _f(MUTED, 9, italic=True)


def opdater(res: dict | None, mappe: str) -> str:
    """Læg/opdatér en aktie i oversigten og gem Excel-filen. Returnerer filens sti."""
    lager = os.path.join(mappe, LAGER)
    os.makedirs(os.path.dirname(lager), exist_ok=True)
    gemt: dict = {}
    if os.path.exists(lager):
        try:
            with open(lager, encoding="utf-8") as fh:
                gemt = json.load(fh)
        except (OSError, ValueError):
            gemt = {}
    if res:
        gemt[res["ticker"]] = res
        with open(lager, "w", encoding="utf-8") as fh:
            json.dump(gemt, fh, ensure_ascii=False, indent=1)
    hist, opf = [], {}
    try:
        import historik
        if res:
            historik.log(res, mappe)
        hist = historik._laes(os.path.join(mappe, historik.HISTORIK), [])
        opf = historik._laes(os.path.join(mappe, historik.OPFOELG), {})
    except Exception:
        pass  # track record må aldrig vælte selve oversigten
    sti = os.path.join(mappe, FIL)
    try:
        _bygg(list(gemt.values()), sti, hist, opf)
    except PermissionError:
        raise PermissionError(
            f"Kan ikke gemme {FIL}. Luk filen i Excel og kør 'python3 kode/oversigt.py' for at opdatere den. "
            "Din analyse er gemt og kommer med."
        )
    return sti


if __name__ == "__main__":
    her = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print("Excel opdateret:", opdater(None, her))
