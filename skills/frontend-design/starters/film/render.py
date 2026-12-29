#!/usr/bin/env python3
"""Renders scene.js to film.mp4 and the stills still-0.webp ... (still-0 is the poster). Needs agent-browser and
ffmpeg with libx264. The browser draws; ffmpeg only encodes."""
import functools
import http.server
import pathlib
import subprocess
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
SESSION = "starter-film"
FPS = 30


def handler(frames):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_POST(self):
            name = pathlib.PurePosixPath(self.path).name
            into = HERE if name.startswith("still-") else frames
            (into / name).write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    return functools.partial(Handler, directory=str(HERE))


def browser(*args):
    return subprocess.run(["agent-browser", "--session", SESSION, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        frames = pathlib.Path(tmp)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(frames))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser("open", "http://127.0.0.1:%d/render.html" % server.server_port)
            for _ in range(600):
                state = browser("eval", "window.done || ''").strip('"')
                if state:
                    break
                time.sleep(1)
            if state != "ok":
                raise SystemExit("the browser did not finish drawing: %s" % (state or "timed out"))
        finally:
            browser("close")
            server.shutdown()
        # A keyframe every 24 frames keeps a scrubbed seek short without tripling the size; faststart lets it play
        # before it has all arrived.
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames / "frame-%04d.png"),
                        "-vf", "scale=720:720:flags=lanczos:out_color_matrix=bt709,format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryslow", "-crf", "32", "-g", "24", "-keyint_min", "24",
                        "-sc_threshold", "0", "-colorspace", "bt709", "-color_primaries", "bt709",
                        "-color_trc", "bt709", "-movflags", "+faststart", "-an", str(HERE / "film.mp4")], check=True)
    for path in [HERE / "film.mp4", *sorted(HERE.glob("still-*.webp"))]:
        print(path.name, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
