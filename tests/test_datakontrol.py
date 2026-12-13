"""Tests af datakontrollen med tal fra rigtige tilfælde (Yahoo Finance, december 2026). Ingen netværk.

Kør:  python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kode"))

import datakontrol as dk  # noqa: E402
from datakontrol import ADVARSEL, HAANDTERET, OBS  # noqa: E402

NVDA_AAR = ["2026-01-31", "2025-01-31", "2024-01-31", "2023-01-31"]
NVDA_OMS = [215.94e9, 130.5e9, 60.92e9, 26.97e9]
NVDA_MARGIN = [0.604, 0.624, 0.541, 0.207]
BA_AAR = ["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"]
BA_MARGIN = [-0.061, -0.163, -0.011, -0.053]


class Omsaetningsspring(unittest.TestCase):
    def test_nvidia_springer_og_giver_advarsel(self):
        f = dk.omsaetningsspring(NVDA_AAR, NVDA_OMS, cagr=1.0, vaekst_fra_research=False)
        self.assertEqual(f.niveau, ADVARSEL)
        self.assertIn("+125,9 % (2023 → 2024)", f.tekst)
        self.assertIn("+65,5 % (2025 → 2026)", f.tekst)
        self.assertIn("CAGR 100,0 %", f.tekst)

    def test_research_vaekst_haandterer_springet(self):
        f = dk.omsaetningsspring(NVDA_AAR, NVDA_OMS, cagr=1.0, vaekst_fra_research=True)
        self.assertEqual(f.niveau, HAANDTERET)

    def test_stabil_vaekst_er_ok(self):
        msft = [331.84e9, 281.72e9, 245.12e9, 211.91e9]
        self.assertIsNone(dk.omsaetningsspring(BA_AAR, msft, cagr=0.16, vaekst_fra_research=False))

    def test_stort_fald_fanges(self):
        f = dk.omsaetningsspring(["2023-12-31", "2022-12-31"], [51.1e9, 81.5e9], cagr=None, vaekst_fra_research=False)
        self.assertIn("-37,3 %", f.tekst)
        self.assertEqual(f.niveau, OBS)  # for få år til, at historikken indgår i modellen


class Marginsving(unittest.TestCase):
    def test_boeing_engangsposter_giver_advarsel(self):
        f = dk.marginsving(BA_AAR, BA_MARGIN, gennemsnit=-0.072, margin_fra_research=False)
        self.assertEqual(f.niveau, ADVARSEL)
        self.assertIn("-1,1 % → -16,3 % (2023 → 2024)", f.tekst)
        self.assertIn("-16,3 % → -6,1 % (2024 → 2025)", f.tekst)

    def test_nvidia_med_research_margin_er_haandteret(self):
        f = dk.marginsving(NVDA_AAR, NVDA_MARGIN, gennemsnit=0.494, margin_fra_research=True)
        self.assertEqual(f.niveau, HAANDTERET)
        self.assertIn("20,7 % → 54,1 %", f.tekst)

    def test_stabil_margin_er_ok(self):
        self.assertIsNone(dk.marginsving(BA_AAR, [0.468, 0.456, 0.446, 0.418], 0.447, False))

    def test_margin_mod_kvartaler(self):
        # Novo: Yahoos årsomsætning er forkert, så årsmarginen bliver 17,5 % mod 42,4 % i kvartalerne
        f = dk.margin_mod_kvartaler(0.175, ebit_ttm=141.4e9, omsaetning_ttm=333.65e9, margin_fra_research=False)
        self.assertEqual(f.niveau, ADVARSEL)
        self.assertIsNone(dk.margin_mod_kvartaler(0.175, 141.4e9, 333.65e9, margin_fra_research=True))
        self.assertIsNone(dk.margin_mod_kvartaler(0.604, 197.6e9, 302.97e9, False))  # Nvidia: 60,4 mod 65,2 %


class Basisaar(unittest.TestCase):
    def test_novo_aarsomsaetning_passer_ikke(self):
        f = dk.basisaar(729.4e9, "yahoo", 729.4e9, konsensus_basis=309.06e9, omsaetning_ttm=333.65e9,
                        prognose_aar1=729.4e9 * 1.007, aar_dato="2025-12-31", kvartal_dato="2026-09-30")
        self.assertEqual(f.niveau, ADVARSEL)
        self.assertIn("analytikernes basisår har omsætning 309,06 mia.", f.tekst)
        self.assertIn("de seneste 4 kvartaler giver 333,65 mia.", f.tekst)
        self.assertNotIn("..", f.tekst)

    def test_nvidia_hurtig_vaekst_er_ikke_en_fejl(self):
        # kvartalerne ligger 40 % over årsregnskabet, men under modellens år 1 (+88 %)
        self.assertIsNone(dk.basisaar(215.94e9, "research", 215.94e9, 215.94e9, 302.97e9, 215.94e9 * 1.88,
                                      "2026-01-31", "2026-07-31"))

    def test_micron_foraeldet_aarsregnskab_rettet_af_modellen(self):
        f = dk.basisaar(133.2e9, "konsensus", 37.38e9, 133.2e9, 133.19e9, 133.2e9 * 1.3, "2025-08-31", "2026-08-31")
        self.assertEqual(f.niveau, HAANDTERET)
        self.assertIn("forældet", f.tekst)

    def test_foraeldet_aarsregnskab_med_rimelige_tal_er_obs(self):
        f = dk.basisaar(100e9, "yahoo", 100e9, None, None, 105e9, "2025-08-31", "2026-08-31")
        self.assertEqual(f.niveau, OBS)

    def test_research_omsaetning_i_forkert_enhed(self):
        f = dk.basisaar(133.2e6, "research", 37.38e9, 133.2e9, 133.19e9, 133.2e6 * 1.3, "2026-08-31", "2026-08-31")
        self.assertEqual(f.niveau, ADVARSEL)
        self.assertIn("research-filen", f.tekst)


class Aktieantal(unittest.TestCase):
    def test_nike_tael_alle_aktieklasser(self):
        antal, f = dk.vaelg_aktieantal(1_203_921_077, 1_485_308_829, None)
        self.assertEqual(antal, 1_485_308_829)
        self.assertEqual(f.niveau, HAANDTERET)
        self.assertIn("23,4 % for høj", f.tekst)

    def test_ens_tal_giver_intet_fund(self):
        self.assertEqual(dk.vaelg_aktieantal(24.0e9, 24.0e9, None), (24.0e9, None))

    def test_research_vinder_men_tjekkes(self):
        self.assertEqual(dk.vaelg_aktieantal(25.9e9, 5.186e9, 5.186e9), (5.186e9, None))  # TSMC: antal ADR'er
        antal, f = dk.vaelg_aktieantal(1.2e9, 1.485e9, 1.2e9)
        self.assertEqual(antal, 1.2e9)
        self.assertEqual(f.niveau, ADVARSEL)

    def test_ekstrem_forskel_rettes_ikke(self):
        antal, f = dk.vaelg_aktieantal(1.0e9, 30.0e9, None)
        self.assertEqual(antal, 1.0e9)
        self.assertEqual(f.niveau, ADVARSEL)

    def test_mangler_samlet_antal(self):
        self.assertEqual(dk.vaelg_aktieantal(1.0e9, None, None), (1.0e9, None))


class Peers(unittest.TestCase):
    def test_microsoft_automatiske_peers(self):
        fund = dk.peer_kontrol(124.0, 126.8, brugt=5, antal=5, pe_vaerdi=2980.0, ev_vaerdi=4765.0,
                               kurs=531.87, fra_research=False)
        self.assertEqual(len(fund), 1)
        self.assertEqual(fund[0].niveau, ADVARSEL)
        self.assertIn("median-P/E er 124,0", fund[0].tekst)
        self.assertIn("5,6 gange kursen", fund[0].tekst)
        self.assertTrue(dk.multipler_skaeve(fund))

    def test_kun_skaeve_multipler_udelades(self):
        self.assertFalse(dk.multipler_skaeve(dk.peer_kontrol(23.6, 20.0, 5, 5, 218.0, 181.0, 214.13, False)))
        self.assertFalse(dk.multipler_skaeve(dk.peer_kontrol(20.0, 12.0, 2, 5, None, None, None, False)))  # kun OBS

    def test_normale_peers_er_ok(self):
        self.assertEqual(dk.peer_kontrol(23.6, 20.0, 5, 5, 218.0, 181.0, 214.13, False), [])

    def test_valuta_uden_kurs_springer_forholdet_over(self):
        self.assertEqual(dk.peer_kontrol(23.6, 20.0, 5, 5, 5000.0, 181.0, None, False), [])

    def test_faa_peers_med_data(self):
        fund = dk.peer_kontrol(20.0, 12.0, 2, 5, None, None, None, False)
        self.assertEqual([f.niveau for f in fund], [OBS])


class Udeladelse(unittest.TestCase):
    def test_engangsposter_udelader_pe(self):
        fund = [dk.Fund(ADVARSEL, "Indtjening", "Overskuddet kommer ikke fra driften")]
        self.assertTrue(dk.pe_misvisende(fund))
        self.assertFalse(dk.multipler_skaeve(fund))  # EV/EBITDA kan stadig bruges

    def test_obs_udelader_ikke(self):
        self.assertFalse(dk.pe_misvisende([dk.Fund(OBS, "Indtjening", "noget")]))


class Engangsposter(unittest.TestCase):
    def test_boeing_overskud_fra_frasalg(self):
        # EPS 9,69 x 0,79 mia. aktier = 7,7 mia. i overskud, men driften giver -5,4 mia.
        f = dk.engangsposter(9.69, 0.792e9, -5.42e9, pe_vaerdi=321.5)
        self.assertEqual(f.niveau, ADVARSEL)
        self.assertIn("driftsresultatet er kun -5,42 mia. (seneste årsregnskab)", f.tekst)
        self.assertNotIn("..", f.tekst)

    def test_alphabet_kursgevinster(self):
        self.assertIsNotNone(dk.engangsposter(18.93, 12.294e9, 156.98e9, pe_vaerdi=500.0))  # 233 mod 157 mia.

    def test_normal_indtjening_er_ok(self):
        self.assertIsNone(dk.engangsposter(2.08, 1.485e9, 3.76e9, pe_vaerdi=30.0))   # Nike: 3,1 mod 3,8 mia.
        self.assertIsNone(dk.engangsposter(9.31, 24.0e9, 197.58e9, pe_vaerdi=200.0))  # Nvidia: 223 mod 198 mia.
        self.assertIsNone(dk.engangsposter(9.69, 0.792e9, -5.42e9, pe_vaerdi=None))  # P/E bruges ikke


class HullerIData(unittest.TestCase):
    def test_boeing_mangler_et_kvartal(self):
        boeing = ["2026-09-30", "2026-03-31", "2025-12-31", "2025-09-30"]
        self.assertFalse(dk.fortloebende_kvartaler(boeing))
        self.assertEqual(dk.kvartalshul(boeing).niveau, OBS)

    def test_fortloebende_kvartaler(self):
        msft = ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31"]
        self.assertTrue(dk.fortloebende_kvartaler(msft))
        self.assertIsNone(dk.kvartalshul(msft))
        self.assertFalse(dk.fortloebende_kvartaler(["2026-06-30", "2025-12-31", "2025-06-30", "2024-12-31"]))

    def test_coloplast_mangler_et_regnskabsaar(self):
        f = dk.huller_i_aarsregnskab(["2026-09-30", "2024-09-30", "2023-09-30", "2022-09-30"])
        self.assertEqual(f.niveau, OBS)
        self.assertIn("mellem 2024 og 2026", f.tekst)
        self.assertIsNone(dk.huller_i_aarsregnskab(NVDA_AAR))


class Samlet(unittest.TestCase):
    def test_kontroller_sorterer_og_taeller(self):
        F = {"rev_aar": NVDA_AAR, "rev_hist": NVDA_OMS, "margin_aar": NVDA_AAR, "margins": NVDA_MARGIN,
             "rev0": NVDA_OMS[0], "est": {"0y": {"year_ago": NVDA_OMS[0]}}, "rev_ttm": 302.97e9,
             "ebit_ttm": 197.6e9, "aar_dato": NVDA_AAR[0], "q_datoer": ["2026-07-31", "2026-04-30", "2026-01-31",
                                                                         "2025-10-31"]}
        p = {"rev0": NVDA_OMS[0], "g1": 0.87}
        info = {"rev0_kilde": "yahoo", "g_hist": 1.0, "mh": 0.494, "m0": 0.604}
        aktier = dk.Fund(HAANDTERET, "Aktier", "test")
        fund = dk.kontroller(F, {}, p, info, peers=None, ekstra=[aktier])
        self.assertEqual([f.niveau for f in fund], [ADVARSEL, ADVARSEL, HAANDTERET])
        self.assertEqual(dk.antal_advarsler(fund), 2)
        md = "\n".join(dk.som_markdown(fund))
        self.assertIn("## Datakontrol", md)
        self.assertIn("**2 advarsler**", md)

    def test_research_fil_fjerner_advarslerne(self):
        F = {"rev_aar": NVDA_AAR, "rev_hist": NVDA_OMS, "margin_aar": NVDA_AAR, "margins": NVDA_MARGIN,
             "rev0": NVDA_OMS[0], "est": {}}
        ov = {"g_forloeb": [0.88, 0.5], "margin_forloeb": [0.64, 0.63]}
        fund = dk.kontroller(F, ov, {"rev0": NVDA_OMS[0], "g1": 0.88}, {"g_hist": 1.0, "mh": 0.494, "m0": 0.604})
        self.assertEqual(dk.antal_advarsler(fund), 0)
        self.assertEqual({f.niveau for f in fund}, {HAANDTERET})

    def test_ingen_fund(self):
        self.assertIn("Ingen af tjekkene slog ud", "\n".join(dk.som_markdown([])))


if __name__ == "__main__":
    unittest.main()
