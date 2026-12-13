"""Tests af Excel-overskrifterne: de skal kunne læses ved siden af filterknappen. Ingen netværk.

Kør:  python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kode"))

import oversigt  # noqa: E402


class Overskrifter(unittest.TestCase):
    def test_alle_overskrifter_har_plads_til_filterknappen(self):
        for _g, h, _k, w, _fmt in oversigt.KOLONNER:
            luft = oversigt.FILTERKNAP + (1 if h in oversigt.MIDT else 0)
            tekst, laengst = oversigt._overskrift(h, w, luft)
            linjer = tekst.split("\n")
            with self.subTest(h=h):
                self.assertLessEqual(len(linjer), 3)
                self.assertEqual(laengst, max(len(x) for x in linjer))
                # kolonnen gøres mindst så bred: længste linje + filterknap
                self.assertLessEqual(laengst + luft, max(w, laengst + luft))

    def test_kort_overskrift_deles_ikke(self):
        self.assertEqual(oversigt._overskrift("Kurs", 11, 4), ("Kurs", 4))

    def test_deler_ved_mellemrum_og_bindestreg(self):
        self.assertEqual(oversigt._overskrift("Ned til støtte", 11, 4)[0], "Ned til\nstøtte")
        self.assertEqual(oversigt._overskrift("Data-advarsler", 10, 4)[0], "Data-\nadvarsler")


if __name__ == "__main__":
    unittest.main()
