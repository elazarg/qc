"""The offline IR sketches, checked after writing and reading back the PCM."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np
from scipy.io import wavfile

from research import irs


class IRTest(unittest.TestCase):
    def test_the_short_files_fit_the_unit_and_the_long_ones_stay_separate(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "pack"
            irs.export(folder)
            short = sorted((folder / "Quad Cortex").glob("*.wav"))
            long = sorted((folder / "Software only").glob("*.wav"))
            self.assertEqual((len(short), len(long)), (16, 4))
            for path, sketch in zip(short + long, irs.collection(), strict=True):
                with self.subTest(file=path.name), wave.open(str(path)) as file:
                    self.assertEqual((file.getnchannels(), file.getsampwidth(), file.getframerate()), (1, 3, 48000))
                    if path in short:
                        self.assertEqual(file.getnframes(), 1024)
                    else:
                        self.assertGreater(file.getnframes(), 1024)
                    _, pcm = wavfile.read(path)
                    samples = pcm / 2**31                 # scipy left-aligns 24-bit PCM
                    np.testing.assert_allclose(samples, sketch.ir, atol=2**-24, rtol=0)
                    peak = max(abs(np.fft.rfft(samples, 8 * len(samples))))
                    self.assertAlmostEqual(peak, 0.89, places=3)
                    self.assertEqual(samples[-1], 0)
            with self.assertRaises(FileExistsError):
                irs.export(folder)

    def test_reversing_the_sweep_changes_timing_without_changing_spectral_magnitude(self):
        sketches = list(irs.collection())
        for size in [1024, 14400]:
            pair = {s.name: s.ir for s in sketches if len(s.ir) == size}
            up, down = pair["Upstroke"], pair["Downstroke"]
            np.testing.assert_array_equal(up, down[::-1])
            self.assertGreater(np.linalg.norm(up - down), 0.2)
            np.testing.assert_allclose(abs(np.fft.rfft(up)), abs(np.fft.rfft(down)), atol=1e-12)

    def test_hollow_e_cancels_low_e_and_leaves_the_frequency_halfway_to_its_octave(self):
        ir = next(s.ir for s in irs.collection() if s.name == "Hollow E")
        spectrum = abs(np.fft.rfft(ir, 480000))
        self.assertLess(spectrum[824], 0.003)
        self.assertGreater(spectrum[1236], 0.88)

    def test_a_long_glass_ring_selects_the_notes_of_the_chord(self):
        glass = next(s.ir for s in irs.collection() if s.name == "E Glass" and len(s.ir) > 1024)
        spectrum = abs(np.fft.rfft(glass))
        for hz in [329.63, 493.88, 739.99, 783.99]:
            i = round(2 * hz)
            self.assertGreater(spectrum[i], 10 * spectrum[i + 24])
