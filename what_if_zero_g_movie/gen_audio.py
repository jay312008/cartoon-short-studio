#!/usr/bin/env python3
"""Generate 3-act energetic narration for 'What If Gravity Turned Off for 10 Seconds Every Hour?'
with per-scene MP3s, concatenated master audio, and exact timeline.json."""
import asyncio
import json
import os
import subprocess
import edge_tts

OUT_DIR = "/home/antigravity/jay312008/cartoon-short-studio/what_if_zero_g_movie"
AUDIO_DIR = os.path.join(OUT_DIR, "audio")
os.makedirs(AUDIO_DIR, exist_ok=True)

SCENES = [
    {
        "id": "01_hook_city",
        "shot": "wide_street",
        "badge": "09:59:50 AM",
        "text": "What if gravity turned off for ten seconds every single hour? Picture a normal sunny morning in your neighborhood. The tram is rolling past the corner shops, and people are walking to work."
    },
    {
        "id": "02_sidewalk_walk",
        "shot": "side_track",
        "badge": "09:59:55 AM",
        "text": "You're strolling past the bakery, coffee in hand, completely relaxed. You have no idea that in five seconds, the entire planet is about to let go."
    },
    {
        "id": "03_countdown_realize",
        "shot": "closeup_worried",
        "badge": "10:00:00 — ZERO-G!",
        "text": "The clock strikes ten. Suddenly, your stomach drops. Your shoes lift an inch off the pavement... and every single person on the street freezes in shock."
    },
    {
        "id": "04_zero_g_lift",
        "shot": "zero_g_wide",
        "badge": "T+03s FLOATING",
        "text": "Within three seconds, you and everyone around you are drifting twenty feet into the sky! Bicycles, coffee cups, and street cones float right beside you."
    },
    {
        "id": "05_zero_g_closeup",
        "shot": "zero_g_closeup",
        "badge": "T+07s NO GRIP",
        "text": "You wave your arms trying to swim back down, but air gives you almost zero push. If you didn't grab a lamppost or balcony railing in time, you're stuck up here."
    },
    {
        "id": "06_gravity_returns",
        "shot": "drop_landing",
        "badge": "10:00:10 — GRAVITY ON!",
        "text": "Then, at ten seconds sharp... gravity snaps back on! Everyone drops straight down toward the street, scrambling to land on awnings and soft bushes."
    },
    {
        "id": "07_city_adapts",
        "shot": "street_adapt",
        "badge": "1 HOUR LATER",
        "text": "Within a single week, the entire city changes forever. Every sidewalk gets heavy steel grab-bars, and every citizen wears a countdown watch on their wrist."
    },
    {
        "id": "08_ending_hook",
        "shot": "sunset_outro",
        "badge": "10:59:58 AM",
        "text": "You step outside, check your watch, and grip the railing just in time. Because in this city... ten seconds in the sky is just part of your morning commute."
    },
]


def get_duration(path: str) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ]).decode().strip()
    return float(out)


async def gen_scene_audio(scene):
    out_mp3 = os.path.join(AUDIO_DIR, f"{scene['id']}.mp3")
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000:
        return out_mp3
    for attempt in range(10):
        try:
            comm = edge_tts.Communicate(scene["text"], "en-US-AndrewNeural", rate="+6%")
            await comm.save(out_mp3)
            return out_mp3
        except Exception as e:
            print(f"Retry {attempt+1} for {scene['id']}: {e}", flush=True)
            await asyncio.sleep(2)
    raise RuntimeError(f"Failed TTS for {scene['id']}")


async def main():
    timeline = []
    concat_list = os.path.join(AUDIO_DIR, "concat.txt")
    t_cur = 0.0
    lines = []
    for s in SCENES:
        mp3 = await gen_scene_audio(s)
        dur = get_duration(mp3)
        entry = {
            "id": s["id"],
            "shot": s["shot"],
            "badge": s["badge"],
            "text": s["text"],
            "start": round(t_cur, 3),
            "end": round(t_cur + dur, 3),
            "duration": round(dur, 3),
        }
        timeline.append(entry)
        lines.append(f"file '{mp3}'\n")
        t_cur += dur
        print(f"  {s['id']}: {dur:.2f}s (total {t_cur:.2f}s)", flush=True)

    with open(concat_list, "w") as f:
        f.writelines(lines)

    master_wav = os.path.join(OUT_DIR, "audio_master.wav")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
        "-ar", "44100", "-ac", "2", master_wav
    ], check=True)

    with open(os.path.join(OUT_DIR, "timeline.json"), "w") as f:
        json.dump({"total_duration": round(t_cur, 3), "fps": 24, "scenes": timeline}, f, indent=2)
    print(f"AUDIO_READY: {t_cur:.2f}s -> {master_wav}")


if __name__ == "__main__":
    asyncio.run(main())
