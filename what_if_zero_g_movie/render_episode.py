#!/usr/bin/env python3
"""Parallel Three.js frame renderer (step=2 animated-on-2s @ 24fps) for the sculpted GLB 3D city episode."""
import base64
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from playwright.sync_api import sync_playwright

REPO = "/home/antigravity/jay312008/cartoon-short-studio"
DIR = os.path.join(REPO, "what_if_zero_g_movie")
SPRITE_DIR = os.path.join(REPO, "what_if_threejs_20s", "sprites")
FRAMES_DIR = os.path.join(DIR, "frames")
os.makedirs(FRAMES_DIR, exist_ok=True)


def load_sprites():
    out = {}
    for fname in os.listdir(SPRITE_DIR):
        if fname.endswith(".png"):
            k = os.path.splitext(fname)[0]
            with open(os.path.join(SPRITE_DIR, fname), "rb") as f:
                out[k] = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
    return out


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIR, **kwargs)
    def log_message(self, format, *args):
        pass


def main():
    start_f = int(sys.argv[1])
    end_f = int(sys.argv[2])
    step = int(sys.argv[3]) if len(sys.argv) > 3 else 2

    with open(os.path.join(DIR, "timeline.json")) as f:
        tl = json.load(f)

    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    sprites = load_sprites()
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=[
            "--use-gl=angle", "--use-angle=swiftshader",
            "--enable-webgl", "--ignore-gpu-blocklist"
        ])
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(f"http://127.0.0.1:{port}/episode_scene.html", wait_until="networkidle")
        page.wait_for_function("window.cityReady === true", timeout=45000)
        page.evaluate("([s, tl]) => window.initEpisode(s, tl)", [sprites, tl])
        page.wait_for_timeout(800)

        done = 0
        for f in range(start_f, end_f, step):
            out_p = os.path.join(FRAMES_DIR, f"frame_{f:04d}.jpg")
            if os.path.exists(out_p):
                continue
            page.evaluate("(idx) => window.renderFrame(idx)", f)
            page.screenshot(path=out_p, type="jpeg", quality=90, timeout=60000)
            done += 1
            if done % 60 == 0:
                print(f"[WORKER {start_f}-{end_f}] {done} frames ({time.time()-t0:.1f}s)", flush=True)
        browser.close()
    httpd.shutdown()
    print(f"WORKER_DONE {start_f}-{end_f} ({done} rendered in {time.time()-t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
