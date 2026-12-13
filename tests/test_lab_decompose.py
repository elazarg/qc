"""Known transformations for the offline decomposition experiment."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401

import base64
import unittest

import numpy as np

from research import amp_study, decompose as d


class DecompositionTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(511)
        self.dry = rng.normal(size=9000) * np.repeat([.05, .4, .1], 3000)
        self.taps = 12
        self.cab = rng.normal(size=self.taps)

    def test_each_known_effect_first_nulls_at_the_expected_stage(self):
        for i, x in enumerate(d.branches(self.dry)):
            with self.subTest(branch=i):
                wet = np.convolve(x, self.cab)
                fits = d.fit(self.dry, wet, self.taps)
                np.testing.assert_allclose(fits[i][i], self.cab, atol=1e-9)
                np.testing.assert_allclose(d.render(self.dry, fits[i]), wet, atol=1e-9)
                if i:
                    self.assertGreater(np.linalg.norm(wet - d.render(self.dry, fits[i-1])), .1)

    def test_distinct_increments_are_orthogonal_on_the_fit_and_always_sum_to_the_target(self):
        wet = np.convolve(np.sin(self.dry * 6) / (1 + d.envelope(self.dry, .09)), self.cab)
        fits = d.fit(self.dry, wet, self.taps)
        parts = d.components(self.dry, wet, fits)
        unit = parts / np.linalg.norm(parts, axis=1, keepdims=True)
        np.testing.assert_allclose(unit @ unit.T, np.eye(4), atol=1e-9)
        fresh = self.dry[::-1]
        target = np.convolve(np.sin(fresh * 6) / (1 + d.envelope(fresh, .09)), self.cab)
        np.testing.assert_allclose(d.components(fresh, target, fits).sum(axis=0), target, atol=1e-12)

    def test_independent_takes_match_a_least_squares_fit_with_the_history_reset_between_takes(self):
        for taps in (1, 9):
            pairs, designs = [], []
            for dry in (self.dry[:4000], self.dry[4000:]):
                wet = np.convolve(np.sin(4 * dry), self.cab[:taps])
                pairs.append((dry, wet))
                designs.append(np.column_stack([np.pad(x, (i, taps - 1 - i))
                                                for x in d.branches(dry) for i in range(taps)]))
            design = np.vstack(designs)
            target = np.concatenate([y for _, y in pairs])
            for fit in d.fit_takes(pairs, taps):
                expected = np.linalg.lstsq(design[:, :fit.size], target, rcond=None)[0]
                np.testing.assert_allclose(fit.ravel(), expected, atol=1e-8)

    def test_a_chord_before_the_same_note_can_affect_only_the_branch_with_long_memory(self):
        x = np.zeros(48000)
        x[20000:30000] = .5
        x[5000:5100] = x[35000:35100] = .1
        for i, branch in enumerate(d.branches(x)):
            first, second = branch[5000:5100], branch[35000:35100]
            if i == 2:
                self.assertGreater(np.linalg.norm(first - second), .1)
            else:
                np.testing.assert_array_equal(first, second)

    def test_missing_decay_and_silence_cannot_give_a_fit(self):
        with self.assertRaises(ValueError):
            d.fit(self.dry, self.dry, self.taps)
        with self.assertRaises(ValueError):
            d.fit(np.zeros(100), np.zeros(111), self.taps)

    def test_the_two_notes_are_identical_even_over_the_full_ir_history(self):
        pair, _ = amp_study.phrases()
        rate, taps = amp_study.RATE, amp_study.SHORT
        start = rate // 10 - taps
        np.testing.assert_array_equal(pair[start:len(pair) - 2*rate], pair[start + 2*rate:])
        target = amp_study.amp(pair, np.ones(1))
        self.assertLess(np.linalg.norm(target[start + 2*rate:]), .9 * np.linalg.norm(target[start:rate]))

    def test_the_packed_tracks_preserve_relative_gains_and_leave_room_for_polarity_changes(self):
        parts = self.dry.reshape(4, -1)
        raw = base64.b64decode(amp_study.encode(parts, parts[0]))
        words = np.frombuffer(raw, dtype=np.uint8).reshape(5, -1, 3).astype(np.int32)
        samples = (words @ np.array([256, 65536, 16777216], dtype=np.int32)) / 2**31
        dry, samples = samples[-1], samples[:4]
        peak = max(np.abs(dry).max(), np.max(np.sum(np.abs(samples), axis=0)))
        self.assertAlmostEqual(peak, .82, places=6)
        self.assertAlmostEqual(np.linalg.norm(dry), np.linalg.norm(samples.sum(axis=0)), places=6)
        np.testing.assert_allclose(samples, parts * (np.linalg.norm(samples) / np.linalg.norm(parts)), atol=2**-23)
