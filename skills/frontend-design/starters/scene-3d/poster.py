#!/usr/bin/env python3
"""Photographs the scene's first moment for the still pictures: poster.webp and poster-tall.webp. Run it again
after any change to the scene, the camera's first stop or the sky. Needs agent-browser on the PATH."""
import base64
import functools
import http.server
import json
import pathlib
import subprocess
import threading

HERE = pathlib.Path(__file__).resolve().parent
SESSION = "starter-poster"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def browser(*args):
    return subprocess.run(["agent-browser", "--session", SESSION, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(HERE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for shape, name in (("wide", "poster.webp"), ("tall", "poster-tall.webp")):
            browser("open", "http://127.0.0.1:%d/index.html?still=%s" % (server.server_port, shape))
            browser("wait", "--fn", "typeof window.still === 'string'")
            data = json.loads(browser("eval", "window.still"))
            (HERE / name).write_bytes(base64.b64decode(data.split(",", 1)[1]))
            print(name, (HERE / name).stat().st_size, "bytes")
    finally:
        browser("close")
        server.shutdown()


if __name__ == "__main__":
    main()
