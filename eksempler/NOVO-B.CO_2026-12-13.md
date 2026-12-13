# Værdiansættelse (dyb model): Novo Nordisk A/S (NOVO-B.CO)
*Dato: 2026-12-13 · Modelbaseret illustration, ikke investeringsrådgivning.*

## Kort fortalt
- Modellen vurderer aktien til **606,55 DKK**. Kursen er 286,55 DKK, så aktien ser **billig** ud: værdien er 111,7 % over kursen.
- Værdien bygger på en DCF på 606,55 (hvad de penge, selskabet ventes at tjene, er værd i dag).
- Går det dårligt for selskabet (bear), er DCF-værdien 338,84. Går det godt (bull), er den 835,26.
- Datakontrol: **3 advarsler** om Yahoos tal. Tallene ovenfor kan derfor være forkerte. Læs advarslerne under Datakontrol, før du stoler på dem.

## Overblik
- Branche: Healthcare / Drug Manufacturers - General
- Kurs: 286,55 DKK · Markedsværdi: 1.261,98 mia.
- P/E: 11,3 · EV/EBITDA: 7,4
- Omsætning (seneste år): 729,42 mia. DKK · Nettogæld: 88,13 mia.

## Datakontrol
Yahoo-tallene er tjekket for spring, huller og tal, der ikke passer sammen: **3 advarsler**.

- **ADVARSEL** · Omsætning: Modellen starter fra omsætning 729,42 mia. (Yahoos seneste årsregnskab), men analytikernes basisår har omsætning 309,06 mia. og de seneste 4 kvartaler giver 333,65 mia. Tjek basisåret, og angiv evt. 'rev0' og 'margin_nu' i research-filen.
- **ADVARSEL** · Margin: Modellen bruger 17,5 % som nuværende driftsmargin, men de seneste 4 kvartaler giver 42,4 %. Angiv evt. 'margin_nu' i research-filen.
- **ADVARSEL** · Peers: Multiplerne ser skæve ud: værdien ud fra P/E (1.133,45) er 4,0 gange kursen. Peers er valgt automatisk ud fra Yahoos branche og er måske ikke sammenlignelige, eller selskabets indtjening er unormal lige nu. Multiplerne tæller derfor ikke med i den samlede værdi. Angiv evt. egne 'peers' i research-filen, og vurder DCF'en for sig.
- Håndteret · Aktier: Yahoos aktieantal (3,33 mia.) passer ikke med markedsværdi/kurs (4,40 mia.). Typisk tæller Yahoo kun én aktieklasse (fx kun B-aktierne) eller de underliggende aktier bag en ADR. Modellen bruger det samlede antal; med Yahoos tal ville værdien pr. aktie være 32,3 % for høj. Angiv 'aktier' i research-filen, hvis det er forkert.

## Datagrundlag
*Hvor tallene kommer fra.*

- Regnskaber: yfinance (4 regnskabsår)
- Analytikernes forventede omsætningsvækst: 0,7 % i indeværende regnskabsår og 1,5 % næste år (28 analytikere)
- Analytikernes kursmål: gns. 297,74 (3,9 % ift. kurs), interval 221,00 - 448,00
- Beta: 0,50 (Yahoo, 5 år månedligt) · Risikofri rente: 3,0 % (standard 3,0 %)

## Antagelser og hvordan de er fundet
*De tal, modellen regner med, og hvor hvert tal kommer fra.*

| Parameter | Værdi | Sådan er den fundet |
|---|---|---|
| Vækst år 1 | 5,1 % | 75 % analytikerkonsensus (omsætning) + 25 % historik/fundamental |
| Vækst år 2 | 5,7 % | samme metode, næste regnskabsår |
| Vækst aftrappes til (år 10) | 2,5 % | lineært fra år 3; terminalvækst = min(2,5 %, risikofri rente) |
| Komponenter | konsensus 0,7 % · historik 17,0 % · fundamental 21,4 % | historik = CAGR op til 5 år; fundamental = ROIC × netto-geninvestering |
| Driftsmargin nu | 17,5 % | seneste regnskabsår |
| Historisk gennemsnitsmargin | 17,4 % | 4 år |
| Målmargin (om 5 år) | 17,5 % | halvt nuværende, halvt historisk gennemsnit (mean reversion) |
| Skat | 20,7 % | effektiv skat, gennemsnit af 3 år |
| Omsætning pr. investeret krone | 2,07 | omsætning / investeret kapital (352,28 mia.) |
| ROIC nu / i terminalperioden | 28,7 % / 11,7 % | overnormalt afkast aftager 75 % |
| Egenkapitalomkostning | 5,5 % | rf 3,0 % + beta 0,50 × præmie 5,0 % |
| Gældsrente før skat | 4,0 % | rentekostning / gæld (afgrænset) |
| **WACC** | **6,0 %** | vægtet efter markedsværdi 1.261,98 mia. og gæld 134,48 mia. (afgrænset til 6-13 %) |

## Prognose, basis-scenarie
*Modellens bud på de næste 10 år. Fri pengestrøm er de penge, der er tilbage, når selskabet har betalt skat og investeret i vækst.*

| År | Omsætning | Vækst | EBIT-margin | EBIT | Fri pengestrøm (FCFF) |
|---|---|---|---|---|---|
| 1 | 766,40 mia. | 5,1 % | 17,5 % | 134,06 mia. | 88,41 mia. |
| 2 | 809,79 mia. | 5,7 % | 17,5 % | 141,57 mia. | 91,27 mia. |
| 3 | 852,44 mia. | 5,3 % | 17,5 % | 148,95 mia. | 97,47 mia. |
| 5 | 933,98 mia. | 4,5 % | 17,5 % | 163,02 mia. | 109,90 mia. |
| 7 | 1.007,93 mia. | 3,7 % | 17,5 % | 175,92 mia. | 122,15 mia. |
| 10 | 1.098,01 mia. | 2,5 % | 17,5 % | 191,65 mia. | 138,99 mia. |

## Værdiansættelse
*Tre scenarier: dårligt (bear), forventet (base) og godt (bull). WACC er det årlige afkast, investorerne kræver. Jo højere WACC, jo mindre er fremtidens penge værd i dag.*

| Scenarie | Sandsynlighed | Startvækst | Målmargin | WACC | Værdi pr. aktie |
|---|---|---|---|---|---|
| Bear | 25,0 % | 2,5 % | 15,7 % | 7,0 % | 338,84 |
| Base | 50,0 % | 5,1 % | 17,5 % | 6,0 % | 626,05 |
| Bull | 25,0 % | 6,6 % | 17,5 % | 5,5 % | 835,26 |

**Sandsynlighedsvægtet værdi: 606,55** · 70,7 % af basisværdien ligger i terminalværdien

### Følsomhed 1: WACC og terminalvækst (basis)
*Hvor meget værdien flytter sig, hvis antagelserne er lidt forkerte. Terminalvækst er den vækst, modellen antager for altid efter år 10.*

| WACC \ terminalvækst | 2,0 % | 2,5 % | 3,0 % |
|---|---|---|---|
| 5,0 % | 777,27 | 878,05 | 1.027,32 |
| 6,0 % | 579,85 | 626,05 | 686,48 |
| 7,0 % | 461,28 | 485,76 | 515,55 |

### Følsomhed 2: vækst og målmargin (basis)
| Vækst \ målmargin | 12,5 % | 17,5 % | 22,5 % |
|---|---|---|---|
| 2,1 % (år 1) | 394,22 | 549,60 | 704,99 |
| 5,1 % (år 1) | 445,40 | 626,05 | 806,70 |
| 8,1 % (år 1) | 503,54 | 712,96 | 922,38 |

## Hvad forudsætter kursen?
*Regnestykket baglæns: hvilken vækst skal selskabet levere, for at dagens kurs er rimelig?*

Kursen kan ikke forklares med nogen startvækst mellem -10 % og 80 % i denne model.

## Vækstanalyse: alle kilder side om side
*De forskellige bud på væksten side om side.*

| Kilde | År 1 | År 2 | Type / kommentar |
|---|---|---|---|
| Analytikerkonsensus (Yahoo) | 0,7 % | 1,5 % | mekanisk |
| Historisk CAGR (op til 5 år) | 17,0 % | - | mekanisk |
| Fundamental (ROIC x geninvestering) | 21,4 % | - | mekanisk |
| **Modellens base-antagelse** | 5,1 % | 5,7 % | mekanisk blanding |

**OBS: Ingen research-fil for denne aktie.** Væksten er kun en mekanisk blanding af konsensus og historik. Lav antagelser/NOVO-B.CO.json (se _EKSEMPEL.json) for at sætte vækst og margin ud fra selskabets egne forhold.

## Multipler (peers)
*Sammenligning med lignende selskaber (peers): hvad ville aktien koste, hvis den blev prissat som dem? P/E er kursen i forhold til overskuddet pr. aktie. EV/EBITDA er virksomhedens samlede værdi i forhold til driftsindtjeningen før afskrivninger.*

Peers: LLY, JNJ, ABBV, MRK, AMGN · medianer: P/E 44,6, EV/EBITDA 18,4 (5 af 5 med data)
- Værdi ud fra P/E: 1.133,45
- Værdi ud fra EV/EBITDA: 577,31
- **Gennemsnit: 855,38**

## Samlet vurdering
- Værdi pr. aktie: **606,55 DKK**
- Multiplerne (855,38) er udeladt, fordi peernes multipler ser skæve ud (se Datakontrol). Værdien bygger kun på DCF'en.
- Kurs: 286,55 DKK → potentiale 111,7 %. Kursen ligger **under modellens værdi**.

## Datakvalitet og forbehold
- Risikofri rente for DKK er skønnet til 3,0 %. Angiv den selv med 'rf' i antagelser/NOVO-B.CO.json.
- Gæld og kontanter er fra seneste kvartalsbalance (2026-09-30).
- Multiplerne (855,38) er udeladt, fordi peernes multipler ser skæve ud (se Datakontrol). Værdien bygger kun på DCF'en.
- Data kommer fra Yahoo Finance (uofficiel, kan være mangelfuld eller forsinket).
- Analytikernes tal afspejler ofte allerede markedets forventninger, så de trækker modellen mod kursen.
- Modellen ser ikke tekst i årsrapporter (guidance, strategi, retssager, opkøb). Det kan research-filen dække.
- Leasing, minoritetsinteresser og aktieudvandning er ikke modelleret.
- Banker, forsikring og selskaber med negativ driftsmargin egner sig dårligt.