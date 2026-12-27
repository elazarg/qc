r"""Build a standalone guitar effect, optionally including local dry WAVs.

    .\.venv\Scripts\python.exe -m research.water personal\water-player [dry.wav ...]

The browser can also open a new recording or run the effect live. The audio
stays in the page. Keep players containing personal takes out of the repo.
"""

import base64
import json
from pathlib import Path
import sys

import numpy as np
from scipy.io import wavfile


def clip(name, samples):
    """One constant gain per recording. Fade just the edges of the loop."""
    x = np.array(samples, dtype=float, copy=True)
    if x.ndim != 1 or len(x) < 480 or not np.isfinite(x).all() or not x.any():
        raise ValueError("Use a mono recording with a signal.")
    x *= .32 / np.max(np.abs(x))
    ramp = np.linspace(0, 1, 240)
    x[:240] *= ramp
    x[-240:] *= ramp[::-1]
    raw = np.rint(x * 32768).astype('<i2').tobytes()
    return dict(name=name, audio=base64.b64encode(raw).decode())


def read_clip(path):
    rate, data = wavfile.read(path)
    if rate != 48000:
        raise ValueError("Use a 48 kHz WAV or open the file in the player.")
    return clip(path.stem, data if data.ndim == 1 else data[:, 0])


def write_page(folder, clips):
    source = Path(__file__)
    template = source.with_suffix(".html").read_text(encoding="utf-8")
    code = source.with_suffix(".js").read_text(encoding="utf-8")
    data = json.dumps(clips).replace("<", r"\u003c")
    page = template.replace("/*PROCESSOR*/", code).replace("/*CLIPS*/", data)
    part = folder / "Water.part"
    part.write_text(page, encoding="utf-8")
    part.replace(folder / "Water.html")


if __name__ == "__main__":
    target = Path(sys.argv[1])
    clips = [read_clip(Path(path)) for path in sys.argv[2:]]
    target.mkdir(parents=True)
    write_page(target, clips)
