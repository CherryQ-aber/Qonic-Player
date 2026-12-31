"""Offline spectral-flux evidence. This module proposes no beat timestamps."""
from dataclasses import dataclass
import numpy as np


@dataclass
class Evidence:
    step: float
    low: np.ndarray
    broad: np.ndarray

    def periodicity(self, period):
        lag = round(period / self.step)
        if not 0 < lag < len(self.low) // 3:
            return 0.0
        scores = []
        for envelope in (self.low, self.broad):
            if envelope.std() > 1e-6:
                scores.append(float(np.corrcoef(envelope[:-lag], envelope[lag:])[0, 1]))
        return max(0.0, *scores) if scores else 0.0

    def phase(self, origin, period, start, end):
        """Compare aligned and half-shifted low/broad onset energy within ±25 ms."""
        centers = origin + np.arange(np.ceil((start - origin) / period),
                                      np.ceil((end - origin) / period)) * period
        if len(centers) < 5:
            return None
        result = {}
        for label, env in (("low", self.low), ("broad", self.broad)):
            if len(env) < 2:
                continue
            times = np.arange(len(env)) * self.step
            offsets = np.linspace(-.025, .025, 5)
            means = [np.mean(np.max(np.interp(centers[:, None] + shift + offsets, times, env,
                                               left=0, right=0), axis=1))
                     for shift in (0, period / 2)]
            result[label] = [float(x) for x in means]
        return result or None

    def tempo_seeds(self):
        env = self.low + self.broad
        if len(env) < 100 or env.std() < 1e-6:
            return []
        signal = env - env.mean()
        fft = np.fft.rfft(signal, n=2 * len(signal))
        correlation = np.fft.irfft(abs(fft) ** 2)[:len(signal)]
        lo, hi = round(.27 / self.step), min(len(signal) - 1, round(1.1 / self.step))
        peaks = [i for i in range(lo, hi) if correlation[i] > correlation[i-1]
                 and correlation[i] >= correlation[i+1] and correlation[i] > .06 * correlation[0]]
        peaks.sort(key=lambda x: correlation[x], reverse=True)
        return [i * self.step for i in peaks[:5]]


def audio_evidence(pcm, rate):
    # Spectrum averaged across channels. Positive log-power differences suppress static tones.
    hop = max(1, round(rate * .010))
    fft_size = 2048
    window = np.hanning(fft_size).astype(np.float32)
    mono = pcm.mean(axis=1, dtype=np.float32)
    blocks = np.lib.stride_tricks.sliding_window_view(
        np.pad(mono, (fft_size // 2, fft_size // 2)), fft_size
    )[::hop]
    freq = np.fft.rfftfreq(fft_size, 1/rate)
    bands = [(freq >= lo) & (freq < hi) for lo, hi in ((35, 155), (155, 650), (650, 3200), (3200, 9500))]
    rows = []
    for offset in range(0, len(blocks), 512):
        power = abs(np.fft.rfft(blocks[offset:offset+512] * window)) ** 2
        rows.append(np.stack([np.log1p(power[:, mask].mean(axis=1)) for mask in bands], axis=1))
    levels = np.concatenate(rows)
    flux = np.maximum(0, np.diff(levels, axis=0, prepend=levels[:1]))
    flux = np.minimum(4, flux / np.maximum(1e-4, np.percentile(flux, 90, axis=0)))
    return Evidence(hop / rate, flux[:, 0], flux.mean(axis=1))
