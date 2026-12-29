import functools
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

OUT_DIR = os.path.dirname(os.path.abspath(__file__))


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
    tl_path = os.path.join(OUT_DIR, "timeline.json")
    audio_path = os.path.join(OUT_DIR, "audio_master.wav")
    out_mp4 = os.path.join(OUT_DIR, "bottle_rocket_explainer_short.mp4")
    preview_dir = os.path.join(OUT_DIR, "preview_frames")
    os.makedirs(preview_dir, exist_ok=True)

    with open(tl_path) as f:
        tl = json.load(f)

    fps = tl["fps"]
    total_dur = tl["total_duration"]
    total_frames = int(round(total_dur * fps))
    print(f"Rendering {total_frames} frames ({total_dur:.2f}s @ {fps}fps) -> {out_mp4}")

    # Pick one mid-scene timestamp per scene for our 12-frame visual QA contact sheet
    sample_frames = {}
    for sc in tl["scenes"]:
        mid_t = sc["start"] + sc["duration"] * 0.56
        f_idx = min(total_frames - 1, max(0, int(round(mid_t * fps))))
        sample_frames[f_idx] = (sc["index"], sc["id"])

    httpd, port = start_server(OUT_DIR)
    base_url = f"http://127.0.0.1:{port}"

    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-r",
        str(fps),
        "-i",
        "-",
        "-i",
        audio_path,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        out_mp4,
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
            page.goto(f"{base_url}/renderer.html", wait_until="networkidle")
            image_urls = {
                "air_hop": f"{base_url}/assets/scene_01_air_hop.jpg",
                "water_blast": f"{base_url}/assets/scene_02_water_blast.jpg",
                "insert_valve": f"{base_url}/assets/scene_04_insert_valve.jpg",
            }
            page.evaluate("([tl, imgs]) => window.initRenderer(tl, imgs)", [tl, image_urls])

            for f_idx in range(total_frames):
                t = f_idx / fps
                page.evaluate("(t) => window.renderFrame(t)", t)
                jpg_bytes = page.screenshot(type="jpeg", quality=95)
                proc.stdin.write(jpg_bytes)

                if f_idx in sample_frames:
                    s_idx, s_id = sample_frames[f_idx]
                    with open(os.path.join(preview_dir, f"{s_idx:02d}_{s_id}.jpg"), "wb") as pf:
                        pf.write(jpg_bytes)

                if (f_idx + 1) % 150 == 0 or f_idx == total_frames - 1:
                    elapsed = time.time() - t0
                    rate = (f_idx + 1) / max(0.01, elapsed)
                    print(f"  Frame {f_idx+1}/{total_frames} ({rate:.1f} fps)", flush=True)

            browser.close()
    finally:
        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
        ret = proc.wait()
        httpd.shutdown()
        if ret != 0:
            print("FFmpeg error:\n", stderr_out, file=sys.stderr)
            sys.exit(ret)

    # Build 4x3 visual QA contact sheet
    cols, rows = 4, 3
    tw, th = 360, 640
    sheet = Image.new("RGB", (cols * tw, rows * th), (15, 18, 24))
    for sc in tl["scenes"]:
        idx = sc["index"]
        fp = os.path.join(preview_dir, f"{idx:02d}_{sc['id']}.jpg")
        if os.path.exists(fp):
            im = Image.open(fp).resize((tw, th), Image.Resampling.LANCZOS)
            r, c = divmod(idx, cols)
            sheet.paste(im, (c * tw, r * th))
    sheet_path = os.path.join(OUT_DIR, "qa_contact_sheet.jpg")
    sheet.save(sheet_path, quality=92)
    print(f"DONE in {time.time() - t0:.1f}s! Video: {out_mp4} | Contact sheet: {sheet_path}")


if __name__ == "__main__":
    main()
