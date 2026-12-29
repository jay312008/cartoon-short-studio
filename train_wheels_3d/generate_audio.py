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
        "id": "hook_train",
        "text": "Have you ever wondered why train wheels never fall off?",
        "highlight_words": ["wondered", "train", "wheels", "never", "fall"],
        "pad_after": 0.22,
    },
    {
        "id": "stable_wheels",
        "text": "They have no steering wheel, and they don't even use rubber tires.",
        "highlight_words": ["no", "steering", "rubber", "tires"],
        "pad_after": 0.18,
    },
    {
        "id": "flange_myth",
        "text": "Most people think these inner metal rims keep the train on track.",
        "highlight_words": ["inner", "metal", "rims", "track"],
        "pad_after": 0.16,
    },
    {
        "id": "flange_grind",
        "text": "But if those rims rubbed every curve, they'd grind down in sparks and snap.",
        "highlight_words": ["rubbed", "grind", "sparks", "snap"],
        "pad_after": 0.20,
    },
    {
        "id": "flat_fail",
        "text": "And if the wheels were flat cylinders, they'd just slide straight off the rails.",
        "highlight_words": ["flat", "cylinders", "slide", "off"],
        "pad_after": 0.20,
    },
    {
        "id": "cone_reveal",
        "text": "So engineers gave every train wheel a hidden cone shape.",
        "highlight_words": ["engineers", "hidden", "cone", "shape"],
        "pad_after": 0.18,
    },
    {
        "id": "axle_locked",
        "text": "Both wheels are locked to one solid steel axle, so they spin at the exact same speed.",
        "highlight_words": ["locked", "solid", "axle", "same", "speed"],
        "pad_after": 0.18,
    },
    {
        "id": "curve_magic",
        "text": "When the track curves, the wheelset shifts sideways, putting the wider side on the outer rail.",
        "highlight_words": ["curves", "shifts", "wider", "outer"],
        "pad_after": 0.18,
    },
    {
        "id": "self_steer",
        "text": "Now the outer wheel covers more ground per spin, automatically steering around the bend.",
        "highlight_words": ["more", "ground", "automatically", "steering"],
        "pad_after": 0.22,
    },
    {
        "id": "outro_hero",
        "text": "No computers. No steering wheel. Just pure geometry.",
        "highlight_words": ["No", "computers", "pure", "geometry"],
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


# SFX helpers
def bandpass(sig, low, high, order=3):
    nyq = 0.5 * SR
    b, a = butter(order, [max(low / nyq, 0.001), min(high / nyq, 0.999)], btype="band")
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


def make_whoosh(dur=0.28, f0=350, f1=2600):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = np.random.randn(n)
    env = np.sin(np.pi * t / dur) ** 1.5
    out = np.zeros(n)
    chunks = 10
    step = n // chunks
    for c in range(chunks):
        s = c * step
        e = n if c == chunks - 1 else (c + 1) * step
        fc = f0 + (f1 - f0) * (c / max(1, chunks - 1))
        out[s:e] = bandpass(noise[s:e], max(80, fc * 0.6), min(12000, fc * 1.6), order=2)
    return out * env


def make_rail_clack(dur=2.4):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    out = bandpass(np.random.randn(n), 180, 1200) * 0.18
    # Rhythmic da-dum ... da-dum rail joint clacks
    for tc in np.arange(0.15, dur - 0.15, 0.42):
        for off in (0.0, 0.09):
            cn = int(0.06 * SR)
            ct = np.linspace(0, 0.06, cn, endpoint=False)
            clack = (np.sin(2 * np.pi * 165 * ct) * 0.6 + bandpass(np.random.randn(cn), 600, 3200) * 0.5) * np.exp(-ct * 55)
            add_at(out, clack, tc + off, gain=0.45)
    return out * np.minimum(1.0, t / 0.15) * np.minimum(1.0, (dur - t) / 0.2)


def make_metal_grind(dur=2.2):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.minimum(1.0, t / 0.12) * np.minimum(1.0, (dur - t) / 0.25)
    screech = (np.sin(2 * np.pi * 1920 * t) * 0.22 + np.sin(2 * np.pi * 2480 * t) * 0.18) * (0.7 + 0.3 * np.sin(2 * np.pi * 19 * t))
    sparks = highpass(np.random.randn(n), 3200) * (0.4 + 0.3 * np.sin(2 * np.pi * 31 * t))
    return (screech + sparks * 0.45) * env


def make_chime(dur=0.95):
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    c1 = np.sin(2 * np.pi * 523.25 * t) * np.exp(-t * 4.5)
    c2 = np.zeros(n)
    d = int(0.14 * SR)
    t2 = np.linspace(0, dur - 0.14, n - d, endpoint=False)
    c2[d:] = np.sin(2 * np.pi * 783.99 * t2) * np.exp(-t2 * 3.8)
    return (c1 + c2) * 0.35


def make_bed(total_dur):
    n = int(total_dur * SR)
    bed = np.zeros(n)
    beat = 60.0 / 120.0
    roots = [146.83, 146.83, 220.00, 220.00, 196.00, 196.00, 164.81, 164.81]
    t_cur = 0.0
    step = 0
    while t_cur < total_dur - 0.2:
        freq = roots[(step // 4) % len(roots)] * (2.0 if step % 2 == 1 else 1.0)
        pn = int(0.20 * SR)
        pt = np.linspace(0, 0.20, pn, endpoint=False)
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

    # Mix SFX + bed
    n_samples = int(np.ceil(total_dur * SR))
    sfx = np.zeros(n_samples, dtype=np.float64)
    for sc in timeline_scenes:
        sid, s, d = sc["id"], sc["start"], sc["duration"]
        if sc["index"] > 0:
            add_at(sfx, make_whoosh(0.18, 400, 2200), max(0.0, s - 0.05), gain=0.22)
        if sid in ("hook_train", "stable_wheels"):
            add_at(sfx, make_rail_clack(min(2.6, d * 0.85)), s + 0.1, gain=0.45)
        elif sid == "flange_grind":
            add_at(sfx, make_metal_grind(min(2.2, d * 0.78)), s + 0.35, gain=0.35)
        elif sid == "flat_fail":
            add_at(sfx, make_whoosh(0.45, 700, 200), s + d * 0.45, gain=0.45)
        elif sid == "cone_reveal":
            add_at(sfx, make_chime(0.75), s + 0.35, gain=0.35)
        elif sid in ("curve_magic", "self_steer"):
            add_at(sfx, make_whoosh(0.55, 300, 1800), s + 0.3, gain=0.28)
        elif sid == "outro_hero":
            add_at(sfx, make_whoosh(0.85, 500, 3200), s + 0.15, gain=0.32)
            add_at(sfx, make_chime(0.95), s + d * 0.55, gain=0.42)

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
    print(f"DONE Train Wheels audio: {total_dur:.2f}s -> {master_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
