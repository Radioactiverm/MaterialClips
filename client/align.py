"""Find where one recording sits inside another, from the sound itself."""
import subprocess

import numpy as np

from common import RATE


def decode(path, stream="0:a:0", channels=1):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", stream, "-ac", str(channels), "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True, timeout=300).stdout
    a = np.frombuffer(raw, np.float32)
    return a if channels == 1 else a.reshape(-1, channels)


def _whiten(x):
    d = np.diff(x, prepend=x[:1])            # flatten the spectrum so bass does not blur the peak
    return d - d.mean()


def find_offset(ref, hay):
    """-> (offset of ref in hay in samples, match 0..1)."""
    if len(ref) < RATE // 2 or len(hay) < len(ref):
        return 0, 0.0
    a, b = _whiten(ref).astype(np.float64), _whiten(hay).astype(np.float64)
    ea = float((a * a).sum())
    if ea < 1e-9:
        return 0, 0.0
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    cc = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)[:len(b) - len(a) + 1]
    cs = np.concatenate(([0.0], np.cumsum(b * b)))
    eb = cs[len(a):] - cs[:-len(a)]
    score = cc / np.sqrt(np.maximum(eb, ea * 1e-6) * ea)
    i = int(score.argmax())
    return i, float(score[i])


def verify(ref, cand):
    """Share of the loud half-seconds of ref that really match cand at the same position."""
    k, good, loud = RATE // 2, 0, 0
    a, b = _whiten(ref), _whiten(cand)
    lim = np.sqrt((a * a).mean()) * .3
    for i in range(0, min(len(a), len(b)) - k + 1, k):
        x, y = a[i:i + k], b[i:i + k]
        if np.sqrt((x * x).mean()) < lim:
            continue
        loud += 1
        good += float((x * y).sum()) / (float(np.sqrt((x * x).sum() * (y * y).sum())) + 1e-12) > .2
    return good / loud if loud else 0.0
