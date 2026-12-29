import asyncio
import json
import os
import subprocess
import edge_tts

VOICE = "en-US-AndrewNeural"
RATE = "+12%"

SCENES = [
    {
        "id": "air_hop",
        "text": "Fill a plastic bottle with air, and it barely hops.",
        "highlight_words": ["air", "barely", "hops"],
        "pad_after": 0.18,
    },
    {
        "id": "water_blast",
        "text": "Add one-third water, and it blasts over a hundred feet.",
        "highlight_words": ["one-third", "water", "blasts", "hundred"],
        "pad_after": 0.22,
    },
    {
        "id": "drill_cork",
        "text": "First, drill a tight hole straight through a rubber cork.",
        "highlight_words": ["drill", "hole", "cork"],
        "pad_after": 0.14,
    },
    {
        "id": "insert_valve",
        "text": "Push a brass bike valve all the way inside.",
        "highlight_words": ["brass", "valve", "inside"],
        "pad_after": 0.14,
    },
    {
        "id": "glue_fins",
        "text": "Glue three stiff fins onto the tail for stability.",
        "highlight_words": ["Glue", "fins", "stability"],
        "pad_after": 0.16,
    },
    {
        "id": "pour_water",
        "text": "Now fill the bottle exactly one-third with water.",
        "highlight_words": ["fill", "one-third", "water"],
        "pad_after": 0.16,
    },
    {
        "id": "plug_flip",
        "text": "Jam the cork in tight, and flip it upside down.",
        "highlight_words": ["Jam", "tight", "flip"],
        "pad_after": 0.16,
    },
    {
        "id": "pump_air",
        "text": "Pump air through the valve until pressure hits eighty PSI.",
        "highlight_words": ["Pump", "pressure", "eighty", "PSI"],
        "pad_after": 0.20,
    },
    {
        "id": "air_spring",
        "text": "That trapped air acts like a coiled spring, slamming the water downward.",
        "highlight_words": ["coiled", "spring", "slamming", "downward"],
        "pad_after": 0.16,
    },
    {
        "id": "newton_thrust",
        "text": "Water is eight hundred times heavier than air, so blasting it down shoots the rocket up.",
        "highlight_words": ["eight", "hundred", "heavier", "shoots", "up"],
        "pad_after": 0.20,
    },
    {
        "id": "nasa_reveal",
        "text": "It's the exact same physics NASA uses to launch real rockets into orbit.",
        "highlight_words": ["physics", "NASA", "rockets", "orbit"],
        "pad_after": 0.22,
    },
    {
        "id": "outro_soar",
        "text": "Air stores the power. Water delivers the punch.",
        "highlight_words": ["Air", "power", "Water", "punch"],
        "pad_after": 0.65,
    },
]

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
CLIPS_DIR = os.path.join(OUT_DIR, "vo_clips")
os.makedirs(CLIPS_DIR, exist_ok=True)


def get_duration(path: str) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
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
                communicate = edge_tts.Communicate(
                    scene["text"], VOICE, rate=RATE, boundary="WordBoundary"
                )
                with open(mp3_path, "wb") as f:
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            f.write(chunk["data"])
                        elif chunk["type"] == "WordBoundary":
                            start_s = chunk["offset"] / 10_000_000.0
                            dur_s = chunk["duration"] / 10_000_000.0
                            words.append(
                                {
                                    "word": chunk["text"],
                                    "start": start_s,
                                    "end": start_s + dur_s,
                                }
                            )
                with open(words_path, "w") as f:
                    json.dump(words, f)
                await asyncio.sleep(1.2)
                break
            except Exception as e:
                print(f"  Retry {attempt+1} for {scene['id']}: {e}", flush=True)
                await asyncio.sleep(1.8 + min(attempt, 4) * 1.0)
        else:
            raise RuntimeError(f"Failed to synthesize {scene['id']}")
    # Trim leading/trailing silence slightly and convert to 48kHz mono wav, then pad
    # Actually keep exact timing from mp3 -> wav so WordBoundary offsets stay 100% accurate!
    pad_after = scene["pad_after"]
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            mp3_path,
            "-af",
            f"apad=pad_dur={pad_after}",
            "-ar",
            "48000",
            "-ac",
            "1",
            wav_path,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    dur = get_duration(wav_path)
    return wav_path, dur, words


async def main():
    timeline_scenes = []
    all_words = []
    wav_paths = []
    cursor = 0.0

    for idx, scene in enumerate(SCENES):
        wav_path, dur, words = await synth_scene(idx, scene)
        wav_paths.append(wav_path)
        hl_set = {w.lower().strip(".,!?") for w in scene["highlight_words"]}
        scene_words = []
        for w in words:
            clean = w["word"].lower().strip(".,!?")
            entry = {
                "word": w["word"],
                "start": round(cursor + w["start"], 4),
                "end": round(cursor + w["end"], 4),
                "highlight": clean in hl_set,
                "scene_id": scene["id"],
            }
            scene_words.append(entry)
            all_words.append(entry)

        timeline_scenes.append(
            {
                "index": idx,
                "id": scene["id"],
                "text": scene["text"],
                "start": round(cursor, 4),
                "end": round(cursor + dur, 4),
                "duration": round(dur, 4),
                "words": scene_words,
            }
        )
        cursor += dur
        print(f"Scene {idx+1:02d} [{scene['id']}]: {dur:.2f}s ({len(words)} words)")

    # Concatenate all scene wavs into voiceover.wav
    concat_list = os.path.join(CLIPS_DIR, "concat.txt")
    with open(concat_list, "w") as f:
        for p in wav_paths:
            f.write(f"file '{p}'\n")

    vo_path = os.path.join(OUT_DIR, "voiceover.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_list,
            "-c:a",
            "pcm_s16le",
            vo_path,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    total_dur = get_duration(vo_path)
    timeline = {
        "total_duration": round(total_dur, 4),
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "scenes": timeline_scenes,
        "words": all_words,
    }
    tl_path = os.path.join(OUT_DIR, "timeline.json")
    with open(tl_path, "w") as f:
        json.dump(timeline, f, indent=2)
    print(f"Total duration: {total_dur:.2f}s -> saved {tl_path}")


if __name__ == "__main__":
    asyncio.run(main())
