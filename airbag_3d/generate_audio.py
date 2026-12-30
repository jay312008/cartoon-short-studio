import asyncio
import json
import os
import subprocess
import wave
import edge_tts
import numpy as np
from scipy.signal import butter, lfilter

VOICE = "en-US-AndrewNeural"
RATE = "+12%"
SR = 48000

SCENES = [
    {
        "id": "hook_car",
        "text": "Have you ever wondered how a car airbag inflates in point-zero-three seconds?",
        "highlight_words": ["wondered", "airbag", "inflates", "seconds"],
        "pad_after": 0.20,
    },
    {
        "id": "interior_wheel",
        "text": "That's faster than the blink of an eye—way too fast for any air pump.",
        "highlight_words": ["faster", "blink", "eye", "pump"],
        "pad_after": 0.18,
    },
    {
        "id": "crash_impact",
        "text": "The moment a car hits something hard, deceleration sensors wake up instantly.",
        "highlight_words": ["hits", "hard", "sensors", "instantly"],
        "pad_after": 0.18,
    },
    {
        "id": "sensor_ball",
        "text": "Inside the dashboard, a tiny steel ball breaks free from its spring and slams into an electrical contact.",
        "highlight_words": ["steel", "ball", "breaks", "contact"],
        "pad_after": 0.18,
    },
    {
        "id": "spark_igniter",
        "text": "That sends an electric spark straight into a tiny chemical capsule hidden in your steering wheel.",
        "highlight_words": ["electric", "spark", "chemical", "capsule"],
        "pad_after": 0.18,
    },
    {
        "id": "chemical_blast",
        "text": "Instead of pumping air, it triggers a controlled micro-explosion that creates harmless nitrogen gas.",
        "highlight_words": ["controlled", "micro-explosion", "nitrogen", "gas"],
        "pad_after": 0.18,
    },
    {
        "id": "bag_burst",
        "text": "The expanding gas blasts the airbag open at over three hundred kilometers per hour.",
        "highlight_words": ["blasts", "open", "three", "hundred"],
        "pad_after": 0.18,
    },
    {
        "id": "cushion_catch",
        "text": "It finishes inflating right before your head even reaches the steering wheel.",
        "highlight_words": ["finishes", "right", "before", "reaches"],
        "pad_after": 0.18,
    },
    {
        "id": "back_vents",
        "text": "And hidden vents on the back immediately let gas escape, so it cushions you instead of feeling like concrete.",
        "highlight_words": ["hidden", "vents", "escape", "cushions"],
        "pad_after": 0.18,
    },
    {
        "id": "outro_hero",
        "text": "A tiny controlled bomb—designed to save your life in milliseconds.",
        "highlight_words": ["controlled", "bomb", "save", "milliseconds"],
        "pad_after": 0.65,
    },
]

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
CLIPS_DIR = os.path.join(OUT_DIR, "vo_clips")
os.makedirs(CLIPS_DIR, exist_ok=True)


def get_duration(path: str) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


async def synth_scene(idx: int, scene: dict):
    mp3_path = os.path.join(CLIPS_DIR, f"{idx:02d}_{scene['id']}.mp3")
    wav_path = os.path.join(CLIPS_DIR, f"{idx:02d}_{scene['id']}.wav")
    words_path = os.path.join(CLIPS_DIR, f"{idx:02d}_{scene['id']}_words.json")
    words = []
    if os.path.exists(mp3_path) and os.path.exists(words_path) and os.path.getsize(mp3_path) > 1000:
        with open(words_path) as f:
            words = json.load(f)
    else:
        for attempt in range(12):
            try:
                words = []
                communicate = edge_tts.Communicate(scene["text"], VOICE, rate=RATE, boundary="WordBoundary")
                with open(mp3_path, "wb") as f:
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            f.write(chunk["data"])
                        elif chunk["type"] == "WordBoundary":
                            start_s = chunk["offset"] / 10_000_000.0
                            dur_s = chunk["duration"] / 10_000_000.0
                            words.append({"word": chunk["text"], "start": start_s, "end": start_s + dur_s})
                with open(words_path, "w") as f:
                    json.dump(words, f)
                await asyncio.sleep(1.1)
                break
            except Exception as e:
                print(f"  Retry {attempt+1} for {scene['id']}: {e}", flush=True)
                await asyncio.sleep(1.8 + min(attempt, 4) * 1.0)
        else:
            raise RuntimeError(f"Failed to synthesize {scene['id']}")

    subprocess.run(
        ["ffmpeg", "-y", "-i", mp3_path, "-af", f"apad=pad_dur={scene['pad_after']}", "-ar", str(SR), "-ac", "1", wav_path],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return wav_path, get_duration(wav_path), words


def bandpass(sig, low, high, order=3):
    nyq = 0.5 * SR
    b, a = butter(order, [max(low / nyq, 0.001), min(high / nyq, 0.999)], btype="band")
    return lfilter(b, a, sig)


def highpass(sig, cutoff, order=2):
    nyq = 0.5 * SR
    b, a = butter(order, max(cutoff / nyq, 0.001), btype="high")
    return lfilter(b, a, sig)


def lowpass(sig, cutoff, order=3):
    nyq = 0.5 * SR
    b, a = butter(order, min(cutoff / nyq, 0.999), btype="low")
    return lfilter(b, a, sig)


def add_at(buf, sig, t_sec, gain=1.0):
    i0 = int(t_sec * SR)
    if i0 >= len(buf):
        return
    i1 = min(len(buf), i0 + len(sig))
    if i1 > i0:
        buf[i0:i1] += sig[: i1 - i0] * gain


def make_whoosh(dur=0.25, f0=350, f1=2400):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = np.random.randn(n)
    env = np.sin(np.pi * t / dur) ** 1.5
    out = np.zeros(n)
    chunks = 10
    step = n // chunks
    for c in range(chunks):
        s, e = c * step, (n if c == chunks - 1 else (c + 1) * step)
        fc = f0 + (f1 - f0) * (c / max(1, chunks - 1))
        out[s:e] = bandpass(noise[s:e], max(80, fc * 0.6), min(12000, fc * 1.6), order=2)
    return out * env


def make_impact_thud(dur=0.55):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    boom = np.sin(2 * np.pi * np.cumsum(140 * np.exp(-t * 6)) / SR) * np.exp(-t * 7.5)
    crunch = bandpass(np.random.randn(n), 300, 3200) * np.exp(-t * 14.0) * 0.65
    return boom * 0.85 + crunch


def make_spark_zap(dur=0.28):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    zap = highpass(np.random.randn(n), 2800) * (0.6 + 0.4 * np.sin(2 * np.pi * 65 * t)) * np.exp(-t * 9.0)
    tone = np.sin(2 * np.pi * 1600 * t) * np.exp(-t * 18.0) * 0.35
    return zap + tone


def make_airbag_pop(dur=0.65):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    pop = lowpass(np.random.randn(n), 260) * np.exp(-t * 9.0) * 1.1
    blast = bandpass(np.random.randn(n), 500, 4200) * np.exp(-t * 6.5) * 0.7
    return pop + blast


def make_vent_hiss(dur=1.4):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.minimum(1.0, t / 0.12) * np.exp(-t * 1.4)
    return highpass(np.random.randn(n), 2400) * env * 0.45


def make_chime(dur=0.95):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    c1 = np.sin(2 * np.pi * 587.33 * t) * np.exp(-t * 4.5)
    c2 = np.zeros(n)
    d = int(0.14 * SR)
    t2 = np.linspace(0, dur - 0.14, n - d, endpoint=False)
    c2[d:] = np.sin(2 * np.pi * 880.0 * t2) * np.exp(-t2 * 3.8)
    return (c1 + c2) * 0.35


def make_bed(total_dur):
    n = int(total_dur * SR)
    bed = np.zeros(n)
    beat = 60.0 / 122.0
    roots = [130.81, 130.81, 155.56, 155.56, 174.61, 174.61, 196.00, 196.00]
    t_cur, step = 0.0, 0
    while t_cur < total_dur - 0.2:
        freq = roots[(step // 4) % len(roots)] * (2.0 if step % 2 == 1 else 1.0)
        pn = int(0.19 * SR)
        pt = np.linspace(0, 0.19, pn, endpoint=False)
        pluck = (np.sin(2 * np.pi * freq * pt) * 0.7 + np.sin(2 * np.pi * freq * 2 * pt) * 0.16) * np.exp(-pt * 14.0)
        add_at(bed, pluck, t_cur, gain=0.13 if step % 2 == 0 else 0.07)
        if step % 2 == 1:
            hn = int(0.028 * SR)
            ht = np.linspace(0, 0.028, hn, endpoint=False)
            add_at(bed, highpass(np.random.randn(hn), 7000) * np.exp(-ht * 120), t_cur, gain=0.045)
        t_cur += beat * 0.5
        step += 1
    fi, fo = int(0.4 * SR), int(0.8 * SR)
    bed[:fi] *= np.linspace(0, 1, fi)
    bed[-fo:] *= np.linspace(1, 0, fo)
    return bed


async def main():
    timeline_scenes, all_words, wav_paths = [], [], []
    cursor = 0.0
    for idx, sc in enumerate(SCENES):
        wp, dur, words = await synth_scene(idx, sc)
        wav_paths.append(wp)
        hl_set = {w.lower().strip(".,!?") for w in sc["highlight_words"]}
        sw = []
        for w in words:
            clean = w["word"].lower().strip(".,!?")
            e = {"word": w["word"], "start": round(cursor + w["start"], 4), "end": round(cursor + w["end"], 4), "highlight": clean in hl_set, "scene_id": sc["id"]}
            sw.append(e); all_words.append(e)
        timeline_scenes.append({"index": idx, "id": sc["id"], "text": sc["text"], "start": round(cursor, 4), "end": round(cursor + dur, 4), "duration": round(dur, 4), "words": sw})
        cursor += dur
        print(f"Scene {idx+1:02d} [{sc['id']}]: {dur:.2f}s ({len(words)} words)", flush=True)

    concat_list = os.path.join(CLIPS_DIR, "concat.txt")
    with open(concat_list, "w") as f:
        for p in wav_paths:
            f.write(f"file '{p}'\n")
    vo_path = os.path.join(OUT_DIR, "voiceover.wav")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c:a", "pcm_s16le", vo_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_dur = get_duration(vo_path)
    tl = {"total_duration": round(total_dur, 4), "fps": 24, "width": 1080, "height": 1920, "scenes": timeline_scenes, "words": all_words}
    with open(os.path.join(OUT_DIR, "timeline.json"), "w") as f:
        json.dump(tl, f, indent=2)

    n_samples = int(np.ceil(total_dur * SR))
    sfx = np.zeros(n_samples, dtype=np.float64)
    for sc in timeline_scenes:
        sid, s, d = sc["id"], sc["start"], sc["duration"]
        if sc["index"] > 0:
            add_at(sfx, make_whoosh(0.18, 380, 2200), max(0.0, s - 0.05), gain=0.22)
        if sid == "crash_impact":
            add_at(sfx, make_impact_thud(0.55), s + d * 0.35, gain=0.72)
        elif sid == "sensor_ball":
            add_at(sfx, make_spark_zap(0.24), s + d * 0.62, gain=0.55)
        elif sid == "spark_igniter":
            add_at(sfx, make_spark_zap(0.30), s + d * 0.38, gain=0.60)
        elif sid in ("chemical_blast", "bag_burst"):
            add_at(sfx, make_airbag_pop(0.65), s + d * 0.28, gain=0.70)
        elif sid == "back_vents":
            add_at(sfx, make_vent_hiss(1.4), s + d * 0.32, gain=0.55)
        elif sid == "outro_hero":
            add_at(sfx, make_chime(0.95), s + d * 0.50, gain=0.42)

    bed = make_bed(total_dur)
    nm = min(len(sfx), len(bed))
    mix_bg = np.tanh((sfx[:nm] + bed[:nm] * 0.55) * 0.9) * 0.85
    sfx_path = os.path.join(OUT_DIR, "sfx_bed.wav")
    with wave.open(sfx_path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(np.clip(mix_bg * 32767.0, -32768, 32767).astype(np.int16).tobytes())

    master_path = os.path.join(OUT_DIR, "audio_master.wav")
    subprocess.run([
        "ffmpeg", "-y", "-i", vo_path, "-i", sfx_path,
        "-filter_complex",
        "[0:a]highpass=f=85,acompressor=threshold=-16dB:ratio=3:attack=5:release=60,volume=1.35[vo];"
        "[1:a]volume=0.52[bg];[vo][bg]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[out]",
        "-map", "[out]", "-ar", str(SR), "-ac", "2", master_path,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"DONE Car Airbag audio: {total_dur:.2f}s -> {master_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
