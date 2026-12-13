"""Tests af det tekniske lag (gennemsnit, RSI, trend, støtte). Ingen netværk.

Kør:  python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kode"))

import teknisk  # noqa: E402


class Gennemsnit(unittest.TestCase):
    def test_sma_er_gennemsnit_af_de_seneste_n(self):
        self.assertAlmostEqual(teknisk.sma([1, 2, 3, 4, 5], 2), 4.5)

    def test_for_kort_historik_giver_none(self):
        self.assertIsNone(teknisk.sma([1.0] * 199, 200))


class RSI(unittest.TestCase):
    def test_kun_stigninger_giver_100(self):
        self.assertEqual(teknisk.rsi([float(i) for i in range(1, 30)]), 100.0)

    def test_kun_fald_giver_0(self):
        self.assertAlmostEqual(teknisk.rsi([float(i) for i in range(30, 1, -1)]), 0.0)

    def test_lige_store_op_og_ned_giver_50(self):
        kurser = [10.0 if i % 2 == 0 else 11.0 for i in range(41)]
        self.assertAlmostEqual(teknisk.rsi(kurser), 50.0, delta=2.0)

    def test_wilder_udglatning(self):
        # 14 dage med +1, så ét fald på 14: gns. op = 13/14, gns. ned = 1 -> RSI = 100 - 100/(1 + 13/14)
        kurser = [float(i) for i in range(15)] + [0.0]
        self.assertAlmostEqual(teknisk.rsi(kurser), 100 - 100 / (1 + 13 / 14))

    def test_for_kort_historik_giver_none(self):
        self.assertIsNone(teknisk.rsi([1.0] * 14))


class Trend(unittest.TestCase):
    def test_definitioner(self):
        self.assertEqual(teknisk.trend(110, 105, 100), "Optrend")
        self.assertEqual(teknisk.trend(90, 95, 100), "Nedtrend")
        self.assertEqual(teknisk.trend(90, 105, 100), "Sidelæns")  # kursen er knækket under, 50d endnu ikke
        self.assertIsNone(teknisk.trend(90, None, None))

    def test_stigende_og_faldende_serie(self):
        op = [100 + i for i in range(260)]
        ned = list(reversed(op))
        self.assertEqual(teknisk.beregn(op)["tek_trend"], "Optrend")
        self.assertEqual(teknisk.beregn(ned)["tek_trend"], "Nedtrend")
        self.assertGreater(teknisk.beregn(op)["tek_vs_200"], 0)
        self.assertLess(teknisk.beregn(ned)["tek_vs_200"], 0)


class Stoette(unittest.TestCase):
    def test_hoejeste_bund_under_kursen(self):
        # to dyk: til 80 og senere til 90; kursen er 100 -> nærmeste støtte er 90
        lavest = [100.0] * 15 + [80.0] + [100.0] * 15 + [90.0] + [100.0] * 15
        self.assertEqual(teknisk.stoette(lavest, 100.0), 90.0)
        self.assertEqual(teknisk.stoette(lavest, 85.0), 80.0)

    def test_ingen_bund_under_kursen(self):
        lavest = [100.0] * 15 + [80.0] + [100.0] * 15
        self.assertIsNone(teknisk.stoette(lavest, 75.0))

    def test_ubekraeftet_bund_taeller_ikke(self):
        # dykket ligger for tæt på i dag til, at vi ved, om det er en bund
        lavest = [100.0] * 30 + [70.0] + [100.0] * 3
        self.assertIsNone(teknisk.stoette(lavest, 95.0))

    def test_afstand_til_stoette(self):
        luk = [100.0] * 60
        lav = [100.0] * 20 + [90.0] + [100.0] * 39
        t = teknisk.beregn(luk, lav)
        self.assertEqual(t["tek_stoette"], 90.0)
        self.assertAlmostEqual(t["tek_til_stoette"], -0.10)


if __name__ == "__main__":
    unittest.main()
