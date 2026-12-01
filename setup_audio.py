# -*- coding: utf-8 -*-
"""Sound System - download + trim 24 one-shot sound effects into ./audio/
and 10 royalty-free background songs into ./audio/music/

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
import urllib.parse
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
    # Y: sky-train station PA chime, synthesized here (4 notes E5-C5-D5-G4, no voice) -> see make_train_chime()
    ("chime", "SYNTH:train_chime", None),
    # U: keep exactly ONE "ding" (next ding starts at ~0.7 s) + soft fade, padded to 0.9 s
    ("service_bell", OFSW + "2021/03/Service-bell-sound-effect.mp3", (0.0, 0.68, 0.30, 0.9)),
    # 8 YouTuber-style one-shots
    ("pop", OFSW + "2014/09/Pop-sound-effect.mp3", (0.0, 0.30, 0.03, 0.6)),
    ("chaching", OFS + "2026/01/Cash-register-cha-ching-sound-effect.mp3", None),
    ("gasp", OFSW + "2014/11/Gasp-sound-effect.mp3", None),
    ("boing", OFS + "2025/10/Boing-sound-effect-download.mp3", (0.0, 2.0, 0.6, None)),
    ("boo", OFS + "2025/10/Funny-booing-sound-effect.mp3", (0.0, 2.5, 0.6, None)),
    ("camera", OFS + "2026/06/Camera-shutter-click-sound-effect.mp3", None),
    ("whistle", OFSW + "2015/02/Whistle-sound.mp3", (0.0, 1.2, 0.15, None)),
    ("countdown", OFSW + "2015/11/Countdown-timer.mp3", (0.0, 5.0, 0.3, None)),
]

# background music embedded in the site (royalty-free): leading silence removed, 128 kbps
INC = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
MUSIC = [
    ("xmas_jingle_bells", INC + "Jingle%20Bells.mp3"),
    ("xmas_jingle_upbeat", INC + "Jingle%20Bells%203.mp3"),
    ("xmas_we_wish_you", INC + "We%20Wish%20You.mp3"),
    ("xmas_piano", OFS + "2023/12/Free-christmas-piano-music.mp3"),
    ("xmas_music_box", OFS + "2023/12/Christmas-music-box-music.mp3"),
    ("fun_corncob", INC + "Corncob.mp3"),
    ("fun_groovy_funk", OFS + "2025/04/Groovy-and-funky-instrumental-beat.mp3"),
    ("fun_upbeat_synth", OFS + "2026/11/Upbeat-electronica-synthesizer-music.mp3"),
    ("fun_electronic_beat", OFSW + "2019/04/Electronic-beat.mp3"),
    ("fun_ambient_groove", OFSW + "2021/12/Deep-ambient-electronic-music.mp3"),
]
MUSIC_DIR = os.path.join(AUDIO, "music")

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
    """Download url (or the first working url of a tuple) into the cache; return local path."""
    urls = url if isinstance(url, (tuple, list)) else (url,)
    last = None
    for u in urls:
        try:
            return fetch_one(u, force)
        except Exception as e:  # noqa
            last = e
            print("       %s: %s failed (%s)%s" % (name, u.rsplit("/", 1)[-1], e,
                                                    " - trying backup" if u != urls[-1] else ""))
    raise last


def fetch_one(url, force):
    # cache by the source file name so a changed url never reuses an old file
    fname = urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace(" ", "_")
    dst = os.path.join(RAW, "src_" + fname)
    if os.path.exists(dst) and os.path.getsize(dst) > 1024 and not force:
        return dst
    tmp = dst + ".part"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=180) as r, open(tmp, "wb") as f:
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
        return tone([1568, 3136], 0.9 if name == "service_bell" else 1.2, d=0.3)
    if name == "pop":
        return concat(tone([600, 1200], 0.15, a=0.002, d=0.03), [0.0] * int(RATE * 0.35))
    if name == "chaching":
        return concat(tone([2600, 3900], 0.15, d=0.05), tone([2100, 4200], 1.0, d=0.3))
    if name == "boing":
        return [math.sin(2 * math.pi * (220 + 120 * math.sin(2 * math.pi * 8 * i / RATE)) * i / RATE)
                * math.exp(-i / (RATE * 0.5)) * 0.9 for i in range(int(RATE * 1.5))]
    if name in ("gasp", "boo"):
        return noise_bursts(1.0 if name == "gasp" else 2.5, 200, seed=9, amp=0.5)
    if name == "camera":
        return concat(noise_bursts(0.08, 400, seed=3), [0.0] * int(RATE * 0.05), noise_bursts(0.1, 400, seed=4))
    if name == "whistle":
        return tone([2800, 2850], 1.2, a=0.02, d=2.0)
    if name == "countdown":
        return concat(*([concat(tone([1800], 0.05, d=0.02), [0.0] * int(RATE * 0.45))] * 10))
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


def make_train_chime(dst, target_lufs=-14.0):
    """Sky-train station PA chime: 4 clear marimba / electric-bell notes E5 -> C5 -> D5 -> G4,
    natural ringing tail, ~2.2 s, no voice. Normalized to target_lufs (integrated), peak-limited."""
    notes = [(659.26, 0.00), (523.25, 0.42), (587.33, 0.84), (392.00, 1.26)]
    total = 2.2
    n = int(RATE * total)
    out = [0.0] * n
    # (partial ratio, amplitude, decay seconds): marimba-like body + bright bell overtones
    partials = [(1.0, 1.00, 0.90), (2.0, 0.12, 0.45), (3.93, 0.30, 0.22), (9.2, 0.05, 0.07)]
    for freq, t0 in notes:
        s0 = int(RATE * t0)
        last = freq == notes[-1][0]
        for i in range(n - s0):
            t = i / RATE
            att = min(1.0, t / 0.003)
            v = 0.0
            for ratio, amp, dec in partials:
                d = dec * (1.4 if last else 1.0)
                v += amp * math.exp(-t / d) * math.sin(2 * math.pi * freq * ratio * t)
            out[s0 + i] += v * att * 0.5
    # gentle fade to silence at the very end so nothing is cut abruptly
    for i in range(int(RATE * 0.25)):
        out[n - 1 - i] *= i / (RATE * 0.25)
    peak = max(abs(x) for x in out) or 1.0
    wav = dst + ".src.wav"
    with wave.open(wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(x / peak * 0.5 * 32767)) for x in out))
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        os.replace(wav, os.path.splitext(dst)[0] + ".wav")
        return os.path.splitext(dst)[0] + ".wav"
    # measure integrated loudness, then apply the exact gain + a true-peak safety limiter
    meas = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", wav, "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True, timeout=60).stderr
    import re
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", meas)
    cur = float(m[-1]) if m else -20.0
    gain = target_lufs - cur
    tmp = dst + ".tmp.mp3"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", wav,
                    "-af", "volume=%.2fdB,alimiter=limit=0.89:level=false" % gain,
                    "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", tmp], check=True, timeout=60)
    os.replace(tmp, dst)
    os.remove(wav)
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
            if url.startswith("SYNTH:"):
                dst = make_train_chime(os.path.join(AUDIO, name + ".mp3"))
            else:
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
    print("\nSFX done: %d/%d real mp3, %d fallback wav" % (len(SOUNDS) - failed, len(SOUNDS), failed))

    # ---- background music ----
    os.makedirs(MUSIC_DIR, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    mfail = 0
    for name, url in MUSIC:
        dst = os.path.join(MUSIC_DIR, name + ".mp3")
        try:
            if force_fallback:
                raise RuntimeError("forced fallback test")
            raw = fetch_raw(name, url, force)
            if ffmpeg:
                tmp = dst + ".tmp.mp3"
                subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", raw,
                                "-map", "0:a:0", "-map_metadata", "-1",
                                "-af", "silenceremove=start_periods=1:start_silence=0.1:start_threshold=-45dB,"
                                       "afade=t=in:st=0:d=0.02",
                                "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "128k", tmp],
                               check=True, timeout=600)
                os.replace(tmp, dst)
            else:
                shutil.copyfile(raw, dst)
            ok, info = probe(dst)
            if not ok:
                raise ValueError(info)
            print("[OK]   music/%-20s %s" % (name, info))
        except Exception as e:  # noqa
            mfail += 1
            print("[FAIL] music/%-20s %s (this song will be missing on the Music page)" % (name, e))
    print("Music done: %d/%d" % (len(MUSIC) - mfail, len(MUSIC)))


if __name__ == "__main__":
    main()
