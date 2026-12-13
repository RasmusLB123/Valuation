"""Tests af modellens matematik (DCF, vækstforløb, omvendt DCF, multipler) og talformat. Ingen netværk.

Kør:  python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kode"))

import dyb  # noqa: E402
import valuation  # noqa: E402
from tal import big, num, pct  # noqa: E402

BASIS = {"rev0": 1000.0, "m0": 0.20, "m_target": 0.20, "m_years": 5, "tax": 0.25, "s2c": 2.0,
         "wacc": 0.09, "g_term": 0.0, "g1": 0.0, "g2": 0.0, "roic_term": 0.12}


class Vaekstforloeb(unittest.TestCase):
    def test_aftrapning_til_terminalvaekst(self):
        g = dyb.growth_path(0.30, 0.20, 0.025)
        self.assertEqual(len(g), 10)
        self.assertEqual(g[:2], [0.30, 0.20])
        self.assertAlmostEqual(g[-1], 0.025)
        self.assertTrue(all(a >= b for a, b in zip(g[1:], g[2:])))  # falder jævnt

    def test_researchforloeb_forlaenges_til_terminalvaekst(self):
        g = dyb.growth_path(0, 0, 0.03, g_path=[0.5, 0.3, 0.2])
        self.assertEqual(g[:3], [0.5, 0.3, 0.2])
        self.assertAlmostEqual(g[-1], 0.03)


class KortFortalt(unittest.TestCase):
    def test_billig_med_to_metoder(self):
        t = "\n".join(dyb._kort_fortalt(150.0, 100.0, "USD", 140.0, 160.0, 90.0, 200.0, False, 0))
        self.assertIn("ser **billig** ud: værdien er 50,0 % over kursen", t)
        self.assertIn("gennemsnittet", t)
        self.assertIn("ingen advarsler", t)

    def test_kun_dcf_og_uenighed(self):
        t = "\n".join(dyb._kort_fortalt(80.0, 100.0, "USD", 80.0, None, 40.0, 120.0, True, 2))
        self.assertIn("**dyr**", t)
        self.assertNotIn("lignende selskaber", t)
        self.assertIn("uenige", t)
        self.assertIn("2 advarsler", t)
        self.assertIn("kan derfor være forkerte", t)


class DCF(unittest.TestCase):
    def test_uden_vaekst_er_vaerdien_en_evig_annuitet(self):
        # ingen vækst og fast margin: FCFF = omsætning x margin x (1 - skat) hvert år, for evigt,
        # og med midtårskonventionen kommer hver betaling et halvt år tidligere
        res = dyb.dcf_fcff(BASIS, net_debt=100.0, shares=10.0)
        ev = 1000 * 0.20 * 0.75 / 0.09 * 1.09 ** 0.5
        self.assertAlmostEqual(res["ev"], ev, places=6)
        self.assertAlmostEqual(res["per_share"], (ev - 100) / 10, places=6)

    def test_vaekst_kraever_geninvestering(self):
        p = dict(BASIS, g1=0.10, g2=0.10, g_term=0.02)
        r1 = dyb.dcf_fcff(p, 0.0, 1.0)["rows"][0]
        self.assertAlmostEqual(r1["rev"], 1100.0)
        self.assertAlmostEqual(r1["reinv"], 100.0 / 2.0)  # ny omsætning / omsætning pr. investeret krone
        self.assertAlmostEqual(r1["fcff"], 1100 * 0.20 * 0.75 - 50.0)

    def test_wacc_skal_vaere_over_terminalvaekst(self):
        with self.assertRaises(ValueError):
            dyb.dcf_fcff(dict(BASIS, wacc=0.02, g_term=0.02), 0.0, 1.0)

    def test_omvendt_dcf_finder_den_vaekst_kursen_kraever(self):
        p = dict(BASIS, g_term=0.02)
        kurs = dyb.dcf_fcff(dict(p, g1=0.12, g2=0.12), 0.0, 10.0)["per_share"]
        self.assertAlmostEqual(dyb.implied_growth(p, 0.0, 10.0, kurs), 0.12, places=4)

    def test_historisk_vaekst_taeller_manglende_aar_med(self):
        oms = [121.0, 110.0, 100.0]
        self.assertAlmostEqual(dyb.hist_cagr(oms), 0.10)
        # samme tal, men Yahoo mangler et år i midten: væksten er fordelt over 3 år, ikke 2
        cagr = dyb.hist_cagr(oms, datoer=["2026-12-31", "2024-12-31", "2023-12-31"])
        self.assertAlmostEqual(cagr, 1.21 ** (1 / 3) - 1)


class Multipler(unittest.TestCase):
    def test_pe_og_ev_ebitda(self):
        m = valuation.multiples_value(eps=5.0, ebitda=200.0, net_debt=100.0, shares=10.0,
                                      peer_pe=20.0, peer_ev_ebitda=10.0)
        self.assertEqual(m["pe_implied_price"], 100.0)
        self.assertEqual(m["ev_ebitda_implied_price"], 190.0)
        self.assertEqual(m["average_implied_price"], 145.0)

    def test_underskud_giver_ingen_pe(self):
        m = valuation.multiples_value(-1.0, 200.0, 0.0, 10.0, 20.0, 10.0)
        self.assertNotIn("pe_implied_price", m)


class Talformat(unittest.TestCase):
    def test_dansk_format(self):
        self.assertEqual(pct(0.1234), "12,3 %")
        self.assertEqual(num(1234.5), "1.234,50")
        self.assertEqual(big(2.5e9), "2,50 mia.")
        self.assertEqual(big(None), "n/a")


if __name__ == "__main__":
    unittest.main()
