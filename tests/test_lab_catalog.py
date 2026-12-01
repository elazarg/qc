"""Stored values and the numbers on the unit's screen. Every reading here was taken off a Quad Cortex's screen
(CorOS 4.0.1) with the stored value known, by pyquadcortex (tests/test_scales.py and docs/protocol.md section 14.1
there, MIT): the catalog's own range and skew reproduce each one, at the precision the screen shows."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401  (a data folder of its own; no way to the real unit, driver or Codex)
import unittest

from lab.sound import catalog

# (model, parameter, stored value, what the screen showed, decimals it showed)
READINGS = [
    (12000, 2, .01, -21.8, 1), (12000, 2, .20, -6.7, 1), (12000, 2, .50, 0., 1), (12000, 2, 1., 6., 1),  # cab LEVEL
    (4000, 0, 0., -12., 1), (4000, 0, .10, -9.6, 1), (4000, 0, 1., 12., 1),    # block EQ band gain
    (4003, 1, .25, 217, 0), (4003, 3, .75, 7678, 0),                            # Low-High Cut, skew 0.3
    (4003, 4, .25, -10., 1),                                                    # its OUTPUT: no skew, linear
    (24003, 5, .25, 197, 0), (24003, 7, .75, 4.45, 2),                          # Envelope Filter, LOG_SKEW
    (25000, 0, .095, 59, 0), (25000, 0, .40, 120, 0),                           # tempo: no skew, linear
    (23000, 0, .71, -3.1, 1), (23000, 0, 1., 12., 1),                           # lane VOLUME
    (13000, 0, .10, -36., 1), (13000, 0, .50, -20., 1),                         # FX loop send
    (13002, 0, .50, -14., 1), (13002, 0, 1., 12., 1),                           # FX loop return
    (1001, 6, .01, -38.6, 1),                                                   # an amp's OUTPUT, skew 3.8018
]


class ScaleTest(unittest.TestCase):
    def test_the_catalog_gives_the_number_the_screen_showed(self):
        for model, index, stored, shown, decimals in READINGS:
            with self.subTest(model=model, index=index, stored=stored):
                self.assertEqual(round(catalog.to_display(model, index, stored), decimals), shown)

    def test_a_number_asked_for_is_stored_as_the_value_that_shows_it(self):
        for model, index, stored, shown, decimals in READINGS:
            with self.subTest(model=model, index=index, stored=stored):
                back = catalog.to_display(model, index, catalog.to_norm(model, index, shown))
                self.assertAlmostEqual(back, shown, places=6)

    def test_a_range_without_a_skew_is_a_straight_line_whatever_its_span(self):
        # Tempo (40 to 240) has no skew and a span a log sweep would suit; the screen showed it straight.
        self.assertAlmostEqual(catalog.to_norm(25000, 0, 140), .5)

    def test_ranges_the_catalog_names_are_known_to_the_models(self):
        gain = catalog.model(4000).params[0]
        self.assertEqual((gain.low, gain.high), (-12., 12.))


if __name__ == "__main__":
    unittest.main()
