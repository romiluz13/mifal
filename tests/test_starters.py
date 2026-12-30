"""The design skill's starting points: pages an agent copies and makes its own. These checks read the files a
visitor is served; how a page looks and moves is judged in a browser, not here."""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from support import REPO

STARTERS = REPO / "skills/frontend-design/starters"
# Bytes a visitor can download from each folder, at most. A scene from a CDN is stated in the README.
WEIGHT = {"scene-3d": 450_000, "drawn-story": 170_000, "play": 160_000, "film": 1_900_000}
VIDEO = 1_500_000
NOT_SERVED = (".py", ".md", ".txt")
SERVED_TEXT = (".html", ".js", ".css", ".svg")
REMOTE = re.compile(r"""(?:https?:)?//[\w-]+(?:\.[\w-]+)+[^\s"'`)<>]*""")
PINNED = re.compile(r"@\d+\.\d+\.\d+/")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags, self.words, self.links, self.headings = [], [], [], []
        self._hidden, self._h1, self.importmap, self.scripts = [], False, "", []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "a":
            self.links.append(attrs.get("href") or "")
        if tag in ("script", "style", "svg"):
            self._hidden.append((tag, attrs.get("type")))
        self._h1 = self._h1 or tag == "h1"

    def handle_endtag(self, tag):
        if self._hidden and self._hidden[-1][0] == tag:
            self._hidden.pop()
        if tag == "h1":
            self._h1 = False

    def handle_data(self, data):
        if self._hidden:
            tag, kind = self._hidden[-1]
            if tag == "script" and kind == "importmap":
                self.importmap += data
            elif tag == "script":
                self.scripts.append(data)
            return
        self.words += data.split()
        if self._h1:
            self.headings += data.split()


def page(name):
    return Page((STARTERS / name / "index.html").read_text(encoding="utf-8"))


def served(name):
    return [p for p in sorted((STARTERS / name).rglob("*")) if p.is_file() and p.suffix not in NOT_SERVED]


def local_references(name):
    found = []
    for path in served(name):
        if path.suffix not in SERVED_TEXT:
            continue
        # A data: URI may hold a url() of its own, which names no file.
        text = re.sub(r"""url\(\s*(["'])data:.*?\1\s*\)""", "", path.read_text(encoding="utf-8"))
        found += [(path, m) for m in re.findall(r"""url\(\s*["']?([^"')#]+)""", text)]
        found += [(path, m) for m in re.findall(r"""["'](\.{0,2}/?[\w./-]+\.(?:js|css|webp|jpg|png|mp4|woff2))["']""",
                                                text)]
    return [(path, ref) for path, ref in found if not REMOTE.match(ref) and not ref.startswith("data:")]


class Starters(unittest.TestCase):
    def test_the_four_starting_points_are_there(self):
        self.assertEqual(sorted(p.name for p in STARTERS.iterdir() if p.is_dir()), sorted(WEIGHT))

    def test_the_words_are_in_the_html(self):
        for name in WEIGHT:
            with self.subTest(starter=name):
                found = page(name)
                self.assertGreaterEqual(len(found.words), 150)
                self.assertTrue(found.headings, "no words in an h1")

    def test_a_picture_stands_in_without_script(self):
        for name in WEIGHT:
            with self.subTest(starter=name):
                tags = page(name).tags
                pictures = [a["src"] for t, a in tags
                            if t == "img" and a.get("alt") and (STARTERS / name / a.get("src", "")).is_file()]
                drawings = [a for t, a in tags if t == "svg" and a.get("viewbox") and a.get("aria-label")]
                self.assertTrue(pictures or drawings, "neither a described img nor a described inline svg")

    def test_script_has_a_branch_for_reduced_motion(self):
        for name in WEIGHT:
            with self.subTest(starter=name):
                code = page(name).scripts + [p.read_text(encoding="utf-8") for p in served(name) if p.suffix == ".js"]
                self.assertRegex("\n".join(code), r"""matchMedia\(\s*["']\(prefers-reduced-motion""")

    def test_every_local_reference_exists(self):
        for name in WEIGHT:
            with self.subTest(starter=name):
                missing = [f"{path.name} -> {ref}" for path, ref in local_references(name)
                           if not (path.parent / ref).is_file()]
                self.assertEqual(missing, [])

    def test_no_remote_file_is_unpinned(self):
        for name in WEIGHT:
            with self.subTest(starter=name):
                found = page(name)
                checked = json.loads(found.importmap).get("integrity", {}) if found.importmap else {}
                checked.update({a.get("href") or a.get("src"): a["integrity"] for _, a in found.tags if a.get("integrity")})
                loose = []
                for path in served(name):
                    if path.suffix not in SERVED_TEXT:
                        continue
                    for url in REMOTE.findall(path.read_text(encoding="utf-8")):
                        if url in found.links or url.startswith("http://www.w3.org/"):
                            continue
                        if not (url.startswith("https://") and PINNED.search(url)
                                and checked.get(url, "").startswith("sha384-")):
                            loose.append(f"{path.name}: {url}")
                self.assertEqual(loose, [])

    def test_each_stays_under_its_weight(self):
        for name in WEIGHT:
            with self.subTest(starter=name):
                total = sum(p.stat().st_size for p in served(name))
                self.assertLessEqual(total, WEIGHT[name])
                for video in (p for p in served(name) if p.suffix == ".mp4"):
                    self.assertLessEqual(video.stat().st_size, VIDEO)

    def test_the_film_is_a_video_that_can_start_before_it_has_all_arrived(self):
        data = (STARTERS / "film/film.mp4").read_bytes()
        boxes, at = [], 0
        while at + 8 <= len(data):
            size = int.from_bytes(data[at:at + 4], "big")
            boxes.append(data[at + 4:at + 8])
            at += size if size > 1 else len(data)
        self.assertLess(boxes.index(b"moov"), boxes.index(b"mdat"))

    def test_the_film_has_one_source_for_its_frame_rate_and_length(self):
        scene = (STARTERS / "film/scene.js").read_text(encoding="utf-8")
        fps = int(re.search(r"\bFPS = (\d+)", scene)[1])
        duration = float(re.search(r"\bDURATION = ([\d.]+)", scene)[1])
        stills = re.search(r"\bSTILLS = \[([^\]]*)\]", scene)[1].split(",")
        for name in ("render.py", "render.html", "scroll.js"):
            with self.subTest(file=name):
                text = (STARTERS / "film" / name).read_text(encoding="utf-8")
                self.assertNotRegex(text, r"\b(FPS|DURATION)\s*=\s*\d")
                self.assertNotRegex(text, r"\[\s*[\d.]+(\s*,\s*[\d.]+){2,}", "a second list of moments")
        data = (STARTERS / "film/film.mp4").read_bytes()
        at = data.index(b"mvhd") + 16
        scale, length = (int.from_bytes(data[i:i + 4], "big") for i in (at, at + 4))
        self.assertAlmostEqual(length / scale, (math.floor(duration * fps) + 1) / fps, delta=.5 / fps,
                               msg="film.mp4 is not the film scene.js describes: run render.py")
        chapters = [a for _, a in page("film").tags if "chapter" in (a.get("class") or "").split()]
        self.assertEqual(len(chapters), len(stills) + 1, "one chapter for each still, and one for the end")

    def test_single_letter_keys_belong_to_the_game_and_not_to_the_page(self):
        text = (STARTERS / "play/game.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"(?m)^(.*)addEventListener\('keydown'", text), ["hero."])

    def test_no_key_is_acted_on_bare(self):
        for path in (p for name in WEIGHT for p in served(name) if p.suffix in (".js", ".html")):
            text = path.read_text(encoding="utf-8")
            if "keydown" not in text:
                continue
            with self.subTest(file=str(path.relative_to(STARTERS))):
                for word in ("metaKey", "ctrlKey", "altKey", "shiftKey", "contenteditable", "textarea", "select"):
                    self.assertIn(word.lower(), text.lower())

    def test_aria_current_says_step_or_is_not_there(self):
        for path in (p for name in WEIGHT for p in served(name) if p.suffix in (".js", ".html")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=str(path.relative_to(STARTERS))):
                self.assertFalse(re.search(r"""toggleAttribute\(\s*["']aria-current""", text), "writes an empty value")
                values = re.findall(r"""(?:\saria-current=|setAttribute\(\s*["']aria-current["']\s*,)\s*["']([^"']*)""",
                                    text)
                self.assertEqual([v for v in values if v != "step"], [])

    def test_the_drawing_is_the_one_its_generator_makes(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(shutil.copytree(STARTERS / "drawn-story", Path(tmp) / "drawn-story"))
            subprocess.run([sys.executable, "-B", str(copy / "draw.py")], check=True, capture_output=True, timeout=60)
            self.assertTrue((copy / "index.html").read_bytes() == (STARTERS / "drawn-story/index.html").read_bytes(),
                            "index.html and draw.py disagree: run draw.py")

    def test_the_readme_is_short_names_each_and_forbids_the_borrowed_look(self):
        text = (STARTERS / "README.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(text.splitlines()), 60)
        for name in WEIGHT:
            self.assertIn(f"`{name}/`", text)
        self.assertIn("do not ship the starter's own look", text.lower())


if __name__ == "__main__":
    unittest.main()
