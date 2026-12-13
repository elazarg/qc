"""Fit a short IR, then add parallel branches for saturation and recovery.

All three fits use the same samples and unweighted squared error. Each branch
has its own unrestricted causal FIR. The output of a fit includes the whole
tail, so the target must include it too. Everything starts at rest.
"""

import numpy as np
from scipy import fft, linalg, signal

from research.irs import RATE, SHORT


def envelope(dry, seconds):
    """Mean absolute input with exponential decay, through the previous sample."""
    pole = np.exp(-1 / (RATE * seconds))
    return signal.lfilter([0, 1 - pole], [1, -pole], np.abs(dry))


def branches(dry):
    """One fixed choice of basis. Only the filters on these signals are fitted."""
    clipped = np.tanh(5 * dry)
    gain = 1 / (1 + 8 * envelope(dry, .18))
    return dry, clipped, clipped * (gain - 1)


def render(dry, filters):
    """Run a fitted model on a fresh performance, keeping the full decay."""
    return sum(signal.fftconvolve(x, h) for x, h in zip(branches(dry), filters))


def fit(dry, wet, taps=SHORT):
    """Fit one take, including the complete response to the last sample."""
    return fit_takes([(dry, wet)], taps)


def fit_takes(pairs, taps=SHORT):
    """Return the three successive fits, each a matrix of FIR coefficients.

    Each column of the design matrix is a delayed branch. Its Gram matrix
    consists of Toeplitz blocks, since we keep the tail. Build it directly
    from correlations without storing thousands of full-length waveforms.
    Leading blocks of its Cholesky factor solve the nested problems. Refit
    every earlier filter when adding a branch. Merely fitting the residual
    with the next branch would leave correlations between the increments.
    """
    if taps < 1:
        raise ValueError("Use at least one tap.")
    count = 3
    rhs = np.zeros((count, taps))
    lags = np.zeros((count, count, taps))
    # Sum correlations across independent takes. There is no carry-over of
    # filter state or envelope between the end of one and the next attack.
    for dry, wet in pairs:
        dry, wet = np.asarray(dry, dtype=float), np.asarray(wet, dtype=float)
        if dry.ndim != 1 or len(dry) < taps or wet.shape != (len(dry) + taps - 1,):
            raise ValueError("Use mono input and aligned output including the full filter tail.")
        n = fft.next_fast_len(len(wet))
        feeds = [fft.rfft(x, n) for x in branches(dry)]
        target = fft.rfft(wet, n)
        for i, x in enumerate(feeds):
            conj = x.conj()
            rhs[i] += fft.irfft(target * conj, n)[:taps]
            for j in range(i + 1):
                corr = fft.irfft(feeds[j] * conj, n)
                lags[i, j] += corr[:taps]
                if j != i:
                    lags[j, i, 0] += corr[0]
                    lags[j, i, 1:] += corr[::-1][:taps - 1]
    size = count * taps
    gram = np.empty((size, size), order="F")
    for i in range(count):
        for j in range(i + 1):
            gram[i*taps:(i+1)*taps, j*taps:(j+1)*taps] = linalg.toeplitz(
                lags[i, j], lags[j, i])
    rhs = rhs.ravel()
    try:
        lower = linalg.cholesky(gram, lower=True, overwrite_a=True, check_finite=False)
    except np.linalg.LinAlgError as exc:
        raise ValueError("The input needs more variation in notes and level to separate the branches.") from exc
    return tuple(linalg.cho_solve((lower[:n, :n], True), rhs[:n]).reshape(-1, taps)
                 for n in range(taps, size + 1, taps))


def components(dry, wet, fits):
    """Three changes between consecutive fits, then what the richest fit missed."""
    linear, shaped, history = (render(dry, filters) for filters in fits)
    return np.stack((linear, shaped - linear, history - shaped, wet - history))
