"""The browser effect driven by synthetic strings, without any audio device."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401

from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np

from research import water


def run_js(body, dry):
    code = Path(water.__file__).with_suffix('.js').read_text(encoding='utf-8')
    code += """
const raw = require('fs').readFileSync(0)
const x = new Float32Array(raw.buffer, raw.byteOffset, raw.length/4)
"""
    return subprocess.run(['node', '-e', code + body, '--', '--simulated'], check=True,
                          input=dry.astype('<f4').tobytes(), stdout=subprocess.PIPE).stdout


def process(samples, **knobs):
    data = run_js("""
const effect = new Water()
const y = new Float32Array(x.length), z = y.slice()
const options = { ...voices.Drop, ...""" + json.dumps(knobs) + """ }
for (let i=0; i<x.length; i+=128) {
  effect.process(x.subarray(i,i+128), y.subarray(i,i+128), z.subarray(i,i+128), options)
}
process.stdout.write(Buffer.from(y.buffer))
""", samples)
    return np.frombuffer(data, dtype='<f4')


def pluck():
    t = np.arange(24000)/48000
    return np.pad(.2 * np.sin(2*np.pi*330*t)*np.exp(-3*t), (4800, 0))


class WaterTest(unittest.TestCase):
    def test_silence_stays_silent_and_one_sustained_note_makes_one_drop(self):
        out = process(pluck(), space=0)
        self.assertFalse(out[:4800].any())
        self.assertGreater(np.max(np.abs(out[5300:6000])), .35)
        self.assertLess(np.max(np.abs(out[17000:])), .01)

    def test_pick_strength_and_drop_size_change_the_rising_resonance(self):
        def frequency(x, start):
            segment = x[start:start+480]
            return np.argmax(abs(np.fft.rfft(segment*np.hanning(len(segment)), 48000)))

        x = pluck()
        a, b, c = process(x), process(x*.25), process(x, size=85)
        self.assertLess(np.max(abs(b)), np.max(abs(a)))
        self.assertGreater(frequency(a, 6400), frequency(a, 5570))
        self.assertGreater(frequency(b, 5570), frequency(a, 5570))
        self.assertLess(frequency(c, 5570), frequency(a, 5570))

    def test_dry_keeps_the_waveform_and_the_string_control_carries_sustain(self):
        x = pluck()
        np.testing.assert_allclose(process(x, dry=True), x, atol=1e-6)
        self.assertGreater(np.max(abs(process(x, strings=60)[17000:])), .05)

    def test_the_bubble_settles_on_the_played_frequency_or_its_octave_without_snapping_to_a_note(self):
        for size, ratio in [(100, 1), (50, 2)]:
            hz = 337.4
            x = np.pad(.12*np.sin(2*np.pi*hz*np.arange(12000)/48000), (4800, 0))
            y = process(x, lock=.54, size=size)[7400:10040]
            peak = np.argmax(abs(np.fft.rfft(y*np.hanning(len(y)), 480000))) / 10
            self.assertAlmostEqual(peak, ratio*hz, delta=1)

    def test_reverb_is_an_independent_return(self):
        x = pluck()
        a, b, c = [process(x, space=v, lock=.54) for v in (0, 35, 70)]
        self.assertGreater(np.linalg.norm(c-a), .1)
        np.testing.assert_allclose(b-a, (c-a)*.5, atol=1e-7)

    def test_streaming_in_blocks_matches_the_wave_file_with_a_tail(self):
        x = pluck()
        data = run_js('process.stdout.write(Buffer.from(renderWav(x, voices.Drop)))', x)
        with wave.open(BytesIO(data)) as file:
            self.assertEqual((file.getsampwidth(), file.getframerate(), file.getnchannels()), (3,48000,2))
            self.assertGreater(file.getnframes(), len(x))
            frames = np.frombuffer(file.readframes(len(x)), np.uint8).reshape(-1, 2, 3)
        left = frames[:, 0].astype(np.int32) @ np.array([256, 65536, 16777216], dtype=np.int32)
        np.testing.assert_allclose(left/2**31, process(x), atol=2e-7)
        np.testing.assert_array_equal(frames[:, 0], frames[:, 1])

    def test_the_page_contains_its_effect_and_escapes_the_file_name(self):
        with TemporaryDirectory() as folder:
            water.write_page(Path(folder), [water.clip('Pick </script>', pluck())])
            page = (Path(folder)/'Water.html').read_text(encoding='utf-8')
            self.assertNotIn('Pick </script>', page)
            self.assertNotIn('/*CLIPS*/', page)
            self.assertIn("registerProcessor('water'", page)
