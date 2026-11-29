"""Generated sound theme `<Slug>-Sounds` ([sounds] generate): short chimes synthesized in the theme's mood.

A freedesktop sound theme = `index.theme` + `stereo/<event>.<ext>` (libcanberra, which KNotification uses,
plays WAV, Ogg and Oga). Plasma reads the theme name from kdeglobals `[Sounds] Theme`. Events we don't make fall
back along `Inherits=` (Ocean, then freedesktop).

Every event is a little score (notes as semitones above a root note) played by one voice:
- soft: a bell (inharmonic partials, long decay); crisp: a mallet (fast decay, a click);
- retro: a square-ish chip voice (odd harmonics, flat envelope); ambient: a slow, detuned pad.
The root note comes from the accent's hue, so two themes sound related but not identical; light themes play in
major, dark ones in a softer suspended scale. Pure Python (no numpy): sines by rotation, envelopes by a constant
decay factor per sample. Rendered files are cached by their parameters (~0.6 s for a whole theme otherwise).
"""
from __future__ import annotations

import colorsys
import hashlib
import io
import math
import os
import random
import shutil
import subprocess
import sys
import wave
from array import array
from pathlib import Path

from . import color
from .spec import Theme

RATE = 32000
VERSION = 1                         # bump when the synthesis changes (cache key)
EXTS = (".oga", ".ogg", ".wav")     # own sounds, best first

# event -> (what it is for, score). Score: list of (semitone, start s, length s, velocity 0..1);
# semitone "n" = noise burst (whoosh / shutter) instead of a note.
EVENTS: dict[str, tuple[str, list[tuple]]] = {
    "desktop-login": ("you log in", [(0, 0, .9, .7), (4, .12, .9, .7), (7, .24, .9, .7), (12, .36, 1.4, .9)]),
    "desktop-logout": ("you log out", [(12, 0, .7, .8), (7, .14, .7, .7), (4, .28, .7, .7), (0, .42, 1.2, .8)]),
    "service-login": ("a service connects", [(7, 0, .4, .6), (12, .1, .6, .7)]),
    "service-logout": ("a service disconnects", [(12, 0, .4, .6), (7, .1, .6, .6)]),
    "message-new-instant": ("a chat message", [(7, 0, .35, .8), (12, .09, .5, .8)]),
    "message-new-email": ("new mail", [(12, 0, .3, .7), (7, .1, .3, .6), (12, .2, .6, .8)]),
    "message-attention": ("something wants attention", [(12, 0, .3, .8), (16, .1, .5, .8)]),
    "message-highlight": ("you were mentioned", [(16, 0, .3, .7), (12, .08, .3, .6), (19, .16, .5, .8)]),
    "message-sent-instant": ("a message was sent", [(0, 0, .25, .5), (7, .06, .35, .5)]),
    "message-contact-in": ("a contact comes online", [(7, 0, .3, .6), (12, .1, .45, .7)]),
    "message-contact-out": ("a contact goes offline", [(12, 0, .3, .6), (7, .1, .45, .6)]),
    "dialog-information": ("information", [(7, 0, .5, .7), (12, .05, .7, .5)]),
    "dialog-question": ("a question", [(0, 0, .3, .7), (5, .12, .55, .8)]),
    "dialog-warning": ("a warning", [(6, 0, .3, .8), (6, .18, .5, .8)]),
    "dialog-warning-auth": ("a password is needed", [(4, 0, .3, .7), (9, .14, .5, .8)]),
    "dialog-error": ("an error", [(6, 0, .3, .9), (0, .14, .6, .9)]),
    "dialog-error-serious": ("a serious error", [(7, 0, .25, .9), (1, .12, .25, .9), (-5, .24, .7, 1)]),
    "dialog-error-critical": ("a critical error", [(7, 0, .2, 1), (1, .1, .2, 1), (-5, .2, .2, 1),
                                                   (-11, .3, .8, 1)]),
    "bell": ("the terminal bell", [(12, 0, .4, .7)]),
    "bell-window-system": ("a window rings", [(12, 0, .4, .7)]),
    "device-added": ("a device is plugged in", [(0, 0, .3, .7), (7, .1, .5, .8)]),
    "device-removed": ("a device is removed", [(7, 0, .3, .7), (0, .1, .5, .7)]),
    "power-plug": ("the charger is plugged in", [(-5, 0, .3, .7), (2, .1, .5, .8)]),
    "power-unplug": ("the charger is unplugged", [(2, 0, .3, .7), (-5, .1, .5, .7)]),
    "battery-low": ("the battery is low", [(4, 0, .25, .8), (0, .16, .5, .8)]),
    "battery-caution": ("the battery is almost empty", [(4, 0, .2, .9), (0, .12, .2, .9), (4, .3, .2, .9),
                                                        (0, .42, .5, .9)]),
    "battery-full": ("the battery is full", [(0, 0, .3, .6), (4, .08, .3, .6), (7, .16, .6, .7)]),
    "trash-empty": ("the trash is emptied", [("n", 0, .45, .7), (-5, .05, .5, .4)]),
    "audio-volume-change": ("the volume changes", [(12, 0, .08, .6)]),
    "button-pressed": ("a button is pressed", [(7, 0, .06, .5)]),
    "button-pressed-modifier": ("a modifier key is pressed", [(4, 0, .06, .45)]),
    "screen-capture": ("a screenshot is taken", [("n", 0, .07, .8), ("n", .09, .1, .6)]),
    "camera-shutter": ("a photo is taken", [("n", 0, .07, .8), ("n", .09, .1, .6)]),
    "completion-success": ("something finished", [(0, 0, .25, .7), (4, .07, .25, .7), (7, .14, .5, .8)]),
    "completion-partial": ("something partly finished", [(0, 0, .3, .7), (4, .1, .5, .7)]),
    "completion-fail": ("something failed", [(4, 0, .3, .8), (0, .14, .6, .8)]),
    "completion-rotation": ("work is still going on", [(7, 0, .15, .4)]),
    "outcome-success": ("it worked", [(0, 0, .25, .7), (7, .08, .25, .7), (12, .16, .6, .8)]),
    "outcome-failure": ("it didn't work", [(5, 0, .3, .8), (0, .14, .3, .8), (-7, .28, .6, .8)]),
    "alarm-clock-elapsed": ("an alarm or timer goes off", [(12, t, .18, .9) for t in (0, .22, .44, 1.0, 1.22, 1.44)]),
    "phone-incoming-call": ("a call comes in", [(s, t, .2, .8) for t, s in
                                                [(0, 7), (.15, 12), (.3, 7), (.45, 12), (1.2, 7), (1.35, 12),
                                                 (1.5, 7), (1.65, 12)]]),
    "theme-demo": ("the sound theme's sample", [(0, 0, .9, .7), (4, .12, .9, .7), (7, .24, .9, .7),
                                                (12, .36, 1.4, .9)]),
}

# other freedesktop / KDE event names that own sounds may use (no generated sound; Ocean's is used otherwise)
OTHER_EVENTS = {"complete-media-burn", "complete-media-error", "game-over-loser", "game-over-winner",
                "media-insert-request", "network-connectivity-established", "network-connectivity-lost",
                "suspend-error", "window-attention", "window-close", "window-new", "window-maximized",
                "window-minimized", "window-unmaximized", "window-unminimized", "dialog-ok", "dialog-cancel",
                "item-deleted", "message", "power-unplug-battery-low", "system-bootup", "system-ready",
                "system-shutdown", "desktop-screen-lock", "desktop-screen-unlock", "device-added-media",
                "device-removed-media", "count-down", "text-selection", "service-login", "service-logout"}

_SUS = {4: 5, 9: 10, 16: 17, 11: 10}     # dark themes: thirds/sixths -> fourths/sevenths (softer, open)

# voice -> (partials [(ratio, amp, decay multiplier)], attack s, decay time constant s, octave shift, release s)
_VOICES = {
    "soft": ([(1, 1.0, 1), (2.0, .28, 1.6), (2.76, .14, 2.4), (5.4, .05, 3.5)], .006, .45, 0, .05),
    "crisp": ([(1, 1.0, 1), (3.0, .35, 2.2), (4.2, .15, 3.0), (9.8, .06, 5)], .002, .16, 0, .02),
    "retro": ([(1, 1.0, 0), (3, .33, 0), (5, .2, 0), (7, .14, 0)], .003, 0, 0, .03),
    "ambient": ([(1, .7, 1), (1.004, .7, 1), (.996, .6, 1), (2, .18, 1.5)], .06, .5, -12, .35),
}


def style_for(theme: Theme) -> str:
    """The voice used: [sounds] style, or for "auto" one that fits the palette."""
    s = theme.sounds.style
    if s != "auto":
        return s
    r, g, b = (c / 255 for c in color.parse(theme.palette.accent))
    _h, _l, sat = colorsys.rgb_to_hls(r, g, b)
    return "crisp" if theme.dark and sat > 0.6 else "soft"


def root_hz(theme: Theme) -> float:
    """Root note from the accent's hue: 12 hues = 12 notes from C5 (523 Hz) up."""
    r, g, b = (c / 255 for c in color.parse(theme.palette.accent))
    hue = colorsys.rgb_to_hls(r, g, b)[0]
    return 523.25 * 2 ** (round(hue * 12) % 12 / 12)


def _note(semi: float, dark: bool) -> float:
    if dark:
        octave, rest = divmod(semi, 12)
        semi = octave * 12 + _SUS.get(rest, rest)
    return semi


def render(score: list[tuple], style: str, root: float, dark: bool, volume: float, seed: int = 0) -> array:
    """The score as 16-bit samples (mono, RATE)."""
    partials, attack, tau, octave, release = _VOICES[style]
    def tail(length: float) -> float:   # how long a note rings after its length (short ticks stay short)
        return release if style == "retro" else min(tau * 2, length + 0.3)
    end = max(start + length + tail(length) for _s, start, length, _v in score) + 0.01
    buf = [0.0] * int(end * RATE + 1)
    rng = random.Random(seed)
    for semi, start, length, vel in score:
        s0 = int(start * RATE)
        if semi == "n":                 # noise burst through a one-pole low-pass, fast decay
            n = int(length * RATE)
            lp, k = 0.0, 0.35 if style != "ambient" else 0.08
            for i in range(n):
                lp += k * (rng.uniform(-1, 1) - lp)
                buf[s0 + i] += lp * vel * 1.6 * math.exp(-5 * i / n)
            continue
        f = root * 2 ** ((_note(semi, dark) + octave) / 12)
        a_n, g_n = max(1, int(attack * RATE)), int(length * RATE)
        rt = tail(length)
        n = int((length + rt) * RATE)   # retro: gate for the note's length, then a short release
        fade0, fade_n = g_n + 0.7 * rt * RATE, 0.3 * rt * RATE
        vib = 2 * math.pi * 5.0 / RATE if style == "ambient" else 0
        for ratio, amp, dk in partials:
            fr = f * ratio
            if fr >= RATE / 2.2:
                continue
            w = 2 * math.pi * fr / RATE
            c2 = 2 * math.cos(w)
            y1, y2 = math.sin(-w), math.sin(-2 * w)     # sine by rotation: y[n] = 2cos(w) y[n-1] - y[n-2]
            decay = math.exp(-1 / (tau / dk * RATE)) if tau and dk else 1.0
            env = amp * vel
            out = buf
            for i in range(n):
                y = c2 * y1 - y2
                y2, y1 = y1, y
                if i < a_n:
                    e = env * i / a_n
                elif style == "retro":
                    e = env if i < g_n else env * max(0.0, 1 - (i - g_n) / (release * RATE))
                else:
                    env *= decay
                    e = env
                    if i > fade0:                       # fade the tail to exact silence
                        e *= max(0.0, 1 - (i - fade0) / fade_n)
                if vib:
                    e *= 1 + 0.05 * math.sin(vib * i)
                j = s0 + i
                if j < len(out):
                    out[j] += y * e
    peak = max(1e-9, max(abs(x) for x in buf))
    gain = 0.9 * volume / peak * 32767
    # a few ms of fade at both ends: no clicks
    edge = int(0.004 * RATE)
    for i in range(min(edge, len(buf))):
        buf[i] *= i / edge
        buf[-1 - i] *= i / edge
    return array("h", (int(max(-32767, min(32767, x * gain))) for x in buf))


def wav_bytes(samples: array) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        if sys.byteorder == "big":      # WAV is little-endian
            samples = array("h", samples)
            samples.byteswap()
        w.writeframes(samples.tobytes())
    return b.getvalue()


def _cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "kde-customizer" / "sounds"


def event_wav(theme: Theme, event: str) -> bytes:
    """One event's generated sound as WAV bytes (cached by everything that changes it)."""
    style, root, dark, vol = style_for(theme), root_hz(theme), theme.dark, theme.sounds.volume
    score = EVENTS[event][1]
    key = hashlib.sha256(repr((VERSION, style, round(root, 3), dark, vol, score)).encode()).hexdigest()[:24]
    f = _cache_dir() / f"{key}.wav"
    try:
        return f.read_bytes()
    except OSError:
        pass
    data = wav_bytes(render(score, style, root, dark, vol, seed=len(event)))
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(data)
        tmp.replace(f)
    except OSError:
        pass
    return data


def own_sounds(folder: str | Path) -> dict[str, Path]:
    """<event> -> file from a folder of your own sounds (subfolders searched; .oga/.ogg before .wav)."""
    out: dict[str, Path] = {}
    if not folder or not Path(folder).is_dir():
        return out
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file() and p.suffix.lower() in EXTS:
            name = p.stem
            if name not in out or EXTS.index(p.suffix.lower()) < EXTS.index(out[name].suffix.lower()):
                out[name] = p
    return out


def index_theme(theme: Theme) -> str:
    return "\n".join([
        "[Sound Theme]",
        f"Name={theme.name}",
        f"Comment={theme.name} sounds, generated by kde-customizer",
        "Directories=stereo",
        "Inherits=ocean,freedesktop",
        "Example=theme-demo",
        "",
        "[stereo]",
        "OutputProfile=stereo",
        "",
    ])


def build(theme: Theme, out: Path) -> Path:
    """Write the sound theme into out/<Slug>-Sounds/; your own sounds replace generated ones of that name."""
    d = out / theme.sounds_name
    st = d / "stereo"
    st.mkdir(parents=True, exist_ok=True)
    (d / "index.theme").write_text(index_theme(theme))
    own = own_sounds(theme.sounds.custom_dir)
    for event in EVENTS:
        if event not in own:
            (st / f"{event}.wav").write_bytes(event_wav(theme, event))
    for event, src in own.items():
        shutil.copyfile(src, st / f"{event}{src.suffix.lower()}")
    return d


def player() -> list[str] | None:
    """A command that plays a sound file here (PipeWire, PulseAudio, ALSA or libcanberra), or None."""
    for cmd in (["pw-play"], ["paplay"], ["aplay", "-q"], ["canberra-gtk-play", "-f"]):
        if shutil.which(cmd[0]):
            return cmd
    return None


def play(path: str | Path) -> bool:
    """Play a file without waiting; False when nothing here can play sound."""
    cmd = player()
    if not cmd:
        return False
    subprocess.Popen([*cmd, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return True
