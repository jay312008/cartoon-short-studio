#!/usr/bin/env python3
"""Generate crisp 30-second narration for the 3D Anime Cel-Shaded Showcase."""
import asyncio
import os
import subprocess
import edge_tts

OUT_DIR = "/home/antigravity/jay312008/cartoon-short-studio/what_if_anime_30s"
os.makedirs(OUT_DIR, exist_ok=True)
MP3_PATH = os.path.join(OUT_DIR, "vo_30s.mp3")
WAV_PATH = os.path.join(OUT_DIR, "vo_30s.wav")

TEXT = (
    "What if gravity turned off for ten seconds every single hour? "
    "It starts like any normal morning in your apartment. You grab your backpack and head outside. "
    "Down on the street, the tram is rolling past the corner shops, and everyone is rushing to work. "
    "Then the clock strikes ten... your stomach drops... "
    "and suddenly, you and everyone on the block lift straight off the pavement and float above the rooftops!"
)

async def main():
    for attempt in range(8):
        try:
            comm = edge_tts.Communicate(TEXT, "en-US-AndrewNeural", rate="+4%")
            await comm.save(MP3_PATH)
            break
        except Exception as e:
            print(f"Retry {attempt+1}: {e}", flush=True)
            await asyncio.sleep(2)
    subprocess.run([
        "ffmpeg", "-y", "-i", MP3_PATH, "-ar", "44100", "-ac", "2", WAV_PATH
    ], check=True)
    dur = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", WAV_PATH
    ]).decode().strip()
    print(f"VO_30S_READY: {dur}s -> {WAV_PATH}")

if __name__ == "__main__":
    asyncio.run(main())
