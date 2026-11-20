"""Procedurally synthesized sound effects and music for Ember Wilds.

Everything is generated with numpy at startup - no audio files needed.
"""

import random

import numpy as np
import pygame

SR = 22050
TAU = 2 * np.pi


# ---------------------------------------------------------------- synthesis helpers
def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def n_samples(dur):
    return max(1, int(dur * SR))


def osc(freq, dur, wave="sine"):
    n = n_samples(dur)
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    ph = TAU * np.cumsum(f) / SR
    if wave == "sine":
        return np.sin(ph)
    cyc = (ph / TAU) % 1.0
    if wave == "square":
        return np.where(cyc < 0.5, 0.6, -0.6)
    if wave == "saw":
        return 2 * cyc - 1
    if wave == "tri":
        return 2 * np.abs(2 * cyc - 1) - 1
    raise ValueError(wave)


def sweep(f0, f1, dur):
    return np.geomspace(f0, f1, n_samples(dur))


def noise(dur, seed=None):
    rng = np.random.default_rng(seed)
    return rng.uniform(-1, 1, n_samples(dur))


def lowpass(x, k):
    if k <= 1:
        return x
    return np.convolve(x, np.ones(k) / k, mode="same")


def highpass(x, k):
    return x - lowpass(x, k)


def env(dur, attack=0.005, decay=8.0, release=0.01):
    n = n_samples(dur)
    t = np.arange(n) / SR
    e = np.minimum(t / max(attack, 1e-4), 1.0) * np.exp(-t * decay)
    r = min(n, n_samples(release))
    e[n - r:] *= np.linspace(1, 0, r)
    return e


def mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def concat(*parts, gap=0.0):
    pad = np.zeros(n_samples(gap)) if gap else None
    seq = []
    for p in parts:
        seq.append(p)
        if pad is not None:
            seq.append(pad)
    return np.concatenate(seq)


def echo(x, delay=0.12, fb=0.35, taps=3):
    d = n_samples(delay)
    out = np.concatenate([x, np.zeros(d * taps)])
    for i in range(1, taps + 1):
        out[d * i:d * i + len(x)] += x * fb ** i
    return out


def to_sound(x, vol=1.0):
    peak = np.max(np.abs(x)) or 1.0
    x = np.clip(x / peak * vol, -1, 1)
    data = (x * 32767).astype(np.int16)
    channels = pygame.mixer.get_init()[2]
    if channels > 1:
        data = np.repeat(data[:, None], channels, axis=1)
    return pygame.sndarray.make_sound(np.ascontiguousarray(data))


# ---------------------------------------------------------------- sound effects
def build_sfx():
    s = {}

    def variants(fn, pitches=(0.92, 1.0, 1.08)):
        return [fn(p) for p in pitches]

    s["swing"] = variants(lambda p: to_sound(
        highpass(lowpass(noise(0.16), int(4 / p)), 40) * np.sin(np.linspace(0, np.pi, n_samples(0.16))) ** 2, 0.35))
    s["hit"] = variants(lambda p: to_sound(mix(
        osc(sweep(190 * p, 55, 0.14), 0.14) * env(0.14, decay=22),
        lowpass(noise(0.06), 3) * env(0.06, decay=50) * 0.7), 0.6))
    s["crit"] = [to_sound(mix(
        osc(sweep(260, 60, 0.2), 0.2) * env(0.2, decay=15),
        osc(1400, 0.12, "square") * env(0.12, decay=35) * 0.25,
        lowpass(noise(0.08), 2) * env(0.08, decay=40) * 0.8), 0.7)]
    s["chop"] = variants(lambda p: to_sound(mix(
        osc(sweep(320 * p, 210 * p, 0.08), 0.08, "tri") * env(0.08, decay=45),
        lowpass(noise(0.07), 12) * env(0.07, decay=60) * 1.2), 0.55))
    s["stone"] = variants(lambda p: to_sound(mix(
        osc(sweep(1100 * p, 800 * p, 0.05), 0.05, "square") * env(0.05, decay=70) * 0.5,
        highpass(noise(0.05), 6) * env(0.05, decay=80)), 0.45))
    s["rustle"] = [to_sound(
        highpass(lowpass(noise(0.25), 2), 30) * env(0.25, attack=0.03, decay=10)
        * (0.6 + 0.4 * np.sin(np.linspace(0, 40, n_samples(0.25)))), 0.35)]
    s["pickup"] = [to_sound(concat(
        osc(660, 0.06, "tri") * env(0.06, decay=25),
        osc(990, 0.09, "tri") * env(0.09, decay=20)), 0.35)]
    s["hurt"] = variants(lambda p: to_sound(mix(
        osc(sweep(240 * p, 100 * p, 0.2), 0.2, "square") * env(0.2, decay=12),
        lowpass(noise(0.1), 4) * env(0.1, decay=30) * 0.5), 0.55), (0.95, 1.05))
    s["die"] = variants(lambda p: to_sound(mix(
        osc(sweep(320 * p, 70, 0.35), 0.35, "saw") * env(0.35, decay=8) * 0.6,
        lowpass(noise(0.25), 6) * env(0.25, decay=14)), 0.5))
    s["squeak"] = [to_sound(osc(sweep(1400, 2200, 0.08), 0.08, "tri") * env(0.08, decay=20), 0.3)]
    s["eat"] = [to_sound(concat(
        *[lowpass(noise(0.05, seed=i), 3) * env(0.05, decay=60) for i in range(3)], gap=0.05), 0.4)]
    s["drink"] = [to_sound(concat(
        *[osc(sweep(250 + i * 60, 650 + i * 80, 0.07), 0.07) * env(0.07, decay=30) for i in range(3)],
        gap=0.03), 0.4)]
    s["build"] = [to_sound(concat(
        *[mix(osc(sweep(220, 150, 0.07), 0.07, "tri") * env(0.07, decay=50),
              lowpass(noise(0.06), 10) * env(0.06, decay=60)) for _ in range(2)], gap=0.08), 0.6)]
    s["craft"] = [to_sound(echo(concat(
        *[osc(midi(m), 0.08, "tri") * env(0.08, decay=18) for m in (72, 76, 79)]), 0.09, 0.3), 0.4)]
    s["levelup"] = [to_sound(echo(concat(
        *[mix(osc(midi(m), 0.12, "square") * 0.4, osc(midi(m + 12), 0.12)) * env(0.12, decay=10)
          for m in (60, 64, 67, 72)],
        mix(osc(midi(76), 0.5, "square") * 0.4, osc(midi(84), 0.5)) * env(0.5, decay=5)), 0.14, 0.35), 0.45)]
    s["select"] = [to_sound(concat(
        osc(midi(79), 0.05, "tri") * env(0.05, decay=30),
        osc(midi(84), 0.12, "tri") * env(0.12, decay=18)), 0.35)]
    s["error"] = [to_sound(osc(140, 0.1, "square") * env(0.1, decay=20), 0.16)]
    s["heal"] = [to_sound(echo(mix(
        osc(sweep(400, 900, 0.3), 0.3) * env(0.3, attack=0.05, decay=6),
        osc(sweep(600, 1350, 0.3), 0.3) * env(0.3, attack=0.05, decay=6) * 0.5), 0.1, 0.3), 0.35)]
    s["spit"] = [to_sound(mix(
        osc(sweep(700, 180, 0.16), 0.16) * env(0.16, decay=14),
        highpass(noise(0.1), 3) * env(0.1, decay=35) * 0.6), 0.4)]
    s["stoke"] = [to_sound(
        lowpass(noise(0.5), 5) * env(0.5, attack=0.08, decay=5)
        + highpass(noise(0.5), 2) * (np.random.default_rng(1).random(n_samples(0.5)) > 0.995) * 0.8, 0.6)]
    s["break"] = [to_sound(mix(
        lowpass(noise(0.4), 8) * env(0.4, decay=9),
        osc(sweep(150, 50, 0.3), 0.3, "tri") * env(0.3, decay=10)), 0.6)]
    s["death"] = [to_sound(echo(
        osc(sweep(440, 90, 1.6) * (1 + 0.02 * np.sin(np.linspace(0, 60, n_samples(1.6)))), 1.6, "tri")
        * env(1.6, attack=0.02, decay=1.5), 0.25, 0.4), 0.55)]
    gong = mix(*[osc(f, 3.0) * env(3.0, attack=0.01, decay=d) * a
                 for f, d, a in ((98, 1.2, 1.0), (98 * 2.4, 1.8, 0.5), (98 * 3.9, 2.5, 0.3), (98 * 5.4, 3.5, 0.15))])
    s["night"] = [to_sound(gong, 0.55)]
    s["dawn"] = [to_sound(echo(concat(
        *[osc(midi(m), 0.4) * env(0.4, attack=0.01, decay=4) for m in (72, 76, 79, 84)]), 0.2, 0.35), 0.35)]
    s["roar"] = [to_sound(np.tanh(3 * mix(
        osc(sweep(95, 55, 1.1) * (1 + 0.08 * np.sin(np.linspace(0, 90, n_samples(1.1)))), 1.1, "saw"),
        lowpass(noise(1.1), 6) * 0.8) * env(1.1, attack=0.08, decay=2.5)), 0.6)]
    s["revive"] = s["heal"]

    # looping campfire crackle
    dur = 3.0
    rng = np.random.default_rng(5)
    crackle = lowpass(noise(dur, 6), 30) * 0.4
    pops = np.zeros(n_samples(dur))
    for _ in range(26):
        i = rng.integers(0, len(pops) - 600)
        pops[i:i + 600] += highpass(noise(600 / SR), 2) * env(600 / SR, decay=150) * rng.uniform(0.5, 1.5)
    fire = crackle + pops
    fade = n_samples(0.05)
    fire[:fade] *= np.linspace(0, 1, fade)
    fire[-fade:] *= np.linspace(1, 0, fade)
    s["crackle"] = [to_sound(fire, 0.5)]
    return s


# ---------------------------------------------------------------- music
def _render_loop(length, events, tail=4.0):
    """events: list of (start_seconds, samples). Notes ringing past the end wrap to the start."""
    n = n_samples(length)
    buf = np.zeros(n + n_samples(tail))
    for start, x in events:
        i = int(start * SR)
        end = min(len(buf), i + len(x))
        buf[i:end] += x[:end - i]
    out = buf[:n].copy()
    out[:len(buf) - n] += buf[n:]
    return out


def _note(freq, dur, wave, vol, attack, decay, release=0.05):
    return osc(freq, dur, wave) * env(dur, attack=attack, decay=decay, release=release) * vol


def build_day_music():
    rng = random.Random(11)
    beat = 60 / 96
    bar = beat * 4
    chords = [(48, [60, 64, 67]), (45, [57, 60, 64]), (41, [57, 60, 65]), (43, [55, 59, 62])]
    scale = [72, 74, 76, 79, 81, 84]
    events = []
    t = 0.0
    for root, tones in chords:
        for b in range(2):
            bt = t + b * bar
            for m in tones:
                events.append((bt, _note(midi(m), bar + 0.4, "tri", 0.05, 0.6, 0.4, 0.4)))
            for k in (0, 2, 2.5):
                events.append((bt + k * beat, _note(midi(root - 12 if k else root), beat * 0.9, "tri", 0.2, 0.01, 3)))
            for k in range(8):
                if rng.random() < 0.5:
                    pool = [m for m in scale if (m % 12) in {x % 12 for x in tones}] or scale
                    m = rng.choice(pool if rng.random() < 0.7 else scale)
                    pluck = mix(_note(midi(m), 1.2, "sine", 0.1, 0.004, 4.5),
                                _note(midi(m) * 2, 0.6, "tri", 0.025, 0.004, 8))
                    events.append((bt + k * beat / 2, pluck))
            for k in range(8):
                hat = highpass(noise(0.04), 2) * env(0.04, decay=90) * (0.035 if k % 2 else 0.018)
                events.append((bt + k * beat / 2, hat))
        t += 2 * bar
    out = _render_loop(t, events)
    return echo(out, 0.21, 0.25, 2)[:len(out)]


def build_night_music():
    rng = random.Random(23)
    beat = 60 / 64
    bar = beat * 4
    chords = [(45, [57, 60, 64]), (41, [53, 57, 60]), (38, [50, 53, 57]), (40, [52, 56, 59])]
    scale = [69, 71, 72, 74, 76, 77, 81]
    events = []
    t = 0.0
    for root, tones in chords:
        for b in range(2):
            bt = t + b * bar
            for m in tones:
                pad = lowpass(osc(midi(m), bar + 1.0, "saw"), 40) * env(bar + 1.0, attack=1.2, decay=0.3, release=0.8)
                events.append((bt, pad * 0.045))
            events.append((bt, _note(midi(root - 12), bar + 0.5, "sine", 0.22, 0.4, 0.3, 0.5)))
            for off in (0.0, 0.28):
                thump = osc(sweep(65, 38, 0.18), 0.18) * env(0.18, decay=18) * 0.35
                events.append((bt + off, thump))
            for k in range(4):
                if rng.random() < 0.35:
                    f = midi(rng.choice(scale))
                    bell = mix(_note(f, 2.0, "sine", 0.07, 0.003, 2.2), _note(f * 2.76, 1.0, "sine", 0.02, 0.003, 5))
                    events.append((bt + k * beat + rng.choice((0, beat / 2)), bell))
        t += 2 * bar
    out = _render_loop(t, events, tail=5.0)
    return echo(out, 0.42, 0.35, 3)[:len(out)]


# ---------------------------------------------------------------- player
class Audio:
    """Plays sound effects, crossfaded day/night music, and campfire ambience.

    Fails silently (no sound) if the audio device can't be opened.
    """

    def __init__(self):
        self.enabled = False
        self.muted = False
        self.sfx_vol = 0.7
        self.music_vol = 0.45
        self.current = None
        self.amb_level = 0.0
        self._last = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(SR, -16, 2, 512)
            pygame.mixer.set_num_channels(32)
            pygame.mixer.set_reserved(3)
            self.music_ch = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self.amb_ch = pygame.mixer.Channel(2)
            self.sounds = build_sfx()
            self.music = {"day": to_sound(build_day_music(), 0.8), "night": to_sound(build_night_music(), 0.8)}
        except (pygame.error, ValueError, TypeError) as exc:
            print(f"Audio disabled: {exc}")
            return
        self.enabled = True
        self._active = 0

    def play(self, name, vol=1.0):
        if not self.enabled or self.muted:
            return
        now = pygame.time.get_ticks()
        if now - self._last.get(name, -1000) < 45:
            return
        self._last[name] = now
        ch = random.choice(self.sounds[name]).play()
        if ch:
            ch.set_volume(min(1.0, vol * self.sfx_vol))

    def play_music(self, name, fade_ms=2500):
        if not self.enabled or name == self.current:
            return
        self.current = name
        old = self.music_ch[self._active]
        old.fadeout(fade_ms)
        if name is None:
            return
        self._active ^= 1
        ch = self.music_ch[self._active]
        ch.play(self.music[name], loops=-1, fade_ms=fade_ms)
        ch.set_volume(0 if self.muted else self.music_vol)

    def set_ambience(self, level):
        """level 0..1 - campfire crackle loudness."""
        if not self.enabled:
            return
        self.amb_level = level
        if level > 0.01 and not self.amb_ch.get_busy():
            self.amb_ch.play(self.sounds["crackle"][0], loops=-1)
        self.amb_ch.set_volume(0 if self.muted else level * self.sfx_vol)

    def toggle_mute(self):
        self.muted = not self.muted
        if not self.enabled:
            return
        for ch in self.music_ch:
            ch.set_volume(0 if self.muted else self.music_vol)
        self.amb_ch.set_volume(0 if self.muted else self.amb_level * self.sfx_vol)
