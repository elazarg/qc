"""Offline pitch comparison for a single, already isolated 48 kHz guitar note.

Supply a rough fundamental and the part of the note with a reliable pitch.
Keep the pick, the timing of the harmonics and the unpitched residue in place.
"""

import numpy as np
from scipy import signal

RATE = 48000


def contour(samples, approx_hz, start, stop):
    """Estimate Hz from the phase of the fundamental between two times in seconds."""
    t = np.arange(len(samples))/RATE
    band = signal.butter(5, [approx_hz*.68, approx_hz*1.35], btype='bandpass',
                         fs=RATE, output='sos')
    fundamental = signal.sosfiltfilt(band, samples)
    phase = np.unwrap(np.angle(signal.hilbert(fundamental)))
    # Differentiate over 16 ms to suppress cycle-to-cycle ripple.
    hz = signal.savgol_filter(phase, 769, 2, deriv=1, delta=2*np.pi/RATE)
    a, b = round(start*RATE), round(stop*RATE)
    if not 0 <= a < b <= len(samples) or not np.all(hz[a:b] > 0):
        raise ValueError("Choose a continuous pitched part of one note.")
    # Extend the edge frequencies through the pick noise and final mute.
    return np.interp(t, t[a:b], hz[a:b])


def retune(samples, hz, target):
    """Change only the common pitch contour of harmonics of an isolated note.

    Demodulate each harmonic into a slowly varying complex amplitude. Keep
    that amplitude and change the carrier phase. Adding the difference back
    to the source keeps the residual and leaves identical pitches untouched.
    """
    source = np.asarray(samples, dtype=float)
    hz = np.asarray(hz, dtype=float)
    target = np.broadcast_to(target, source.shape)
    if source.ndim != 1 or hz.shape != source.shape or not np.all((target > 0) & (hz > 0)):
        raise ValueError("Use a mono note and positive pitch contours of the same length.")
    phase = np.cumsum(hz)*(2*np.pi/RATE)
    shift = np.cumsum(target-hz)*(2*np.pi/RATE)
    limit = max(np.max(hz), np.max(target))
    smooth = signal.butter(5, .38*np.min(hz), fs=RATE, output='sos')
    y = source.copy()
    for n in range(1, min(32, int(.46*RATE/limit))+1):
        carrier = np.exp(1j*n*phase)
        amplitude = signal.sosfiltfilt(smooth, 2*source*carrier.conj())
        y += (amplitude*carrier*np.expm1(1j*n*shift)).real
    return y
