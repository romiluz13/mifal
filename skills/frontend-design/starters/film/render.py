#!/usr/bin/env python3
"""Renders scene.js to film.mp4 and the stills still-0.webp ... (still-0 is the poster). Needs agent-browser,
ffmpeg with libx264 and ffprobe. The browser draws; ffmpeg only encodes. Frame rate, length and moments come from
scene.js. Nothing beside this file is replaced unless the whole film came out."""
import functools
import http.server
import json
import math
import pathlib
import shutil
import subprocess
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
SESSION = "starter-film"


def handler(made):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_POST(self):
            name = pathlib.PurePosixPath(self.path).name
            (made / name).write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    return functools.partial(Handler, directory=str(HERE))


def browser(*args):
    return subprocess.run(["agent-browser", "--session", SESSION, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def check(film, fps, duration, stills):
    held = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                               "stream=nb_read_frames", "-of", "csv=p=0", str(film)], check=True,
                              capture_output=True, text=True).stdout.strip())
    wanted = math.floor(duration * fps) + 1
    if held != wanted:
        raise SystemExit("the film holds %d frames, but %s s at %s frames a second in scene.js is %d: nothing was "
                         "replaced" % (held, duration, fps, wanted))
    if max(stills) >= duration:
        raise SystemExit("scene.js wants a still at %s s of a film %s s long: nothing was replaced"
                         % (max(stills), duration))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        made = pathlib.Path(tmp)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(made))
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
            film = json.loads(browser("eval", "window.film"))
        finally:
            browser("close")
            server.shutdown()
        # A keyframe every 24 frames keeps a scrubbed seek short without tripling the size; faststart lets it play
        # before it has all arrived.
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(film["fps"]), "-i", str(made / "frame-%04d.png"),
                        "-vf", "scale=720:720:flags=lanczos:out_color_matrix=bt709,format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryslow", "-crf", "32", "-g", "24", "-keyint_min", "24",
                        "-sc_threshold", "0", "-colorspace", "bt709", "-color_primaries", "bt709",
                        "-color_trc", "bt709", "-movflags", "+faststart", "-an", str(made / "film.mp4")], check=True)
        check(made / "film.mp4", **film)
        for old in HERE.glob("still-*.webp"):
            old.unlink()
        for new in [made / "film.mp4", *made.glob("still-*.webp")]:
            shutil.move(new, HERE / new.name)
    for path in [HERE / "film.mp4", *sorted(HERE.glob("still-*.webp"))]:
        print(path.name, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
