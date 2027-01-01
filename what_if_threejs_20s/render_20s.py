#!/usr/bin/env python3
"""Render all 480 frames (20s @ 24fps, 1280x720) of the Three.js 2.5D Hybrid Living-City
+ Zero-G Showcase via headless Playwright Chromium, with 20s edge-tts voiceover."""
import asyncio
import base64
import os
import subprocess
import time
import edge_tts
from playwright.sync_api import sync_playwright

REPO = "/home/antigravity/jay312008/cartoon-short-studio"
OUT_DIR = os.path.join(REPO, "what_if_threejs_20s")
SPRITE_DIR = os.path.join(OUT_DIR, "sprites")
VO_PATH = os.path.join(OUT_DIR, "vo_20s.mp3")
HTML_PATH = os.path.join(OUT_DIR, "scene_20s.html")
MP4_PATH = os.path.join(OUT_DIR, "what_if_threejs_20s.mp4")

SCRIPT_TEXT = (
    "What if gravity turned off for ten seconds every single hour? "
    "Picture a normal sunny morning in your city. People are walking to work, "
    "grabbing coffee, and crossing the street. "
    "Then the clock hits the hour... you feel your stomach drop... "
    "and suddenly, you, everyone around you, and every café chair on the block starts floating into the sky!"
)

async def gen_vo():
    for attempt in range(8):
        try:
            comm = edge_tts.Communicate(SCRIPT_TEXT, "en-US-AndrewNeural", rate="+6%")
            await comm.save(VO_PATH)
            print("VO_20S_OK", flush=True)
            return
        except Exception as e:
            print(f"VO retry {attempt+1}: {e}", flush=True)
            await asyncio.sleep(2)
    raise RuntimeError("VO failed")

def load_sprites():
    sprites = {}
    for fname in os.listdir(SPRITE_DIR):
        if fname.endswith(".png"):
            key = os.path.splitext(fname)[0]
            with open(os.path.join(SPRITE_DIR, fname), "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            sprites[key] = f"data:image/png;base64,{b64}"
    return sprites

def main():
    t0 = time.time()
    asyncio.run(gen_vo())
    sprites = load_sprites()
    frames_dir = os.path.join(OUT_DIR, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=[
            "--use-gl=angle", "--use-angle=swiftshader",
            "--enable-webgl", "--ignore-gpu-blocklist"
        ])
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(f"file://{HTML_PATH}", wait_until="networkidle")
        page.wait_for_function("typeof window.initSprites === 'function'")
        page.evaluate("(s) => window.initSprites(s)", sprites)
        page.wait_for_timeout(800)

        for f in range(480):
            page.evaluate("(idx) => window.renderFrame(idx)", f)
            page.screenshot(path=os.path.join(frames_dir, f"frame_{f:04d}.jpg"), type="jpeg", quality=90)
            if (f + 1) % 120 == 0:
                print(f"[THREEJS 20S] Rendered {f+1}/480 frames ({time.time()-t0:.1f}s)", flush=True)
        browser.close()

    subprocess.run([
        "ffmpeg", "-y", "-framerate", "24",
        "-i", os.path.join(frames_dir, "frame_%04d.jpg"),
        "-i", VO_PATH,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-af", "apad=pad_dur=3", "-t", "20.0",
        MP4_PATH
    ], check=True)
    print(f"DONE Three.js 20s in {time.time()-t0:.1f}s -> {MP4_PATH}", flush=True)

if __name__ == "__main__":
    main()
