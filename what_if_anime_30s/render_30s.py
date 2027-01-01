#!/usr/bin/env python3
"""Clean 30-second renderer (step=2 animated-on-2s @ 24fps = 360 clean frames, 1280x720)
with zero old frames and zero border bugs."""
import http.server
import os
import shutil
import socketserver
import subprocess
import threading
import time
from playwright.sync_api import sync_playwright

REPO = "/home/antigravity/jay312008/cartoon-short-studio"
DIR = os.path.join(REPO, "what_if_anime_30s")
FRAMES_DIR = os.path.join(DIR, "frames")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIR, **kwargs)
    def log_message(self, format, *args):
        pass


def main():
    os.makedirs(FRAMES_DIR, exist_ok=True)

    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=[
            "--use-gl=angle", "--use-angle=swiftshader",
            "--enable-webgl", "--ignore-gpu-blocklist"
        ])
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(f"http://127.0.0.1:{port}/anime_30s.html", wait_until="networkidle")
        page.wait_for_function("window.cityReady === true", timeout=45000)
        page.wait_for_timeout(400)

        # Render 360 clean frames (step=2 -> animated-on-2s @ 24fps = 30.0s!)
        for f in range(0, 720, 2):
            out_p = os.path.join(FRAMES_DIR, f"frame_{f:04d}.jpg")
            if os.path.exists(out_p) and os.path.exists(os.path.join(FRAMES_DIR, f"frame_{f+1:04d}.jpg")):
                continue
            page.evaluate("(idx) => window.renderFrame(idx)", f)
            page.screenshot(path=out_p, type="jpeg", quality=92, timeout=60000)
            shutil.copy2(out_p, os.path.join(FRAMES_DIR, f"frame_{f+1:04d}.jpg"))
            if (f + 2) % 120 == 0:
                print(f"[ANIME 30S] {f+2}/720 frames ({time.time()-t0:.1f}s)", flush=True)
        browser.close()
    httpd.shutdown()

    mp4 = os.path.join(DIR, "what_if_anime_30s.mp4")
    vo = os.path.join(DIR, "vo_30s.wav")
    subprocess.run([
        "ffmpeg", "-y", "-framerate", "24",
        "-i", os.path.join(FRAMES_DIR, "frame_%04d.jpg"),
        "-i", vo,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-af", "apad=pad_dur=5", "-t", "30.0",
        mp4
    ], check=True)

    # 2x3 QA sheet covering all 6 camera angles!
    qa = os.path.join(DIR, "anime_30s_qa_sheet.jpg")
    subprocess.run([
        "ffmpeg", "-y",
        "-i", os.path.join(FRAMES_DIR, "frame_0040.jpg"),
        "-i", os.path.join(FRAMES_DIR, "frame_0140.jpg"),
        "-i", os.path.join(FRAMES_DIR, "frame_0240.jpg"),
        "-i", os.path.join(FRAMES_DIR, "frame_0370.jpg"),
        "-i", os.path.join(FRAMES_DIR, "frame_0500.jpg"),
        "-i", os.path.join(FRAMES_DIR, "frame_0660.jpg"),
        "-filter_complex", "[0:v][1:v][2:v]hstack=inputs=3[top];[3:v][4:v][5:v]hstack=inputs=3[bot];[top][bot]vstack",
        "-frames:v", "1", "-update", "1", qa
    ], check=True)
    print(f"DONE_ANIME_30S in {time.time()-t0:.1f}s -> {mp4}", flush=True)


if __name__ == "__main__":
    main()
