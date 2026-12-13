r"""An audible decomposition of a synthetic driven amp with gain recovery.

From the project root, supply a new folder for the standalone listening page and fitted IR.
    .\.venv\Scripts\python.exe -m research.amp_study personal\ir-decomposition
"""

import base64
import json
from pathlib import Path
import sys

import numpy as np
from scipy import signal

from research import decompose as d, irs
from research.irs import RATE, SHORT


def amp(x, cab):
    """The target has stronger clipping and slower gain recovery than the fitted model."""
    return signal.fftconvolve(np.tanh(6 * x) / (1 + 10 * d.envelope(x, .21)), cab)


def pluck(rng, midi, seconds, muted=False):
    t = np.arange(round(seconds * RATE)) / RATE
    hz = 440 * 2**((midi - 69 + rng.normal(0, .018)) / 12)
    phase = 2 * np.pi * hz * (t + .0005 * (1 - np.exp(-32 * t)))
    position = rng.uniform(.09, .21)
    y = np.zeros_like(t)
    for k in range(1, min(65, int(10500 / hz))):
        g = np.sin(np.pi * k * position) * np.sin(.17 * np.pi * k) / k**.85
        y += g * np.sin(k * phase * np.sqrt(1 + .00002 * k*k)) * np.exp(-(1.7 + .47*k + 19*muted) * t)
    y += .17 * rng.normal(size=len(t)) * np.exp(-230*t)
    return y * (1 - np.exp(-2000*t)) * np.minimum(1, (t[-1] - t) * 32)**2


def chord(rng, out, start, notes, duration, strength, muted=False):
    for i, midi in enumerate(notes):
        offset = round((start + .008*i) * RATE)
        note = pluck(rng, midi, duration, muted)
        out[offset:offset+len(note)] += strength * note


def training():
    """Different notes and dynamics from the audition loops, with broadband excitation."""
    rng = np.random.default_rng(39)
    x = np.zeros(26 * RATE)
    for i in range(50):
        root = rng.integers(38, 58)
        notes = [root, root+7, root+12, root+16][:rng.integers(1, 5)]
        chord(rng, x, .5*i, notes, rng.uniform(.24, .95), rng.uniform(.09, .63), i % 4 == 1)
    x[:25*RATE] += .012 * rng.normal(size=25*RATE)
    return x


def phrases():
    rng = np.random.default_rng(51)
    pair = np.zeros(3 * RATE - SHORT + 1)
    note = .19 * pluck(rng, 62, .67)
    for onset in (.10, 2.10):
        i = round(onset * RATE)
        pair[i:i+len(note)] = note
    chord(rng, pair, 1.19, [43, 50, 55, 59], .80, .50)
    riff = np.zeros(4 * RATE - SHORT + 1)
    for i, root in enumerate([40, 40, 43, 40, 40, 45, 43, 38]):
        muted = i in (0, 1, 3, 4)
        chord(rng, riff, .04 + i*.25, [root, root+7], .19, .46 if muted else .29, muted)
    for i, note in enumerate([40, 47, 52, 55, 59, 64]):
        chord(rng, riff, 2.04 + i*.25, [note], 1.8 - i*.25, .17 + i*.045)
    return pair, riff


def power(x):
    return np.sum(x*x, axis=-1)


def encode(parts, dry):
    """Match the dry preview to the target RMS. Keep one gain for all mixes."""
    dry = dry * np.sqrt(power(parts.sum(axis=0)) / power(dry))
    scale = .82 / max(np.abs(dry).max(), np.max(np.sum(np.abs(parts), axis=0)))
    raw = np.rint(np.vstack((parts, dry)) * scale * 2**23).astype("<i4")
    pcm = raw.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    return base64.b64encode(pcm).decode()


def analyse(pairs, examples, path, *, observed=slice(None)):
    """Fit on paired takes, then render only the separate examples for the page.

    For recordings we may need padding to align the data and keep filter tails.
    Exclude those synthetic samples from playback and evaluation.
    """
    fits = d.fit_takes(pairs)
    gram = np.zeros((4, 4))
    for x, y in pairs:
        parts = d.components(x, y, fits)
        gram += parts @ parts.T
    powers = np.diag(gram)
    norms = np.sqrt(np.outer(powers, powers))
    cross = np.max(np.abs(gram / norms - np.eye(4)))
    shares = powers / gram.sum()
    print("Fit energy fractions", shares, "Largest cross term", cross)
    clips = []
    for x, y in examples:
        parts = d.components(x, y, fits)[:, observed]
        target = y[observed]
        print("Relative RMS errors", np.sqrt(power(target - np.cumsum(parts[:3], axis=0)) / power(target)))
        clips.append(encode(parts, np.pad(x, (0, len(y) - len(x)))[:len(target)]))
    # Keep the shape of the fitted linear response, with headroom for the WAV.
    h = fits[0][0]
    peak = np.max(np.abs(np.fft.rfft(h, 16*SHORT)))
    irs.write_ir(path, h * (.89 / peak))
    return dict(clips=clips, shares=shares.tolist(), cross=float(cross), file=path.name,
                ir=base64.b64encode(path.read_bytes()).decode())


def synthetic(folder):
    cab = next(s.ir for s in irs.collection() if s.name == "Vintage 30")
    x = training()
    examples = [(dry, amp(dry, cab)) for dry in phrases()]
    data = analyse([(x, amp(x, cab))], examples, folder / "Fitted linear response.wav")
    return dict(data, name="Model amp", labels=["Same note twice", "Riff"],
                about="A synthetic guitar feeds a clipper with gain recovery and a hand-drawn Vintage 30 speaker IR.",
                fit="Fitted on 26 seconds of separate synthetic playing. Both loops use new performances.",
                pair=True)


def write_page(folder, studies):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    part = folder / "Listen.part"
    data = json.dumps(studies, allow_nan=False).replace("<", r"\u003c")
    part.write_text(template.replace("/*STUDY*/", data), encoding="utf-8")
    part.replace(folder / "Listen.html")


def export(folder):
    folder.mkdir(parents=True)
    write_page(folder, [synthetic(folder)])


if __name__ == "__main__":
    export(Path(sys.argv[1]))
