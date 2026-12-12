r"""Hand-drawn impulse responses. Run from the repository root with a new output folder:

    .\.venv\Scripts\python.exe research\irs.py personal\ir-sketches

The short files fit the 1,024 samples described under Impulse Response Truncation
in https://neuraldsp.com/manual/quad-cortex. The longer studies need a software convolver.
No recordings, downloaded IRs, audio device or connection to the unit.
"""

from dataclasses import dataclass
from pathlib import Path
import sys
import wave

import numpy as np
from scipy import signal

RATE = 48_000
SHORT = 1024

# Rough relative dB read by eye from Celestion's 8 ohm plots, small wiggles left out.
# https://celestion.com/product/{vintage-30,g12m-greenback,celestion-blue,g12t-75}/
# The same imagined baffle and mic follow each trace, so only the driver varies.
HZ = (20, 50, 75, 100, 160, 250, 400, 650, 900, 1100, 1300, 1500, 1800, 2300,
      2750, 3200, 3800, 4500, 5000, 6000, 7200, 9000, 12000, 16000, 20000)
SPEAKERS = {
    "Vintage 30": (-24, -12, -8, -5, -3, -1, -2, 1, 0, -1, -2, 1, 1, 6, 2, 5, 4, 1, -4, -14, -19, -22, -27, -24, -25),
    "G12M Greenback": (-32, -14, -8, -5, -3, -3, -4, -1, 0, -2, -3, -4, 1, 5, 1, 7, 4, 1, -1, -10, -22, -20, -26, -25, -27),
    "Blue": (-23, -12, -7, -4, -2, -1, -2, 1, 2, -1, -3, -5, 3, 7, 4, 5, 5, 2, 1, -5, -20, -18, -25, -31, -32),
    "G12T-75": (-26, -13, -8, -5, -3, -2, -3, -1, 0, -2, -5, 0, 0, 7, 3, 5, -2, -4, -3, -12, -24, -19, -28, -24, -21),
}


@dataclass(frozen=True)
class Sketch:
    name: str
    note: str
    ir: np.ndarray

    @property
    def folder(self):
        return "Quad Cortex" if len(self.ir) == SHORT else "Software only"


def voiced(points):
    """A minimum-phase filter from (Hz, dB) points. Fold the cepstrum onto positive time
    so a sharp attack can use the whole short window for its decay."""
    size = 16384
    hz, db = np.array(points).T
    f = np.fft.rfftfreq(size, 1 / RATE)
    curve = np.interp(np.log2(np.maximum(f, 1)), np.log2(hz), db)
    cep = np.fft.irfft(curve * (np.log(10) / 20))
    cep[1:size // 2] *= 2
    cep[size // 2 + 1:] = 0
    return np.fft.irfft(np.exp(np.fft.rfft(cep)))[:SHORT]


def paths(source, *echoes):
    """Copies of the source, delayed in milliseconds. A negative gain reverses polarity."""
    out = source.copy()
    for ms, gain in echoes:
        delay = round(ms * RATE / 1000)
        out[delay:] += gain * source[:-delay]
    return out


def speaker(curve):
    # Near-mic bass lift and a gentle off-axis roll-off.
    mic = np.interp(np.log2(HZ), np.log2([20, 105, 330, 1900, 4600, 8500, 20000]),
                    [-12, 6, 0, 0, -3, -8, -16])
    return paths(voiced(list(zip(HZ, mic + curve))), (0.32, -0.14), (0.91, 0.11), (2.7, -0.07))


def stairwell(n):
    """Early wall and landing reflections. The long version adds a diffuse, darker tail."""
    taps = np.zeros(n)
    taps[0] = 1
    room = paths(taps, (2.3, 0.48), (4.7, -0.54), (6.4, 0.35), (8.8, 0.46),
                 (11.7, -0.33), (13.2, 0.29), (15.1, -0.35), (17.6, 0.24))
    if n > SHORT:
        t = np.arange(n) / RATE
        noise = np.random.default_rng(132).normal(size=n)
        dark = signal.sosfilt(signal.butter(2, 3200, fs=RATE, output="sos"), noise)
        room += (t > 0.018) * np.exp(-6.9 * t / 0.93) * (0.05 * dark + 0.019 * noise * np.exp(-12 * t))
    return room


def glass(n):
    """A bank of damped resonances on E, B, F sharp and G. A pick click excites the whole chord."""
    t = np.arange(n) / RATE
    result = np.zeros(n)
    for midi, level in [(64, 1), (71, 0.8), (78, 0.55), (79, 0.48), (88, 0.42), (95, 0.27), (102, 0.2)]:
        hz = 440 * 2 ** ((midi - 69) / 12)
        decay = (0.038 if n == SHORT else 1.8) / (1 + hz / 2700)
        result += level * np.cos(2 * np.pi * hz * t) * np.exp(-6.9 * t / decay)
    return result


def flight(n):
    """Spread a transient by frequency. Reversing the finished samples keeps the magnitude exact."""
    t = np.arange(n) / RATE
    sweep = signal.chirp(t, 160, t[-1], 6600)
    return sweep * signal.windows.tukey(n, 0.17) / (1 + 3 * t / t[-1])


def finish(ir):
    """Fade any residual decay and leave at least 1 dB of sine-wave headroom."""
    ir = ir.copy()
    fade = min(180, len(ir) // 5)
    ir[-fade:] *= np.cos(np.linspace(0, np.pi / 2, fade)) ** 2
    peak = np.max(np.abs(np.fft.rfft(ir, n=8 * len(ir))))
    return ir * (0.89 / peak)


def collection():
    for (name, curve), note in zip(SPEAKERS.items(), (
        "Listen for two ridges around 2.3 and 3.2 kHz on a driven chord.",
        "A dip below 2 kHz gives the upper bite more room. Try a bent double stop.",
        "The top holds on longer near 5 kHz. Try open strings against fretted notes.",
        "A strong 2.3 kHz peak drops away early. Try a muted low riff.",
    )):
        yield Sketch(name, note, finish(speaker(curve)))

    split = voiced([(20, -42), (60, -14), (108, 5), (170, 1), (440, -8), (830, -5),
                    (1470, 3), (1980, -2), (2530, 5), (4040, 0), (5400, -14), (10000, -44)])
    yield Sketch("Split Stack", "An imaginary 15 and 8 inch pair. A deep hollow separates thump from pick.",
                 finish(paths(split, (0.6, -0.23), (1.8, 0.15))))
    felt = voiced([(20, -33), (65, -8), (140, 2), (355, 4), (740, 1), (1100, 3),
                   (1840, -4), (2300, -3), (3700, -19), (6400, -38), (15000, -65)])
    yield Sketch("Felt", "A felt-lined single 15. Try the bridge pickup with the tone wide open.", finish(felt))
    porcelain = voiced([(30, -45), (115, -9), (210, 2), (510, -3), (1320, -1), (1780, 6),
                        (2620, -3), (3630, 6), (3900, 2), (5630, 5), (7300, -13), (15000, -42)])
    yield Sketch("Porcelain", "Two brittle little cones. Listen for the high ping on a light arpeggio.",
                 finish(paths(porcelain, (0.55, 0.29))))
    side = voiced([(20, -32), (80, -4), (135, 3), (300, -2), (930, 3), (1810, -1),
                   (3000, 2), (4100, -3), (5200, -15), (11000, -44)])
    yield Sketch("Side Door", "An open back facing a hard corner. The back wave cuts a comb through the mids.",
                 finish(paths(side, (1.36, -0.68), (3.53, 0.27), (6.6, -0.19))))

    cedar = voiced([(20, -35), (70, -10), (106, 8), (145, -4), (194, 7), (265, -1),
                    (348, 4), (515, -5), (880, 0), (1580, -4), (3300, 3), (7200, 0), (18000, -20)])
    yield Sketch("Cedar Box", "An acoustic body sketch. Try clean fingerpicking and listen for the low knock.",
                 finish(paths(cedar, (0.78, -0.24), (1.26, 0.13))))
    phone = voiced([(65, -62), (330, -22), (590, -4), (850, 0), (1530, -3), (2340, 7),
                    (3050, 0), (3550, -22), (7000, -51)])
    yield Sketch("Receiver", "A tiny telephone earpiece. Put it on one pass of a doubled riff.", finish(phone))
    vowel = voiced([(35, -32), (180, -8), (500, -12), (760, 9), (932, -3), (1160, 7),
                    (1650, -12), (2630, 2), (3300, -8), (5400, -25), (11000, -46)])
    yield Sketch("Open Mouth", "Fixed ah vowel. Bend a single note through the two lower formants.", finish(vowel))
    yield Sketch("Stairwell", "Just the first seven reflections. Try short chords with space in between.",
                 finish(stairwell(SHORT)))

    yield Sketch("E Glass", "A short E minor add9 ring. Tap the muted strings to excite it.", finish(glass(SHORT)))
    delay = RATE / (440 * 2 ** ((40 - 69) / 12))
    hollow = np.zeros(SHORT)
    hollow[0] = 1
    hollow[round(delay)] = -1
    yield Sketch("Hollow E", "One low E period, subtracted. Alternate an open sixth string with the first fret.",
                 finish(hollow))
    for n in (SHORT, 14400):
        up = finish(flight(n))
        yield Sketch("Upstroke", "Lows arrive first. Try the taps, then switch to Downstroke.", up)
        yield Sketch("Downstroke", "Highs arrive first. Same magnitude as Upstroke, reversed in time.", up[::-1])
    yield Sketch("Stairwell", "The seven reflections open into a dark, diffuse tail.", finish(stairwell(RATE)))
    yield Sketch("E Glass", "Let the E minor add9 chord ring between isolated hits.", finish(glass(2 * RATE)))


def write_ir(path, ir):
    """Little-endian 24-bit PCM. Build beside the destination before publishing the WAV."""
    part = path.with_suffix(".part")
    samples = np.rint(ir * 2**23).astype("<i4")
    with wave.open(str(part), "wb") as file:
        file.setparams((1, 3, RATE, 0, "NONE", ""))
        file.writeframes(samples.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
    part.replace(path)


def export(folder):
    folder.mkdir(parents=True)
    for number, sketch in enumerate(collection(), 1):
        target = folder / sketch.folder
        target.mkdir(exist_ok=True)
        write_ir(target / f"{number:02} {sketch.name}.wav", sketch.ir)


if __name__ == "__main__":
    export(Path(sys.argv[1]))
