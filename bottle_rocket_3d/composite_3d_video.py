import functools
import glob
import http.server
import json
import os
import socketserver
import subprocess
import sys
import threading
import time
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = "/home/antigravity/jay312008/cartoon-short-studio"
OUT_BASE = os.path.join(ROOT, "bottle_rocket_3d")
FRAMES_DIR = os.path.join(OUT_BASE, "frames_3d")
TIMELINE_PATH = os.path.join(ROOT, "bottle_rocket_short", "timeline.json")
AUDIO_PATH = os.path.join(ROOT, "bottle_rocket_short", "audio_master.wav")
OUT_MP4 = os.path.join(OUT_BASE, "bottle_rocket_3d_explainer_short.mp4")
FPS = 24


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(directory: str):
    handler = functools.partial(QuietHandler, directory=directory)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def main():
    with open(TIMELINE_PATH) as f:
        tl = json.load(f)

    # Collect ordered (frame_rel_path, sid, u, t) across all 12 scenes
    frame_plan = []
    preview_targets = {}
    for sc in tl["scenes"]:
        idx = sc["index"]
        sid = sc["id"]
        sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sid}")
        jpgs = sorted(glob.glob(os.path.join(sc_dir, "frame_*.jpg")))
        if not jpgs:
            raise RuntimeError(f"Missing rendered 3D frames in {sc_dir}")
        n = len(jpgs)
        mid_i = int(round(n * 0.56))
        for i, jp in enumerate(jpgs):
            u = i / max(1, n - 1)
            t = sc["start"] + u * sc["duration"]
            rel = os.path.relpath(jp, OUT_BASE)
            if i == mid_i:
                preview_targets[len(frame_plan)] = (idx, sid)
            frame_plan.append((rel, sid, u, t))

    total_frames = len(frame_plan)
    print(f"Compositing {total_frames} Blender 3D frames @ {FPS}fps -> {OUT_MP4}", flush=True)

    qa_dir = os.path.join(OUT_BASE, "final_qa_frames")
    os.makedirs(qa_dir, exist_ok=True)

    httpd, port = start_server(OUT_BASE)
    base_url = f"http://127.0.0.1:{port}"

    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        AUDIO_PATH,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        OUT_MP4,
    ]

    t0 = time.time()
    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.goto(f"{base_url}/overlay_renderer.html", wait_until="networkidle")
            page.evaluate("(tl) => window.initOverlay(tl)", tl)

            for f_idx, (rel, sid, u, t) in enumerate(frame_plan):
                url = f"{base_url}/{rel}"
                page.evaluate("([url, sid, u, t]) => window.compositeFrame(url, sid, u, t)", [url, sid, u, t])
                jpg_bytes = page.screenshot(type="jpeg", quality=95)
                proc.stdin.write(jpg_bytes)

                if f_idx in preview_targets:
                    s_idx, s_id = preview_targets[f_idx]
                    with open(os.path.join(qa_dir, f"{s_idx:02d}_{s_id}.jpg"), "wb") as pf:
                        pf.write(jpg_bytes)

                if (f_idx + 1) % 120 == 0 or f_idx == total_frames - 1:
                    el = time.time() - t0
                    print(f"  Frame {f_idx+1}/{total_frames} ({(f_idx+1)/max(0.01, el):.1f} fps)", flush=True)

            browser.close()
    finally:
        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
        ret = proc.wait()
        httpd.shutdown()
        if ret != 0:
            print("FFmpeg error:\n", stderr_out, file=sys.stderr)
            sys.exit(ret)

    # Final 4x3 QA contact sheet
    sheet = Image.new("RGB", (4 * 360, 3 * 640), (15, 18, 24))
    for sc in tl["scenes"]:
        idx = sc["index"]
        fp = os.path.join(qa_dir, f"{idx:02d}_{sc['id']}.jpg")
        if os.path.exists(fp):
            im = Image.open(fp).resize((360, 640), Image.Resampling.LANCZOS)
            r, c = divmod(idx, 4)
            sheet.paste(im, (c * 360, r * 640))
    sheet_path = os.path.join(OUT_BASE, "final_3d_qa_sheet.jpg")
    sheet.save(sheet_path, quality=92)
    print(f"DONE in {time.time()-t0:.1f}s -> {OUT_MP4} | {sheet_path}", flush=True)


if __name__ == "__main__":
    main()
