# -*- coding: utf-8 -*-
"""Sound System - download + trim 16 one-shot sound effects into ./audio/

Usage:  python setup_audio.py            (normal)
        python setup_audio.py --force    (re-download originals)
        python setup_audio.py --fallback-test

- Downloads each original into ./_downloads/ (User-Agent: normal browser)
- Uses ffmpeg to cut long files into short, clean one-shots (strict one-shot)
- Verifies every result: size > 5 KB, audio stream, duration > 0.3 s (ffprobe)
- If a download fails, writes a loud 16-bit PCM .wav with the same name instead,
  so no button in index.html is ever silent (index.html falls back to .wav automatically)
Sound effects: orangefreesounds.com (see README.md for credits/licence)
"""
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import urllib.request
import wave

BASE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.path.join(BASE, "audio")
RAW = os.path.join(BASE, "_downloads")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
MIN_BYTES = 5 * 1024
MIN_SECONDS = 0.3
OFS = "https://orangefreesounds.com/wp-content/uploads/"
OFSW = "https://www.orangefreesounds.com/wp-content/uploads/"

# name, url, trim (start, length, fade_out, pad_to) -- None = keep whole file
SOUNDS = [
    ("ding", OFS + "2025/12/Short-clear-bell-ding-sound-effect.mp3", None),
    # original repeats the buzz many times -> keep exactly ONE buzz (~0.6 s) padded to 0.9 s
    ("buzzer", OFSW + "2014/10/Buzzer-sound-effect.mp3", (0.0, 0.60, 0.05, 0.9)),
    ("applause", OFS + "2025/07/Audience-applause-sound-effect.mp3", (0.0, 4.0, 1.2, None)),
    ("cheer", OFS + "2024/12/Cheering-applause-sound-effect.mp3", (0.0, 4.0, 1.2, None)),
    ("crickets", OFS + "2022/05/Single-cricket-chirp.mp3", (0.0, 3.0, 0.6, None)),
    ("sad_trombone", OFS + "2025/09/Comical-sad-trombone-fail-sound-effect.mp3", None),
    ("rimshot", OFS + "2025/07/Drum-roll-with-rimshot-sound-effect.mp3", (0.0, 3.95, 0.15, None)),
    ("scratch", OFSW + "2015/02/Record-scratch-sound-effect.mp3", (0.30, 1.35, 0.1, None)),
    ("dramatic", OFSW + "2014/09/Dramatic-sound-2.mp3", None),
    ("airhorn", OFSW + "2021/03/Air-horn-noise.mp3", (0.0, 1.95, 0.15, None)),
    ("drumroll", OFS + "2023/05/Drumroll-sound-effect.mp3", None),
    ("fanfare", OFS + "2025/11/Winning-fanfare-sound-effect.mp3", None),
    ("whoosh", OFS + "2026/01/Cinematic-fast-rise-whoosh-hit-sound-effect.mp3", None),
    ("boxing_bell", OFS + "2025/02/Boxing-bell-sound-effect.mp3", (0.0, 1.65, 0.15, None)),
    ("chime", OFS + "2024/01/Soothing-chime-effect.mp3", (0.30, 6.6, 1.5, None)),
    ("service_bell", OFSW + "2021/03/Service-bell-sound-effect.mp3", (0.0, 2.4, 0.3, None)),
]

RATE = 44100


def probe(path):
    """Return (ok, info). Uses ffprobe when available, otherwise size check only."""
    size = os.path.getsize(path)
    if size <= MIN_BYTES:
        return False, "too small (%d bytes)" % size
    exe = shutil.which("ffprobe")
    if not exe:
        return True, "%d bytes (ffprobe not found, size check only)" % size
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=codec_name:format=duration", "-of", "json", path],
            capture_output=True, text=True, timeout=30)
        data = json.loads(out.stdout or "{}")
        streams = data.get("streams") or []
        dur = float((data.get("format") or {}).get("duration") or 0)
        if not streams:
            return False, "no audio stream"
        if dur <= MIN_SECONDS:
            return False, "too short (%.2fs)" % dur
        return True, "%d bytes, %s, %.2fs" % (size, streams[0].get("codec_name"), dur)
    except Exception as e:  # noqa
        return False, "ffprobe error: %s" % e


def fetch_raw(name, url, force):
    dst = os.path.join(RAW, name + ".mp3")
    if os.path.exists(dst) and os.path.getsize(dst) > MIN_BYTES and not force:
        return dst
    tmp = dst + ".part"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    with open(tmp, "rb") as f:
        head = f.read(16)
    if head.lstrip().startswith(b"<"):
        os.remove(tmp)
        raise ValueError("server returned HTML, not audio")
    os.replace(tmp, dst)
    return dst


def make_oneshot(name, raw, trim):
    dst = os.path.join(AUDIO, name + ".mp3")
    ffmpeg = shutil.which("ffmpeg")
    if trim is None or not ffmpeg:
        if trim is not None:
            print("       (ffmpeg not found - %s kept untrimmed)" % name)
        shutil.copyfile(raw, dst)
        return dst
    start, length, fade, pad_to = trim
    af = ["afade=t=in:st=0:d=0.005",
          "afade=t=out:st=%.3f:d=%.3f" % (max(0.0, length - fade), fade)]
    if pad_to:
        af.append("apad=whole_dur=%.3f" % pad_to)
    tmp = dst + ".tmp.mp3"
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-ss", "%.3f" % start, "-t", "%.3f" % length, "-i", raw,
           "-af", ",".join(af), "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k", tmp]
    subprocess.run(cmd, check=True, timeout=120)
    os.replace(tmp, dst)
    return dst


# ---------- loud fallback synthesis (16-bit PCM WAV) ----------
def env(t, a, d):
    return t / a if t < a else math.exp(-(t - a) / d)


def tone(freqs, dur, a=0.005, d=0.4, amp=0.9):
    out = []
    for i in range(int(RATE * dur)):
        t = i / RATE
        s = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
        out.append(s * env(t, a, d) * amp)
    return out


def noise_bursts(dur, rate_hz, seed=1, amp=0.9, decay=0.03):
    rnd = random.Random(seed)
    n = int(RATE * dur)
    out = [0.0] * n
    t = 0.0
    while t < dur:
        start = int(t * RATE)
        for j in range(int(RATE * 0.06)):
            if start + j >= n:
                break
            out[start + j] += rnd.uniform(-1, 1) * math.exp(-j / (RATE * decay)) * amp
        t += rnd.uniform(0.3, 1.7) / rate_hz
    for i in range(n):
        tt = i / RATE
        out[i] *= min(1.0, tt / 0.2, (dur - tt) / 0.5)
    return out


def concat(*parts):
    r = []
    for p in parts:
        r.extend(p)
    return r


def square(freq, dur, amp=0.6):
    n = int(RATE * dur)
    return [(1 if math.sin(2 * math.pi * freq * i / RATE) > 0 else -1) * amp
            * min(1.0, (n - i) / (RATE * 0.04)) for i in range(n)]


def synth(name):
    if name in ("applause", "cheer"):
        return noise_bursts(4.0, 60 if name == "applause" else 90, seed=len(name))
    if name == "drumroll":
        return concat(noise_bursts(2.5, 28, seed=4, decay=0.015), tone([60, 90], 1.0, d=0.35))
    if name == "rimshot":
        return concat(noise_bursts(1.2, 25, seed=7, decay=0.015), tone([200, 800], 0.2, d=0.05),
                      tone([2000, 3000], 0.6, d=0.15))
    if name == "fanfare":
        return concat(*[tone([f, f * 2], d_, d=0.6) for f, d_ in
                        [(523, .18), (659, .18), (784, .18), (1047, .9)]])
    if name in ("ding", "service_bell"):
        return tone([1568, 3136], 1.2, d=0.35)
    if name == "boxing_bell":
        return tone([800, 1200, 2400], 1.5, d=0.5)
    if name == "buzzer":
        return square(150, 0.9)
    if name == "airhorn":
        return square(440, 1.5, amp=0.5)
    if name == "sad_trombone":
        return concat(*[tone([f, f * 1.5], .45, a=.02, d=1.0) for f in (392, 370, 349)],
                      tone([330, 495], 1.2, a=.02, d=1.0))
    if name == "crickets":
        return concat(*([tone([4500], .25, d=.08)] * 6))
    if name == "dramatic":
        return concat(tone([110, 220], .3, d=.2), tone([104, 208], 2.0, d=.8))
    if name == "whoosh" or name == "scratch":
        rnd = random.Random(5)
        n = int(RATE * 1.5)
        out, prev = [], 0.0
        for i in range(n):
            t = i / RATE
            prev += (0.05 + 0.9 * (t / 1.5)) * (rnd.uniform(-1, 1) - prev)
            out.append(max(-1, min(1, prev * math.sin(math.pi * t / 1.5) * 2.5)))
        return out
    if name == "chime":
        return concat(tone([1319, 2637], .5, d=.5), tone([1047, 2093], .5, d=.5),
                      tone([1568, 3136], 1.5, d=.8))
    return tone([880], 1.0)


def write_wav(name):
    samples = synth(name)
    gain = 0.95 / max(1e-9, max(abs(s) for s in samples))
    dst = os.path.join(AUDIO, name + ".wav")
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s * gain * 32767)) for s in samples))
    return dst


def main():
    force_fallback = "--fallback-test" in sys.argv
    force = "--force" in sys.argv
    os.makedirs(AUDIO, exist_ok=True)
    os.makedirs(RAW, exist_ok=True)
    failed = 0
    for name, url, trim in SOUNDS:
        try:
            if force_fallback:
                raise RuntimeError("forced fallback test")
            raw = fetch_raw(name, url, force)
            dst = make_oneshot(name, raw, trim)
            ok, info = probe(dst)
            if not ok:
                raise ValueError(info)
            stale = os.path.join(AUDIO, name + ".wav")
            if os.path.exists(stale):
                os.remove(stale)
            print("[OK]   %-13s %s%s" % (name, info, "  (trimmed)" if trim else ""))
        except Exception as e:  # noqa
            failed += 1
            dst = write_wav(name)
            ok, info = probe(dst)
            print("[WAV]  %-13s failed (%s) -> fallback %s (%s)"
                  % (name, e, os.path.basename(dst), info))
    print("\nDone: %d/%d real mp3, %d fallback wav" % (len(SOUNDS) - failed, len(SOUNDS), failed))


if __name__ == "__main__":
    main()
