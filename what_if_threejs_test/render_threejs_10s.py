#!/usr/bin/env python3
"""Render all 240 frames (10s @ 24fps, 1280x720) of the Three.js 2.5D Hybrid Living-City scene
via headless Playwright Chromium and mux directly into MP4 with voiceover."""
import base64
import os
import subprocess
import time
from playwright.sync_api import sync_playwright

REPO = "/home/antigravity/jay312008/cartoon-short-studio"
SPRITE_DIR = os.path.join(REPO, "what_if_3d_test", "sprites")
OUT_DIR = os.path.join(REPO, "what_if_threejs_test")
VO_PATH = os.path.join(REPO, "what_if_3d_test", "vo_10s.mp3")
HTML_PATH = os.path.join(OUT_DIR, "scene.html")
MP4_PATH = os.path.join(OUT_DIR, "what_if_threejs_test_10s.mp4")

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
        # Wait 500ms for TextureLoader data URLs to decode
        page.wait_for_timeout(500)

        for f in range(240):
            page.evaluate("(idx) => window.renderFrame(idx)", f)
            page.screenshot(path=os.path.join(frames_dir, f"frame_{f:04d}.jpg"), type="jpeg", quality=92)
            if (f + 1) % 60 == 0:
                print(f"[THREEJS] Rendered {f+1}/240 frames ({time.time()-t0:.1f}s)", flush=True)
        browser.close()

    # Mux 24fps MP4 with same 10s voiceover
    subprocess.run([
        "ffmpeg", "-y", "-framerate", "24",
        "-i", os.path.join(frames_dir, "frame_%04d.jpg"),
        "-i", VO_PATH,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-af", "apad=pad_dur=2", "-t", "10.0",
        MP4_PATH
    ], check=True)
    print(f"DONE Three.js 10s test in {time.time()-t0:.1f}s -> {MP4_PATH}")

if __name__ == "__main__":
    main()
