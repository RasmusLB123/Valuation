# Værdiansættelse af aktier

Programmet regner ud, hvad en aktie er værd, og sammenligner det med kursen på børsen. Det henter tallene gratis fra Yahoo Finance, tjekker dem for fejl, regner værdien ud på to måder og skriver en rapport, der forklarer hvert tal. Alle aktier samles i et Excel-ark, der viser, hvilke der ser billige og dyre ud.

*English: A stock valuation tool in Python (FCFF-DCF, peer multiples, scenarios) built on free Yahoo Finance data, with checks that catch errors in that data before the model uses it. Code, reports and this README are in Danish.*

![Excel-oversigten med 13 aktier](docs/excel-oversigt.png)

*Excel-arket efter en kørsel den 13. december 2026. Hver række er en aktie. Kolonnen Signal siger, om aktien ser billig (KØB), dyr (SÆLG) eller rimeligt prissat (HOLD) ud, og Samlet billede kobler det med kursens retning.*

## Hvad programmet gør

1. **Henter tallene.** Kurs, regnskaber for de seneste 4-5 år og analytikernes forventninger fra Yahoo Finance.
2. **Tjekker tallene.** Gratis data har fejl. Programmet leder efter tal, der springer, mangler eller ikke passer sammen, og skriver det i rapporten (se [Datakontrol](#datakontrol-fejl-i-gratis-data)).
3. **Regner værdien ud på to måder.**
   - *DCF:* Hvor mange penge selskabet ventes at tjene de næste 10 år og derefter, og hvad de penge er værd i dag.
   - *Multipler:* Hvad aktien ville koste, hvis den blev prissat som lignende selskaber.
4. **Sammenligner med kursen.** Ligger værdien mere end 15 % over kursen, er signalet KØB. Ligger den mere end 15 % under, er det SÆLG. Ellers HOLD. Er de to metoder meget uenige, er signalet USIKKER.
5. **Skriver en rapport og opdaterer Excel-arket.** Rapporten begynder med konklusionen på almindeligt dansk og forklarer bagefter, hvor hvert tal kommer fra.

## Eksempel

```bash
python3 vaerdi.py NVDA
```

Rapporten begynder sådan ([hele rapporten](eksempler/NVDA_2026-12-13.md)):

```text
## Kort fortalt
- Modellen vurderer aktien til 159,96 USD. Kursen er 127,53 USD, så aktien ser billig ud:
  værdien er 25,4 % over kursen.
- Værdien bygger på en DCF på 143,98 (hvad de penge, selskabet ventes at tjene, er værd i dag)
  og en sammenligning med lignende selskaber på 175,95 (multipler). Modellen bruger gennemsnittet.
- Går det dårligt for selskabet (bear), er DCF-værdien 48,69. Går det godt (bull), er den 261,67.
- Datakontrol: ingen advarsler om Yahoos tal.
```

Derefter følger datakontrollen, antagelserne og hvor de kommer fra, prognosen år for år, tre scenarier, to tabeller over hvor følsom værdien er, hvilken vækst kursen forudsætter, sammenligningen med lignende selskaber og research-filens begrundelser med kilder. Hvert afsnit har en linje, der forklarer, hvad det viser.

To eksempler mere:
- [Novo Nordisk](eksempler/NOVO-B.CO_2026-12-13.md): datakontrollen fanger tre fejl i Yahoos tal (se nedenfor).
- [Boeing](eksempler/BA_2026-12-13.md): et overskud, der ikke kommer fra driften, ville få aktien til at se billig ud. Programmet opdager det og ser bort fra det.

## Sådan læser du Excel-arket

Start med kolonnerne Signal og Samlet billede. Resten forklarer, hvor sikkert signalet er.

| Kolonne | Hvad den viser |
|---|---|
| Samlet værdi | Modellens bud på, hvad aktien er værd: gennemsnittet af DCF og multipler |
| Potentiale | Hvor meget højere (eller lavere) værdien er end kursen |
| Signal | KØB, HOLD, SÆLG eller USIKKER (se ovenfor) |
| Nedside / Opside | Hvor galt og hvor godt det kan gå: værdien i det dårlige og det gode scenarie i forhold til kursen |
| Tillid | Høj, Middel eller Lav. Højere, når antagelserne er researchet, og metoderne er enige. Lavere, når datakontrollen har fundet fejl |
| Data-advarsler | Antal tal fra Yahoo, der ser forkerte ud. OK betyder ingen |
| Alder | Dage siden analysen. Bliver orange efter 60 dage, fordi kursen kan have flyttet sig siden |
| Samlet billede | Signalet koblet med kursens retning, fx "Billig, men i nedtrend". Orange betyder, at de to peger hver sin vej |

Arket har også fanerne **Track record** (har signalerne ramt?), **Diagram**, **Noter** (vurderinger og advarsler pr. selskab) og **Antagelser**, hvor alle kolonner er forklaret, og hvor du kan ændre tærskler og vægte. Arket regner om med det samme.

Track record viser, hvordan hver aktie har klaret sig siden analysen i forhold til et indeks i samme valuta. Et KØB har ramt, når aktien har slået indekset, og et SÆLG, når den er sakket bagud. Et signal bedømmes først efter 30 dage.

## Ordliste

| Ord | Betydning |
|---|---|
| Ticker | Aktiens kode på børsen, fx NVDA for Nvidia. Danske aktier ender på `.CO`, tyske på `.DE` |
| DCF | *Discounted cash flow.* Værdien af de penge, selskabet ventes at tjene, omregnet til i dag. En krone om ti år er mindre værd end en krone nu |
| Fri pengestrøm | De penge, der er tilbage, når selskabet har betalt skat og investeret i vækst |
| WACC | Det årlige afkast, investorerne kræver for at eje aktien eller låne selskabet penge. Jo højere WACC, jo mindre er fremtidens penge værd i dag |
| Terminalværdi | Værdien af alle pengestrømme efter år 10, hvor modellen antager en lav, fast vækst for altid |
| Multipler, P/E, EV/EBITDA | Prisen på et selskab i forhold til dets indtjening. P/E er kursen delt med overskuddet pr. aktie |
| Peers | De lignende selskaber, aktien sammenlignes med |
| Bear, base, bull | Et dårligt, et forventet og et godt scenarie. De vægtes 25 %, 50 % og 25 % |
| Research-fil | En fil med antagelser om ét selskab, hver med begrundelse og kilde (se [Research-filer](#research-filer)) |
| Trend, 200-dages gennemsnit | Kursens retning. Ligger kursen over gennemsnittet af de seneste 200 dage, er den på vej op |
| RSI | Et tal fra 0 til 100 for, hvor hurtigt kursen er steget eller faldet. Over 70 kaldes overkøbt, under 30 oversolgt |

## Kom i gang

Du skal have Python 3 (testet med 3.12).

```bash
python3 -m pip install -r requirements.txt   # installér de to pakker, programmet bruger
python3 vaerdi.py NVDA                       # analysér én aktie
python3 vaerdi.py NKE ADS.DE NOVO-B.CO       # analysér flere
```

Rapporterne havner i mappen `rapporter/`, og Excel-arket hedder `Vaerdiansaettelser.xlsx`. Luk arket i Excel, før du kører programmet.

Andre kommandoer:

```bash
python3 kode/historik.py                 # hent nye kurser til track record
python3 kode/teknisk.py                  # opdatér trend, RSI og støtte for alle aktier
python3 kode/oversigt.py                 # byg Excel-arket igen uden at analysere
python3 -m unittest discover -s tests    # kør testene (de kræver ikke internet)
```

Amerikanske selskaber kan få 10+ års regnskaber fra SEC EDGAR i stedet for 4-5 år fra Yahoo. SEC kræver kontaktoplysninger, så sæt `SEC_KONTAKT="navn email"` først.

## Datakontrol: fejl i gratis data

Yahoos tal har fejl, som modellen i starten brugte uden at opdage dem. Kontrollen leder efter disse fejltyper. Eksemplerne er fra Yahoos data i december 2026:

| Tjek | Eksempel |
|---|---|
| Omsætningen stiger over 50 % eller falder over 25 % på et år | Nvidia +126 % og +114 %, Micron +256 % |
| Driftsmarginen flytter sig over 10 procentpoint på et år | Boeing (engangsposter), Micron |
| Startomsætningen passer ikke med analytikernes basisår eller de seneste fire kvartaler | Novo Nordisk: 729 mia. kr. hos Yahoo mod 309 mia. hos analytikerne |
| Årsmarginen afviger fra de seneste fire kvartaler | Novo Nordisk: 17,5 % mod 42,4 % |
| Overskuddet er større end driftsresultatet, så P/E bliver misvisende | Boeing (gevinst ved frasalg), Alphabet |
| Aktieantallet passer ikke med markedsværdi og kurs | Nike, Novo, Coloplast og Alphabet, hvor Yahoo kun tæller én aktieklasse |
| Peers handles til urealistiske multipler | Microsoft: median-P/E på 124-166 blandt de automatisk valgte peers |
| Der mangler et kvartal eller et regnskabsår | Boeing (et kvartal), Coloplast (et regnskabsår) |

Hvert fund får et niveau:
- **ADVARSEL:** tallet ser forkert ud. Det tæller i kolonnen Data-advarsler og sænker Tillid.
- **OBS:** usædvanligt, men påvirker kun modellen lidt.
- **HÅNDTERET:** research-filen eller modellen tager allerede højde for det.

Programmet retter selv fejlene, når det rigtige tal er entydigt:
- Det bruger Yahoos samlede aktieantal på tværs af aktieklasser.
- Det starter fra analytikernes basisår, når årsregnskabet er et år bagud.
- Det dropper summen af de seneste fire kvartaler, når Yahoo mangler et kvartal.
- Det udelader multiplerne, når peerne handles til urealistiske priser.
- Det udelader P/E-værdien, når overskuddet ikke kommer fra driften.

Resten advarer det om, og du afgør i research-filen, hvad modellen skal bruge.

**Eksempel: Novo Nordisk.** Yahoos årsomsætning for Novo er 2,4 gange så stor som det, analytikerne og kvartalsregnskaberne viser. Uden kontrollen ville rapporten bare sige, at aktien er 112 % undervurderet. Nu står der øverst:

```text
## Kort fortalt
- Modellen vurderer aktien til 606,55 DKK. Kursen er 286,55 DKK, så aktien ser billig ud:
  værdien er 111,7 % over kursen.
  [...]
- Datakontrol: 3 advarsler om Yahoos tal. Tallene ovenfor kan derfor være forkerte.
  Læs advarslerne under Datakontrol, før du stoler på dem.

## Datakontrol
- ADVARSEL · Omsætning: Modellen starter fra omsætning 729,42 mia. (Yahoos seneste årsregnskab),
  men analytikernes basisår har omsætning 309,06 mia. og de seneste 4 kvartaler giver 333,65 mia. [...]
- ADVARSEL · Margin: Modellen bruger 17,5 % som nuværende driftsmargin, men de seneste 4 kvartaler giver 42,4 %.
- ADVARSEL · Peers: Multiplerne ser skæve ud: værdien ud fra P/E (1.133,45) er 4,0 gange kursen. [...]
  Multiplerne tæller derfor ikke med i den samlede værdi.
- Håndteret · Aktier: Yahoos aktieantal (3,33 mia.) passer ikke med markedsværdi/kurs (4,40 mia.). [...]
  Modellen bruger det samlede antal; med Yahoos tal ville værdien pr. aktie være 32,3 % for høj.
```

## Sådan virker modellen

For dem, der vil have detaljerne:

1. **Data.** yfinance henter kurs, 4-5 års regnskaber, kvartalstal, analytikerestimater og kursmål. For amerikanske selskaber kan programmet hente 10+ års regnskaber fra SEC EDGAR.
2. **Datakontrol** af Yahoos tal (se ovenfor).
3. **Antagelser.**
   - Væksten i år 1 og 2 er 75 % analytikerkonsensus og 25 % historisk og fundamental vækst (ROIC × geninvestering). Derefter aftrappes den lineært til terminalvæksten i år 10.
   - Målmarginen er halvt nuværende margin og halvt historisk gennemsnit.
   - WACC bygger på CAPM. For amerikanske aktier regresserer programmet selv beta på fem års ugentlige afkast mod S&P 500 og bruger den aktuelle 10-årige rente.
4. **DCF.** En 10-årig prognose af frie pengestrømme til hele virksomheden (FCFF).
   - Omsætning gange driftsmargin giver driftsresultatet. Efter skat trækkes geninvesteringen fra: ny omsætning divideret med omsætning pr. investeret krone.
   - I terminalværdien falder afkastet på ny kapital mod WACC.
   - Pengestrømmene diskonteres midt i året, fordi de kommer løbende.
   - Nettogæld trækkes fra virksomhedsværdien, og resten deles med antallet af aktier.
5. **Scenarier og følsomhed.** Bear, base og bull vægtes 25/50/25. To tabeller viser værdien ved andre niveauer for WACC, vækst og margin.
6. **Omvendt DCF.** Programmet finder den vækst, der får modellen til at ramme dagens kurs.
7. **Multipler.** P/E og EV/EBITDA mod medianen for fem peers, som programmet finder ud fra Yahoos branchedata, eller som står i research-filen.
   - Ser peernes multipler skæve ud (median-P/E over 60, EV/EBITDA over 40, eller en værdi over 2,5 gange kursen), tæller multiplerne ikke med.
   - Kommer overskuddet ikke fra driften, tæller P/E-værdien ikke med.
8. **Banker** får en residualindkomstmodel: bogført egenkapital plus nutidsværdien af det afkast, der ligger over egenkapitalomkostningen. Frie pengestrømme giver ikke mening for en bank.

```mermaid
flowchart LR
    A[Yahoo Finance] --> B[Datakontrol]
    B --> C[Antagelser<br/>+ research-fil]
    C --> D[DCF<br/>3 scenarier]
    C --> E[Multipler<br/>mod peers]
    D --> F[Samlet værdi<br/>og signal]
    E --> F
    F --> G[Rapport]
    F --> H[Excel-ark]
```

## Teknisk lag

Ved siden af værdiansættelsen viser Excel-arket kursens retning og stemning, så man kan se fundamental og teknisk analyse samlet. Det tekniske lag ændrer ikke signalet.

| Kolonne | Beregning |
|---|---|
| Trend | Optrend, når kursen og 50-dages gennemsnittet begge ligger over 200-dages gennemsnittet. Nedtrend, når begge ligger under. Ellers Sidelæns |
| 200-dages gns., Kurs mod 200d | Gennemsnittet af de seneste 200 lukkekurser og kursens afstand til det |
| RSI (14) | Wilders RSI over 14 dage. Grænserne for overkøbt (70) og oversolgt (30) kan ændres i fanen Antagelser |
| Nærmeste støtte, Ned til støtte | Den højeste bund under kursen de seneste to år. En bund er en dag med den laveste kurs i 10 handelsdage før og efter. Tom betyder, at kursen ligger på sit laveste niveau i perioden |

## Research-filer

Mekaniske antagelser rammer ved siden af for selskaber i særlige situationer, fx Boeing efter flere års tab eller Nvidia midt i et boom. En fil `antagelser/TICKER.json` overstyrer dem, og rapporten viser filens begrundelser og kilder. Alle felter er valgfrie, og procenter skrives som decimaltal (0.10 = 10 %).

| Felt | Betydning |
|---|---|
| `g_forloeb`, `margin_forloeb` | Vækst og driftsmargin år for år |
| `g1`, `g2`, `margin_mal`, `margin_aar` | Enklere: vækst i år 1 og 2, målmargin og antal år til den |
| `rev0`, `margin_nu`, `basis_regnskab` | Startomsætning og nuværende margin, når Yahoos tal er forkerte |
| `s2c`, `roic_term`, `g_term`, `skat` | Omsætning pr. investeret krone, langsigtet ROIC, terminalvækst og skat |
| `wacc` eller `beta`, `rf`, `rf_us`, `erp`, `kd` | Kapitalomkostningen eller dens dele |
| `aktier`, `valutakurs`, `peers` | Aktieantal, valutakurs og egne peers (liste af tickers) |
| `bear`, `bull` | Afvigelser i de to scenarier, fx `{"g_forloeb": [...]}` |
| `begrundelse`, `kilder`, `vaekst_analyse`, `vaekst_konklusion` | Tekst til rapporten |
| `"model": "bank"` | Bankmodellen, med `roe_forloeb`, `roe_term`, `udlodning` og `bvps` |

Filerne i [antagelser/](antagelser/) mærker hver påstand FAKTA (med kilde), SKØN eller BEMÆRK. Du kan skrive en research-fil i hånden eller med hjælp fra en AI-assistent. Modellen bruger kun de tal, der står i filen. [_EKSEMPEL.json](antagelser/_EKSEMPEL.json) er en skabelon.

## Projektstruktur

Projektet er ren Python med to pakker, yfinance og openpyxl. Datahentning, datakontrol, model og præsentation ligger i hver sit modul, så datakontrollen og modellens matematik kan testes uden netværk. GitHub Actions kører testene ved hvert push.

| Sti | Indhold |
|---|---|
| `vaerdi.py` | Startpunktet: finder peers, vælger model, gemmer rapporten og opdaterer Excel |
| `kode/fundamentals.py`, `kode/data.py` | Datahentning fra Yahoo Finance |
| `kode/edgar.py` | Valgfrit: lange regnskabsserier fra SEC EDGAR |
| `kode/datakontrol.py` | Tjek af Yahoos tal |
| `kode/dyb.py` | Hovedmodellen: antagelser, DCF, scenarier, omvendt DCF og rapport |
| `kode/bank.py` | Residualindkomstmodel til banker |
| `kode/analyse.py`, `kode/valuation.py` | En simpel reservemodel og rene værdiansættelsesfunktioner |
| `kode/oversigt.py`, `kode/historik.py` | Excel-arket og track record |
| `kode/teknisk.py` | Teknisk lag: trend, 200-dages gennemsnit, RSI og nærmeste støtte |
| `kode/tal.py` | Dansk talformat og små hjælpefunktioner |
| `antagelser/` | Research-filer pr. aktie |
| `eksempler/` | Eksempelrapporter |
| `docs/` | Billedet øverst i denne fil |
| `tests/` | Tests af datakontrollen, modellens matematik og det tekniske lag |

Programmet gemmer rapporterne i `rapporter/` og bygger Excel-arket ved hver kørsel. Ingen af delene ligger i repoet.

## Begrænsninger

- Yahoo Finance er en uofficiel kilde. Datakontrollen fanger fejltyperne ovenfor, men ikke alle fejl.
- Modellen læser ikke årsrapporter. Guidance, strategi, retssager og opkøb kommer kun med gennem research-filen.
- **Cykliske selskaber.** Målmarginen er et gennemsnit af nuværende og historisk margin. Det rammer ved siden af for selskaber som Micron, hvor marginen svinger fra underskud til over 40 % gennem en cyklus, og kræver en research-fil.
- **Renter uden for USA.** For DKK og EUR bruger modellen en fast risikofri rente på 3 % (medmindre research-filen angiver en anden), og den beregnede WACC kan ikke komme under 6 %. Lave WACC'er gør, at en stor del af værdien ligger i terminalværdien, så små ændringer flytter værdien meget.
- Modellen ser bort fra leasing, minoritetsinteresser, kapitalandele i andre selskaber (fx Microsofts ejerandel i OpenAI) og aktieudvandning fra aktiebaseret løn.
- Signalerne følger mekanisk af tallene. Track record har kun data fra oktober 2026 og skal have 6-12 måneder, før den siger noget om, hvorvidt modellen virker.
- Rapporterne er modelbaserede illustrationer og ikke investeringsrådgivning.
