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

from research import bend, water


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


class BendTest(unittest.TestCase):
    def test_removing_the_bend_keeps_the_attack_and_the_evolving_partial_levels(self):
        t = np.arange(28800)/48000
        f = 352 + 37*np.sin(np.pi*np.clip((t-.1)/.35, 0, 1))**2
        phase = np.cumsum(f)*2*np.pi/48000
        level = .18-.2*t
        x = level*(np.cos(phase) + .27*np.cos(2*phase+.4))
        hz = bend.contour(x, 370, .035, .55)
        np.testing.assert_allclose(hz, f, atol=.1)
        np.testing.assert_array_equal(bend.retune(x, hz, hz), x)

        y = bend.retune(x, hz, hz[0])
        np.testing.assert_array_equal(y[:1680], x[:1680])
        np.testing.assert_allclose(bend.contour(y, 352, .055, .545), 352, atol=.1)
        for start in (3840, 12000, 21120):
            window = np.hanning(3840)
            segment = y[start:start+len(window)]
            spectrum = 2*abs(np.fft.rfft(segment*window, 48000))/window.sum()
            self.assertAlmostEqual(spectrum[352], level[start+1920], delta=.001)
            self.assertAlmostEqual(spectrum[704]/spectrum[352], .27, delta=.002)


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

    def test_the_cavity_moves_at_contact_then_returns_to_the_played_pitch(self):
        def peak(segment):
            return np.argmax(abs(np.fft.rfft(segment*np.hanning(len(segment)), 48000)))

        for sweep in (-1, 0, 1):
            y = process(pluck(), spread=1.2, sweep=sweep, puff=65)
            start = 4800 + 1152  # The whole signal waits for the same 24 ms.
            self.assertFalse(y[:start].any())
            note = y[start:]
            early, late = peak(note[:350]), peak(note[290:690])
            if sweep:
                self.assertGreater(sweep*(late-early), 30)
            else:
                self.assertAlmostEqual(early, 660, delta=6)
                self.assertAlmostEqual(late, 660, delta=6)
            self.assertAlmostEqual(peak(note[3900:7100]), 330, delta=2)

    def test_puff_changes_only_the_attack_and_silence_cannot_excite_the_cavity(self):
        loud, quiet = [process(pluck(), spread=1.2, sweep=1, puff=p) for p in (65,0)]
        self.assertGreater(np.linalg.norm(loud-quiet), 1)
        np.testing.assert_allclose(loud[11000:], quiet[11000:], atol=1e-7)
        self.assertFalse(process(np.zeros(12000), spread=1.2, sweep=1, puff=100).any())

    def test_even_a_still_cavity_retunes_for_each_new_pick(self):
        second = np.pad(.2*np.sin(2*np.pi*435*np.arange(24000)/48000), (4800, 0))
        y = process(np.concatenate([pluck(), second]), spread=1.2, sweep=0, puff=65)
        for offset, expected in [(0,660), (len(pluck()),870)]:
            start = offset + 4800 + 1152
            segment = y[start:start+680]
            peak = np.argmax(abs(np.fft.rfft(segment*np.hanning(len(segment)), 48000)))
            self.assertAlmostEqual(peak, expected, delta=4)

    def test_the_bend_effect_leaves_straight_picks_alone_even_when_the_note_changes(self):
        x = np.concatenate([pluck(), np.zeros(4800), .1*np.sin(2*np.pi*392*np.arange(24000)/48000)])
        off, on = [process(x, spread=1.2, depth=d) for d in (0,100)]
        np.testing.assert_array_equal(on, off)
        for start, expected in [(4800,330), (33600,392)]:
            segment = on[start+1152:start+1152+3840]
            self.assertGreater(np.std(segment), .02)
            spectrum = abs(np.fft.rfft(segment*np.hanning(len(segment)), 48000))
            self.assertAlmostEqual(np.argmax(spectrum), expected, delta=2)

    def test_contact_opens_each_pick_then_leaves_the_sustain_and_bend_identical(self):
        t = np.arange(48000)/48000
        hz = 330 + 42*np.clip((t-.35)/.35, 0, 1)
        note = .1*np.sin(2*np.pi*np.cumsum(hz)/48000)
        note[t<.1] = note[t>.8] = 0
        x = np.tile(note, 2)
        soft, clear, firm = [process(x, spread=1.2, depth=80, contact=c).reshape(2, -1)
                             for c in (0, 50, 100)]
        for low, mid, high in zip(soft, clear, firm):
            # Allow for pick detection after the 24 ms analysis delay.
            first = np.flatnonzero(high != low)[0]
            self.assertGreaterEqual(first, round(.124*48000))
            self.assertLess(first, round(.126*48000))
            attack = slice(first, first + round(.020*48000))
            self.assertGreater(np.std(mid[attack]), 1.3*np.std(low[attack]))
            self.assertGreater(np.std(high[attack]), np.std(mid[attack]))
            tail = first + round(.072*48000)
            for y in (mid, high):
                np.testing.assert_array_equal(y[:first], low[:first])
                np.testing.assert_array_equal(y[tail:], low[tail:])

    def test_the_change_moves_with_the_bend_and_continues_through_the_rise(self):
        t = np.arange(96000)/48000
        for start in (.32, .85):
            hz = 330 + 42*np.clip((t-start)/.35, 0, 1)
            x = .1*np.sin(2*np.pi*np.cumsum(hz)/48000)
            x[t<.1] = 0
            off, on = [process(x, spread=1.2, depth=d) for d in (0,80)]
            change = on-off
            self.assertFalse(change[t<start].any())
            for offset in (.12,.22,.32):
                during = change[(t>=start+offset) & (t<start+offset+.06)]
                self.assertGreater(np.std(during), .02)
            self.assertLess(np.std(change[-4800:]), .02)

    def test_the_filtered_string_follows_a_bend_and_stops_when_the_string_stops(self):
        t = np.arange(48000)/48000
        freq = 330 + 42*np.clip((t-.35)/.20, 0, 1)
        x = .1*np.sin(2*np.pi*np.cumsum(freq)/48000)
        x[t<.1] = x[t>.8] = 0
        for knobs in [dict(scoop=85), dict(sweep=1, puff=65), dict(depth=80)]:
            y = process(x, spread=1.2, **knobs)
            for start, expected in [(.25,330),(.65,372)]:
                segment = y[round(start*48000):round(start*48000)+3840]
                peak = np.argmax(abs(np.fft.rfft(segment*np.hanning(len(segment)),48000)))
                self.assertAlmostEqual(peak, expected, delta=4)
                self.assertGreater(np.std(segment), .03)
            self.assertLess(np.max(np.abs(y[42000:])), 1e-5)

    def test_crystal_changes_the_whole_note_and_falls_silent_when_the_string_stops(self):
        t = np.arange(48000)/48000
        x = .1*np.sin(2*np.pi*330*t)
        x[t<.1] = x[t>.8] = 0
        y = process(x, spread=1.2, bend=35, octave=-1)
        self.assertFalse(y[:4800+864].any())  # Nothing plays under the analysis delay.
        self.assertLess(np.max(np.abs(y[42000:])), 1e-5)
        for start in (6000, 24000):
            segment = y[start:start+4800]
            spectrum = np.abs(np.fft.rfft(segment*np.hanning(len(segment)), 48000))
            self.assertAlmostEqual(np.argmax(spectrum), 165, delta=2)
            # The off-harmonic ringing persists after the attack.
            self.assertGreater(spectrum[790:800].max(), .08*spectrum.max())

    def test_crystal_can_hold_the_attack_pitch_or_follow_the_full_bend_in_either_register(self):
        t = np.arange(38400)/48000
        hz = 330 + 42*np.clip((t-.35)/.20, 0, 1)
        x = .1*np.sin(2*np.pi*np.cumsum(hz)/48000)
        x[t<.1] = 0
        for bend, octave, expected in [(0,-1,165), (100,-1,186), (100,0,372)]:
            y = process(x, spread=1.2, bend=bend, octave=octave)
            peak = np.argmax(abs(np.fft.rfft(y[-4800:]*np.hanning(4800), 48000)))
            self.assertAlmostEqual(peak, expected, delta=2)

    def test_crystal_reaches_the_next_quiet_note_even_when_the_strings_touch(self):
        t = np.arange(16800)/48000
        x = np.concatenate([.028*np.sin(2*np.pi*f*t)*np.exp(-3*t) for f in (330,349)])
        y = process(x, spread=1.2, bend=35, octave=0)
        peak = np.argmax(abs(np.fft.rfft(y[-4800:]*np.hanning(4800), 48000)))
        self.assertAlmostEqual(peak, 349, delta=2)

    def test_the_added_scoop_changes_the_attack_but_leaves_the_held_pitch_alone(self):
        x = np.pad(.1*np.sin(np.arange(72000)*2*np.pi*400/48000), (4800,0))
        plain = process(x, spread=1.2, scoop=0)
        bent = process(x, spread=1.2, scoop=85)
        def frequency(y):
            return np.argmax(abs(np.fft.rfft(y*np.hanning(len(y)),48000)))
        self.assertLess(frequency(bent[5000:5800]),frequency(plain[5000:5800])-20)
        self.assertEqual(frequency(plain[-4800:]), frequency(bent[-4800:]))

    def test_sustained_voices_widen_even_without_reverb_and_match_their_streams(self):
        t = np.arange(72000)/48000
        hz = 330 + 42*np.clip((t-.8)/.35, 0, 1)
        x = np.pad(.1*np.sin(2*np.pi*np.cumsum(hz)/48000), (4800,0))
        for name, knobs in [('Spread', dict(scoop=85)), ('Crystal', dict(bend=35, octave=-1)),
                            ('Cavity', dict(depth=80))]:
            raw = run_js("""
const a = new Float32Array(x.length), b = a.slice()
new Water().process(x, a, b, voices.""" + name + """)
process.stdout.write(Buffer.concat([Buffer.from(a.buffer), Buffer.from(b.buffer)]))
""", x)
            a,b = np.frombuffer(raw,dtype='<f4').reshape(2,-1)
            side = (a-b)/2
            if name == 'Cavity':
                self.assertFalse(side[:42000].any())
                self.assertGreater(np.std(side[-4800:]), .001)
            self.assertGreater(np.std(side[-4800:]), 3*np.std(side[4800:9600]))
            np.testing.assert_array_equal(a,process(x, spread=1.2, **knobs))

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
