import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SITE = REPO / 'site'


class Page(HTMLParser):
    """What the page holds as it is served, before any script runs."""

    def __init__(self):
        super().__init__()
        self.headings = []
        self.ids = set()
        self.anchors = []
        self.files = []
        self.tags = {}
        self.heading = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.add(attrs['id'])
            self.tags[attrs['id']] = attrs
        if tag == 'a':
            self.anchors.append(attrs['href'])
        elif tag in ('link', 'use'):
            self.files.append(attrs['href'])
        if 'src' in attrs:
            self.files.append(attrs['src'])
        if tag in ('h1', 'h2'):
            self.heading = True
            self.headings.append('')

    def handle_endtag(self, tag):
        if tag in ('h1', 'h2'):
            self.heading = False

    def handle_data(self, data):
        if self.heading:
            self.headings[-1] += data


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.page = Page()
        self.page.feed((SITE / 'index.html').read_text())

    def test_the_story_reads_in_order_without_javascript(self):
        self.assertEqual(self.page.headings[:7], [
            'Your agents, run like a factory.',
            'The lead writes the brief.',
            'A builder builds it.',
            'The reviewer stops the line.',
            'The work goes back.',
            'Fixed, then checked again.',
            'The last lever is yours.',
        ])

    def test_every_link_inside_the_page_lands(self):
        inside = {a[1:] for a in self.page.anchors if a.startswith('#')}
        self.assertIn('install', inside)
        self.assertEqual(inside - self.page.ids, set())

    def test_the_page_uses_every_file_it_ships_and_no_other(self):
        named = {f for f in self.page.files if not f.startswith('#')}
        named |= set(re.findall(r'url\(([^)]+)\)', (SITE / 'styles.css').read_text()))
        shared = re.search(r'og:image" content="https://romiluz13.github.io/mifal/([^"]+)"', (SITE / 'index.html').read_text())
        named |= {'index.html', 'fonts/OFL.txt', shared[1]}
        self.assertEqual(named, {p.relative_to(SITE).as_posix() for p in SITE.rglob('*')
                                 if p.is_file() and p.name != '.DS_Store'})

    def test_the_copy_button_waits_for_the_script_that_makes_it_work(self):
        self.assertIn('hidden', self.page.tags['copy'])

    def test_the_font_s_licence_is_named_and_shipped_beside_it(self):
        self.assertIn('Rubik', (REPO / 'NOTICE').read_text())
        self.assertIn('The Rubik Project Authors', (SITE / 'fonts/OFL.txt').read_text())


if __name__ == '__main__':
    unittest.main()
