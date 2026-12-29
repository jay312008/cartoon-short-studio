import json
import os
import subprocess
import numpy as np
from scipy.signal import butter, lfilter

SR = 48000
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def bandpass(sig, low, high, order=3):
    nyq = 0.5 * SR
    b, a = butter(order, [max(low / nyq, 0.001), min(high / nyq, 0.999)], btype="band")
    return lfilter(b, a, sig)


def lowpass(sig, cutoff, order=3):
    nyq = 0.5 * SR
    b, a = butter(order, min(cutoff / nyq, 0.999), btype="low")
    return lfilter(b, a, sig)


def highpass(sig, cutoff, order=2):
    nyq = 0.5 * SR
    b, a = butter(order, max(cutoff / nyq, 0.001), btype="high")
    return lfilter(b, a, sig)


def add_at(buf, sig, t_sec, gain=1.0):
    i0 = int(t_sec * SR)
    if i0 >= len(buf):
        return
    i1 = min(len(buf), i0 + len(sig))
    if i1 > i0:
        buf[i0:i1] += sig[: i1 - i0] * gain


def make_whoosh(dur=0.25, f_start=300, f_end=2400):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = np.random.randn(n)
    env = np.sin(np.pi * t / dur) ** 1.6
    # Sweep filter by splitting into chunks
    out = np.zeros(n)
    chunks = 10
    step = n // chunks
    for c in range(chunks):
        s = c * step
        e = n if c == chunks - 1 else (c + 1) * step
        frac = c / max(1, chunks - 1)
        fc = f_start + (f_end - f_start) * frac
        out[s:e] = bandpass(noise[s:e], max(80, fc * 0.6), min(12000, fc * 1.6), order=2)
    return out * env


def make_pop(dur=0.12, f0=420, f1=110):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    freq = f0 * (f1 / f0) ** (t / dur)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    tone = np.sin(phase) * np.exp(-t * 32)
    click = bandpass(np.random.randn(n), 800, 4000) * np.exp(-t * 60)
    return tone * 0.8 + click * 0.4


def make_drill(dur=1.8):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.minimum(1.0, t / 0.12) * np.minimum(1.0, (dur - t) / 0.18)
    rpm = 160 + 55 * np.sin(2 * np.pi * 1.2 * t)
    phase = 2 * np.pi * np.cumsum(rpm) / SR
    motor = (
        0.5 * np.sin(phase)
        + 0.3 * np.sin(2 * phase)
        + 0.2 * np.sin(3 * phase)
        + 0.15 * np.sin(5 * phase)
    )
    grit = bandpass(np.random.randn(n), 1400, 4800) * 0.35
    return (motor * 0.45 + grit) * env


def make_water_pour(dur=2.0):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.minimum(1.0, t / 0.15) * np.minimum(1.0, (dur - t) / 0.2)
    noise = bandpass(np.random.randn(n), 500, 3200) * 0.28
    # Bubble droplets with rising resonant pitch as bottle fills
    bubbles = np.zeros(n)
    rng = np.random.default_rng(42)
    for _ in range(38):
        tb = rng.uniform(0.05, dur - 0.1)
        bdur = rng.uniform(0.035, 0.07)
        bn = int(bdur * SR)
        bt = np.linspace(0, bdur, bn, endpoint=False)
        f_base = 380 + 520 * (tb / dur) + rng.uniform(-60, 80)
        freq = f_base * (1.0 + 1.4 * bt / bdur)
        b_sig = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.sin(np.pi * bt / bdur)
        add_at(bubbles, b_sig, tb, gain=0.22)
    return (noise + bubbles) * env


def make_pump_stroke(dur=0.42, pitch_mult=1.0):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    # Up-stroke slight click + down-stroke pressurized hiss
    hiss = bandpass(np.random.randn(n), 1200 * pitch_mult, 5500 * pitch_mult)
    env = np.exp(-((t - 0.18) ** 2) / (2 * 0.065**2))
    thump = np.sin(2 * np.pi * 120 * t) * np.exp(-t * 45) * 0.5
    return hiss * env * 0.6 + thump


def make_water_jet(dur=2.4):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.minimum(1.0, t / 0.06) * np.exp(-t * 0.75)
    roar = bandpass(np.random.randn(n), 250, 3800) * 0.65
    spray = highpass(np.random.randn(n), 3200) * 0.3
    sub = lowpass(np.random.randn(n), 220) * 0.55
    return (roar + spray + sub) * env


def make_rocket_rumble(dur=2.6):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.minimum(1.0, t / 0.25) * np.minimum(1.0, (dur - t) / 0.4)
    rumble = lowpass(np.random.randn(n), 180) * 1.1
    crackle = bandpass(np.random.randn(n), 400, 1600) * 0.25
    # Warm harmonic chord (D3 + A3 + F#4)
    chord = (
        0.22 * np.sin(2 * np.pi * 146.83 * t)
        + 0.18 * np.sin(2 * np.pi * 220.0 * t)
        + 0.12 * np.sin(2 * np.pi * 369.99 * t)
    )
    return (rumble * 0.5 + crackle + chord * 0.35) * env


def make_chime(dur=0.9):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    c1 = np.sin(2 * np.pi * 587.33 * t) * np.exp(-t * 4.5)
    c2 = np.zeros(n)
    delay = int(0.14 * SR)
    t2 = np.linspace(0, dur - 0.14, n - delay, endpoint=False)
    c2[delay:] = np.sin(2 * np.pi * 880.0 * t2) * np.exp(-t2 * 3.8)
    return (c1 + c2) * 0.35


def make_explainer_bed(total_dur):
    """Subtle, clean, modern rhythmic explainer pulse bed (kept very low under VO)."""
    n = int(total_dur * SR)
    bed = np.zeros(n)
    bpm = 116.0
    beat = 60.0 / bpm
    # Pentatonic bass/pluck pattern (C, G, A, F)
    roots = [130.81, 130.81, 196.00, 196.00, 220.00, 220.00, 174.61, 174.61]
    t_cur = 0.0
    step = 0
    while t_cur < total_dur - 0.2:
        # Soft muted pluck every half-beat
        freq = roots[(step // 4) % len(roots)] * (2.0 if step % 2 == 1 else 1.0)
        pdur = 0.22
        pn = int(pdur * SR)
        pt = np.linspace(0, pdur, pn, endpoint=False)
        pluck = (
            np.sin(2 * np.pi * freq * pt) * 0.7
            + np.sin(2 * np.pi * freq * 2 * pt) * 0.18
        ) * np.exp(-pt * 14.0)
        add_at(bed, pluck, t_cur, gain=0.14 if step % 2 == 0 else 0.08)

        # Gentle hi-hat tick on offbeats
        if step % 2 == 1:
            hn = int(0.03 * SR)
            ht = np.linspace(0, 0.03, hn, endpoint=False)
            hat = highpass(np.random.randn(hn), 7000) * np.exp(-ht * 120)
            add_at(bed, hat, t_cur, gain=0.05)

        t_cur += beat * 0.5
        step += 1

    # Smooth fade-in and fade-out
    fade_in = int(0.4 * SR)
    fade_out = int(0.8 * SR)
    bed[:fade_in] *= np.linspace(0, 1, fade_in)
    bed[-fade_out:] *= np.linspace(1, 0, fade_out)
    return bed


def main():
    with open(os.path.join(OUT_DIR, "timeline.json")) as f:
        tl = json.load(f)

    total_dur = tl["total_duration"]
    n_samples = int(np.ceil(total_dur * SR))
    sfx = np.zeros(n_samples, dtype=np.float64)

    for sc in tl["scenes"]:
        sid = sc["id"]
        s = sc["start"]
        d = sc["duration"]

        # Subtle whip-pan cut swoosh on scene transitions (except first)
        if sc["index"] > 0:
            add_at(sfx, make_whoosh(0.18, 400, 2200), max(0.0, s - 0.05), gain=0.22)

        if sid == "air_hop":
            add_at(sfx, make_pop(0.14, 320, 95), s + d * 0.55, gain=0.55)
            add_at(sfx, make_whoosh(0.22, 600, 1400), s + d * 0.58, gain=0.20)
        elif sid == "water_blast":
            add_at(sfx, make_pop(0.12, 600, 120), s + d * 0.30, gain=0.75)
            add_at(sfx, make_water_jet(min(2.0, d * 0.72)), s + d * 0.32, gain=0.45)
        elif sid == "drill_cork":
            add_at(sfx, make_drill(min(1.8, d * 0.75)), s + 0.25, gain=0.26)
        elif sid == "insert_valve":
            add_at(sfx, make_pop(0.10, 520, 220), s + d * 0.45, gain=0.50)
        elif sid == "glue_fins":
            add_at(sfx, make_whoosh(0.35, 300, 900), s + 0.3, gain=0.22)
            add_at(sfx, make_pop(0.08, 700, 320), s + d * 0.65, gain=0.40)
        elif sid == "pour_water":
            add_at(sfx, make_water_pour(min(2.2, d * 0.80)), s + 0.22, gain=0.48)
        elif sid == "plug_flip":
            add_at(sfx, make_pop(0.12, 260, 80), s + d * 0.22, gain=0.65)
            add_at(sfx, make_whoosh(0.32, 350, 2600), s + d * 0.55, gain=0.35)
        elif sid == "pump_air":
            for k in range(3):
                add_at(
                    sfx,
                    make_pump_stroke(0.40, pitch_mult=1.0 + k * 0.22),
                    s + 0.25 + k * (d * 0.26),
                    gain=0.45,
                )
        elif sid == "air_spring":
            add_at(sfx, make_whoosh(0.65, 500, 3200), s + d * 0.30, gain=0.28)
            add_at(sfx, make_pop(0.14, 720, 110), s + d * 0.68, gain=0.78)
        elif sid == "newton_thrust":
            add_at(sfx, make_water_jet(min(2.4, d * 0.72)), s + d * 0.20, gain=0.40)
            add_at(sfx, make_whoosh(0.60, 300, 3400), s + d * 0.45, gain=0.32)
        elif sid == "nasa_reveal":
            add_at(sfx, make_rocket_rumble(min(3.2, d * 0.88)), s + 0.15, gain=0.38)
        elif sid == "outro_soar":
            add_at(sfx, make_whoosh(0.85, 600, 2800), s + 0.15, gain=0.26)
            add_at(sfx, make_chime(0.95), s + d * 0.52, gain=0.40)

    bed = make_explainer_bed(total_dur)
    n_min = min(len(sfx), len(bed))
    mix_bg = sfx[:n_min] + bed[:n_min] * 0.55

    # Soft clip mix_bg
    mix_bg = np.tanh(mix_bg * 0.9) * 0.85

    # Save sfx_bed.wav (16-bit PCM)
    sfx_path = os.path.join(OUT_DIR, "sfx_bed.wav")
    pcm = np.clip(mix_bg * 32767.0, -32768, 32767).astype(np.int16)
    import wave

    with wave.open(sfx_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    # Mix voiceover.wav (loud, crisp, compressed) + sfx_bed.wav into audio_master.wav
    vo_path = os.path.join(OUT_DIR, "voiceover.wav")
    master_path = os.path.join(OUT_DIR, "audio_master.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            vo_path,
            "-i",
            sfx_path,
            "-filter_complex",
            "[0:a]highpass=f=85,acompressor=threshold=-16dB:ratio=3:attack=5:release=60,volume=1.35[vo];"
            "[1:a]volume=0.52[bg];"
            "[vo][bg]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[out]",
            "-map",
            "[out]",
            "-ar",
            "48000",
            "-ac",
            "2",
            master_path,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Master audio written to {master_path}")


if __name__ == "__main__":
    main()
