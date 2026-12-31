#!/usr/bin/env python3
"""Look at a page as a reader does: pictures at five sizes, and the faults a program can see.

Exit 0: nothing found. 1: text out of reach, no text at all, page errors or sideways overflow. 2: could not look.
It waits for fetch and XHR, not for an import() that is still out."""

import argparse
import contextlib
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time

# 320x256 stands for a 1280 wide screen at 400% zoom.
SIZES = ((1440, 900), (390, 844), (375, 553), (844, 390), (320, 256))
MODES = (("normal", "", "as it is", SIZES), ("reduced", "reduced-", "reduced motion", SIZES),
         # A blocked or missing file, while the scripts written into the page still run.
         ("noscriptfile", "noscriptfile-", "script files refused", SIZES[:2]),
         ("noscript", "noscript-", "scripts blocked", SIZES))
GONE = {"noscript": "gone without scripts", "noscriptfile": "gone without its script files"}
# From this length a text found inside another one is the same words split differently; shorter, it may be chance.
LONG = 20
# Gone without scripts, but part of a form or a button: only a script could have worked it.
MOVING = ("cut off in a row that an endless animation moves", "a slide of a carousel")
BY_SCRIPT = "made by a script: does the page still do its job without it?"
HELD = "hidden until a script runs"
IDLE = "a button that only a script can work, hidden until one runs"
FILLED = "a word a script fills into a line: is the line right without it?"
ALL_BY_SCRIPT = "scripts build every word of it: a choice for an app, a fault for a page the public must be able to read"
QUICK = ("A quick look only: 1440x900 and 390x844, as it is and with scripts blocked; no reduced motion, refused "
         "script files, other sizes, links, print or film. It is for use while building; acceptance needs the full one, "
         "without --quick.")
# The recorder falls behind on large screens; a page may drop its motion on small ones.
FILM_SIZES = ((1280, 800), (1280, 800), (800, 500), (800, 500))
CAP = 12
NOT_LOOKED_AT = ("Safari, a real phone, a screen reader.",
                 "Words inside images, canvas, SVG, frames or shadow trees.",
                 "What only a hover or a click shows. A layer that lets clicks through is not seen as covering words.")

# Milliseconds the page's words and height must hold still. The first look also watches for LEARN at least, to learn
# how late the page's scripts write; every later one waits at least that long.
STILL, LEARN = 500, 4000
# Seconds to wait at most, and after a page has once used all of them.
PATIENCE, IMPATIENCE = 8, 2
# How long an element must have gone on rewriting itself to be a ticker while the page is still being learned.
TICKING = 2000
# An endless list would be scrolled for ever.
MAX_STOPS = 150

# A page script, run before the page's own, that counts the requests still out.
BUSY = r"""(() => { let out = 0; window.__lookBusy = () => out; const back = () => out--;
const ask = window.fetch; window.fetch = function (...a) { out++; return ask.apply(this, a).finally(back); };
const send = XMLHttpRequest.prototype.send; XMLHttpRequest.prototype.send = function (...a) {
  out++; this.addEventListener('loadend', back, {once: true}); return send.apply(this, a); }; })()"""

# What the page says now, without the tickers: an element that goes on rewriting itself would be waited for for ever.
# With `mark` the words are kept, to be told later whether they are still the words that were photographed.
PULSE = r"""((mark, ticking) => {
let w = window.__pulse;
if (!w) {
  w = window.__pulse = {words: new Map(), looks: new Map(), kept: []};
  const wordy = n => n.nodeType === 3 ? n.data.trim() :
    n.nodeType === 1 && !n.matches('script,style,template,noscript') && n.textContent.trim();
  const note = (map, e) => { const c = map.get(e) || {count: 0, first: performance.now()};
    c.count++; c.last = performance.now(); map.set(e, c); };
  new MutationObserver(all => all.forEach(m => {
    if (m.type === 'attributes') note(w.looks, m.target);
    else if (m.type === 'characterData') note(w.words, m.target.parentElement);
    else if ([...m.addedNodes, ...m.removedNodes].some(wordy)) note(w.words, m.target);
  })).observe(document.documentElement, {subtree: true, childList: true, characterData: true,
    attributeFilter: ['class', 'style', 'hidden', 'open']});
}
const endless = c => c && c.count >= 3 && c.last - c.first >= ticking;
const ticker = e => endless(w.words.get(e));
const words = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
while (walk.nextNode()) { const e = walk.currentNode.parentElement;
  if (!e.closest('script,style,template')) words.push([e, walk.currentNode.data]); }
const still = list => list.filter(([e]) => !ticker(e)).map(one => one[1]).join('').replace(/\s+/g, '');
const moved = still(words) !== still(w.kept);
if (mark) w.kept = words;
// When the page last changed what it says or how it shows it: a reveal by a class alone changes no word.
const latest = Math.max(0, ...[...w.words.values(), ...w.looks.values()].filter(c => !endless(c)).map(c => c.last));
return {at: performance.now(), busy: window.__lookBusy ? window.__lookBusy() : 0, text: still(words),
        height: document.documentElement.scrollHeight, latest, moved};
})(MARK, TICKING)"""

# With scripts blocked a page's timers and frames never fire, so only settle() and film() may wait on them.
PAGE = r"""(selector => {
const doc = document.documentElement, texts = new Map(), overlaps = new Set();
// Words here are there because a script speaks them, so a page without scripts does not owe them.
const SPOKEN = 'output,[aria-live],[role=status],[role=timer],[role=log]';
// Below this a word cannot be read; a pale label above it can. Below UNSEEN a thing hides nothing under it.
const FAINT = .2, UNSEEN = .05;
// Nothing is this far before the start of a page by chance.
const FAR_OFF = -900;
const style = e => getComputedStyle(e);
const tidy = s => s.replace(/\s+/g, ' ').trim(), clean = s => tidy(s).slice(0, 80);
const end = () => Math.max(0, doc.scrollHeight - innerHeight);
let jumped = 0;
const go = y => { jumped = (y - scrollY) / innerHeight; scrollTo({top: y, behavior: 'instant'}); };
const alpha = e => { let a = 1; for (; e; e = e.parentElement) a *= +style(e).opacity; return a; };
const srOnly = e => { for (; e; e = e.parentElement) { const b = e.getBoundingClientRect();
  if (b.width <= 1 && b.height <= 1 && style(e).overflow !== 'visible') return true; } return false; };
const finish = () => document.getAnimations().forEach(a => { try {
  if (a.timeline === document.timeline && isFinite(a.effect.getComputedTiming().endTime)) a.finish(); } catch (e) {} });
const collect = () => { const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) { const n = walk.currentNode, e = n.parentElement;
    if (!texts.has(n) && n.data.trim() && !e.closest('svg,script,style,template') && !srOnly(e))
      texts.set(n, {n, e, seen: new Set(), want: 0, why: ''}); } };
// A colour of no alpha, and not black, which also ends in a nought.
const opaque = c => c !== 'transparent' && !/^rgba\(.*, 0\)$|\/ 0\)$/.test(c);
const drawn = s => opaque(s.backgroundColor) || s.backgroundImage !== 'none' || s.boxShadow !== 'none' ||
  s.backdropFilter !== 'none' || ['Top', 'Right', 'Bottom', 'Left'].some(side =>
    parseFloat(s[`border${side}Width`]) > 0 && opaque(s[`border${side}Color`]));
const inked = (n, x, y) => { const r = document.createRange(); r.selectNodeContents(n);
  return [...r.getClientRects()].some(b => x >= b.left && x <= b.right && y >= b.top && y <= b.bottom); };
const paints = (h, x, y) => !!h.ownerSVGElement ||
  h.matches('img,picture,video,canvas,svg,iframe,embed,object,input,textarea,select,progress,meter,hr') ||
  drawn(style(h)) || ['::before', '::after'].some(part => { const s = getComputedStyle(h, part);
    return !/^(none|normal)$/.test(s.content) && (s.content !== '""' || drawn(s)); }) ||
  [...h.childNodes].some(n => n.nodeType === 3 && n.data.trim() && inked(n, x, y));
const scrollers = e => { const out = []; for (; e && e !== doc && e !== document.body; e = e.parentElement)
  if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(style(e).overflowX) ||
      e.scrollHeight > e.clientHeight + 1 && /auto|scroll/.test(style(e).overflowY)) out.push(e); return out; };
const reach = t => {
  let e = t.e; while (style(e).display === 'contents' && e.parentElement) e = e.parentElement;
  if (t.want && t.seen.size >= t.want || !t.n.isConnected || !e.checkVisibility()) return;
  const range = document.createRange(); range.selectNodeContents(t.n);
  const rects = () => [...range.getClientRects()].filter(r => r.width > 1 && r.height > 1), points = rects().length * 3;
  // Words that are laid out at no size, as under scale(0), are as far out of reach as words at opacity 0.
  if (!points && !t.want && range.getClientRects().length && /[^\s\u200b-\u200d\u2060\ufeff]/.test(t.n.data) &&
      !srOnly(e)) { t.want = 1; t.why = 'invisible'; return; }
  t.want = Math.max(t.want, points);
  if (rects().some(r => r.bottom > 0 && r.top < innerHeight)) t.viewed = true;
  if (points && (style(e).visibility !== 'visible' || alpha(e) < FAINT)) { t.why = t.why || 'invisible'; return; }
  const boxes = scrollers(e).map(b => [b, b.scrollLeft, b.scrollTop]), was = e.style.pointerEvents;
  e.style.pointerEvents = 'auto';
  for (let p = 0; p < points; p++) {
    if (t.seen.has(p)) continue;
    // Chrome gives the outermost pixels of a word to its parent.
    const at = () => { const r = rects()[p / 3 | 0], inset = Math.min(3, r.width / 4);
      return [[r.left + inset, r.left + r.width / 2, r.right - inset][p % 3], r.top + r.height / 2]; };
    let [x, y] = at();
    for (const [box] of boxes) { const c = box.getBoundingClientRect();
      if (x < c.left || x > c.right) box.scrollLeft += x - c.left - c.width / 2;
      if (y < c.top || y > c.bottom) box.scrollTop += y - c.top - c.height / 2;
      [x, y] = at(); }
    let hit = document.elementFromPoint(x, y);
    // What cannot be seen, or paints nothing here, covers nothing: a radio at opacity 0, a link stretched over a card.
    const through = one => !e.contains(one) && !one.contains(e) && (alpha(one) < UNSEEN || !paints(one, x, y));
    if (hit && through(hit)) hit = document.elementsFromPoint(x, y).find(one => !through(one));
    if (hit && e.contains(hit)) t.seen.add(p);
    else if (hit && !hit.contains(e)) t.why = 'covered by ' + hit.tagName.toLowerCase() +
      (hit.classList[0] ? '.' + hit.classList[0] : '');
    else t.why = t.why || 'cut off or off the screen';
  }
  e.style.pointerEvents = was; boxes.forEach(([b, left, top]) => b.scrollTo(left, top));
};
const solid = (e, a, b) => { for (; e && !(e.contains(a) && e.contains(b)); e = e.parentElement) {
  const c = style(e).backgroundColor; if (c !== 'rgba(0, 0, 0, 0)' && !/[,/] 0?\.\d+\)$/.test(c)) return true; }
  return false; };
const heads = () => {
  const up = [...document.querySelectorAll('h1,h2')]
    .filter(h => h.checkVisibility() && style(h).visibility === 'visible' && alpha(h) > .08)
    .map(h => { const r = document.createRange(); r.selectNodeContents(h); return [h, [...r.getClientRects()]]; });
  up.forEach(([a, first], i) => up.slice(i + 1).forEach(([b, second]) => {
    if (!a.contains(b) && !b.contains(a)) first.forEach(r => second.forEach(s => {
      const left = Math.max(r.left, s.left, 0), right = Math.min(r.right, s.right, innerWidth);
      const top = Math.max(r.top, s.top, 0), bottom = Math.min(r.bottom, s.bottom, innerHeight);
      if (right - left > 4 && bottom - top > 4 &&
          !solid(document.elementFromPoint((left + right) / 2, (top + bottom) / 2), a, b))
        overlaps.add(JSON.stringify([clean(a.textContent), clean(b.textContent)]));
    }));
  }));
};
const check = () => { heads(); finish(); collect(); texts.forEach(reach); heads(); return texts.size; };
const bare = s => s.replace(/\s+/g, '');
const BUTTON = 'button,[role=button]';
const block = e => { while (e.parentElement && !e.matches(BUTTON) && /^(inline|contents)/.test(style(e).display))
  e = e.parentElement; return e; };
// Every word the page was seen to say, each with all the words of its paragraph: a script may split either one.
const said = kept => { const whole = new Map();
  kept.sort((a, b) => a.n.compareDocumentPosition(b.n) & 4 ? -1 : 1)
    .forEach(t => whole.set(block(t.e), (whole.get(block(t.e)) || '') + t.n.data));
  return kept.map(t => ({text: tidy(t.n.data), block: bare(whole.get(block(t.e))), spoken: !!t.e.closest(SPOKEN),
                         control: control(t.e), idle: !!t.e.closest('button[type=button]')})); };
// A button, a choice or a label; or a hint inside a fieldset or beside a field. A heading never is, nor a paragraph
// that a form merely wraps.
const control = e => !e.closest('h1,h2,h3,h4,h5,h6') &&
  (!!e.closest('label,legend,fieldset,option,' + BUTTON) || !!block(e).closest('form') &&
   [...block(e).parentElement.children].some(c => c.matches('input,select,textarea,label,fieldset,' + BUTTON)));
// Every word the page holds, shown or not.
const held = () => { const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), all = [];
  while (walk.nextNode()) { const n = walk.currentNode, e = n.parentElement;
    if (n.data.trim() && !e.closest('script,style,template,noscript')) all.push({n, e}); }
  return said(all); };
const up = e => { const out = []; for (; e; e = e.parentElement) out.push(e); return out; };
const controlled = () => new Set([...document.querySelectorAll('[aria-expanded=false][aria-controls]')]
  .flatMap(c => c.getAttribute('aria-controls').split(/\s+/)).map(id => document.getElementById(id)));
const moves = e => e.getAnimations().some(a => a.playState === 'running' &&
  a.effect.getComputedTiming().iterations === Infinity &&
  a.effect.getKeyframes().some(k => ['transform', 'translate', 'left', 'marginLeft', 'top'].some(p => p in k)));
// A row is something wider or taller than the box that cuts it: a picture that only bobs in place is not one.
const inRow = e => up(e).some(m => moves(m) && up(m.parentElement).some(c => c !== document.body && c !== doc &&
  /hidden|clip/.test(style(c).overflow) && (m.scrollWidth > c.clientWidth + 1 || m.scrollHeight > c.clientHeight + 1)));
// Hidden from screen readers while the same words are spoken beside it: the copy a reader is meant to see, as an
// animation that splits a headline leaves it, and no closed panel.
const copy = (e, words) => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
    if (bare(p.getAttribute('aria-label') || '').includes(words)) return true;
  return [...e.parentElement.children].some(s => s !== e && srOnly(s) && bare(s.textContent).includes(words)); };
// Words that are out of reach on purpose.
const apart = (t, shut) => {
  const chain = up(t.e), words = bare(t.n.data);
  const closed = a => shut.has(a) || a.matches('[inert]') || a.matches('[aria-hidden=true]') && !copy(a, words);
  const opens = 'hidden until something opens it';
  if (chain.some(a => a.matches('[role=tooltip]'))) return 'a tooltip';
  if (chain.some(a => a.matches('[role=tabpanel][id]') &&
      document.querySelector(`[role=tab][aria-selected=false][aria-controls~="${CSS.escape(a.id)}"]`)))
    return 'in a tab that is not selected';
  if (chain.some(a => a.matches('[aria-roledescription=slide]')) &&
      chain.some(a => a.matches('[aria-roledescription=carousel]'))) return 'a slide of a carousel';
  if (t.why !== 'invisible' && chain.some(a => style(a).textOverflow === 'ellipsis' && a.scrollWidth > a.clientWidth))
    return 'cut short with an ellipsis';
  const range = document.createRange(); range.selectNodeContents(t.n);
  const box = range.getBoundingClientRect();
  if (box.right + scrollX < FAR_OFF || box.bottom + scrollY < FAR_OFF) return 'moved off the page, for screen readers';
  if (t.why === 'cut off or off the screen' && inRow(t.e)) return 'cut off in a row that an endless animation moves';
  // A folded panel reads as cut off, or as covered by whatever follows it.
  if (chain.some(closed)) return opens;
  if (t.why === 'invisible') {
    if (chain.some(a => a.matches('[popover],[role=menu],[role=dialog],dialog'))) return opens;
    const by = [...chain].reverse().find(a => style(a).visibility !== 'visible' || +style(a).opacity < FAINT) || t.e;
    // A nav shelters what is hidden inside it, and itself only when laid over the page: one that is part of a
    // header and was never revealed is not a menu.
    if (chain.some(a => a.matches('nav') && a.contains(by) &&
                        (a !== by || /absolute|fixed/.test(style(a).position)))) return opens;
  }
};
// Shadow trees are not read, but words in them are not nothing.
const anyWords = root => { const walk = document.createTreeWalker(root);
  while (walk.nextNode()) { const n = walk.currentNode;
    if (n.shadowRoot && anyWords(n.shadowRoot)) return true;
    if (n.nodeType !== 3 || !n.data.trim()) continue;
    const e = n.parentElement || n.getRootNode().host;
    if (!e.closest('script,style,template') && !srOnly(e) &&
        e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return true; }
  return false; };
const report = () => {
  // A line written while the page was scrolled elsewhere, or under the last stop, was never in front of anyone.
  texts.forEach(t => { if (!t.viewed && t.n.isConnected && t.seen.size < t.want) {
    go(scrollY + t.e.getBoundingClientRect().top - innerHeight / 2); reach(t); } });
  go(0); finish();
  texts.forEach(t => { const link = t.e.closest('a[href^="#"]');
    if (link && t.seen.size < t.want) { link.focus({preventScroll: true}); finish(); reach(t); link.blur(); } });
  const all = t => t.seen.size >= t.want;
  const shown = [...texts.values()].filter(t => t.want && t.n.isConnected);
  const clipped = [doc, document.body].some(e => /hidden|clip/.test(style(e).overflowX));
  const lost = [], aside = [], shut = controlled();
  shown.filter(t => !all(t)).forEach(t => { const on = apart(t, shut);
    (on ? aside : lost).push({text: clean(t.n.data), why: on || t.why}); });
  return {lost, apart: aside, words: lost.length > 0 || anyWords(document.body),
          seen: said(shown.filter(all)), held: held(),
          overlaps: [...overlaps].map(JSON.parse), overflow: clipped ? 0 : doc.scrollWidth - doc.clientWidth};
};
// A script may ease its way to where the scroll stopped, changing nothing in the document for a while. So a jump back
// up and a whole screen get a minimum wait; a short step on the way down does not, as the next one sees what was late.
const settle = () => new Promise(done => {
  let quiet = 0, frames = 0, changed = false;
  const least = performance.now() + (jumped < 0 ? 800 : jumped > .6 ? 250 : 0);
  const watch = new MutationObserver(() => { changed = true; });
  watch.observe(doc, {subtree: true, childList: true, attributes: true, characterData: true});
  const tick = () => { quiet = changed ? 0 : quiet + 1; changed = false;
    if ((quiet < 2 || performance.now() < least) && ++frames < 90) requestAnimationFrame(tick);
    else { watch.disconnect(); done(); } };
  requestAnimationFrame(tick);
});
const film = async to => {
  const move = async (y, frames) => { const from = scrollY;
    for (let i = 1; i <= frames; i++) { go(from + (y - from) * i / frames); await new Promise(requestAnimationFrame); heads(); } };
  await move(to, Math.max(6, Math.round(Math.abs(to - scrollY) / 24)));
  for (let k = 0; k < 3; k++) { await move(to - innerHeight / 5, 5); await move(to, 5); }
};
const links = () => [...document.querySelectorAll('a[href^="#"]')];
const step = () => Math.max(100, innerHeight / 2);
const stopsFrom = from => { const out = []; for (let y = from; y < end(); y += step()) out.push(y);
  out.push(end()); return out; };
window.__look = {go, check, report, finish, settle, film,
  more: last => ({more: end() > last + 8 ? stopsFrom(last + step()) : []}),
  jump: id => links().find(a => a.getAttribute('href') === '#' + id).click()};
const picked = selector ? [...document.querySelectorAll(selector)] : [], ys = [];
picked.forEach(e => { const r = e.getBoundingClientRect();
  ys.push(Math.min(end(), Math.max(0, r.top + scrollY - Math.max(0, (innerHeight - r.height) / 2)))); });
if (!picked.length) { for (let y = 0; y < end() - 8; y += innerHeight) ys.push(y); ys.push(end()); }
return {status: performance.getEntriesByType('navigation')[0].responseStatus || 0, matched: picked.length,
        stops: stopsFrom(0), ys: ys.map(Math.round),
        links: [...new Set(links().map(a => a.getAttribute('href').slice(1)))].filter(id => document.getElementById(id))};
})(SELECTOR)"""


# Where Chrome is, and a socket folder short enough for the person's machine.
KEPT = ("AGENT_BROWSER_EXECUTABLE_PATH", "AGENT_BROWSER_SOCKET_DIR")


# What agent-browser says when the browser or its page went away under a command. A busy computer does that, and so does
# a page that crashes, hangs or leaves by itself: only a second look can tell them apart.
LOST = re.compile(r"__look is not defined|Resource temporarily unavailable|no response came back|ERR_SOCKET_NOT_CONNECTED|"
                  r"Target crashed|Target closed|CDP (response channel|connection) closed|CDP WebSocket connect failed|"
                  r"stopped responding", re.I)


class CannotLook(Exception):
    pass


class LostBrowser(CannotLook):
    pass


class Browser:
    """One private agent-browser session that reads none of the person's browser settings."""

    def __init__(self, work):
        self.work = work
        (work / "config.json").write_text("{}")
        (work / "busy.js").write_text(BUSY)
        # A throwaway profile that blocks JavaScript: Chrome's scripts-off switch hangs every screenshot.
        (work / "noscript/Default").mkdir(parents=True)
        (work / "noscript/Default/Preferences").write_text(
            '{"profile": {"default_content_setting_values": {"javascript": 2}}}')
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("AGENT_BROWSER_") or k in KEPT}
        # The version check would open a page of Google's.
        self.env.update(AGENT_BROWSER_NO_VERSION_CHECK="1", AGENT_BROWSER_NO_WEBMCP="1",
                        AGENT_BROWSER_IDLE_TIMEOUT_MS="600000", AGENT_BROWSER_INIT_SCRIPTS=str(work / "busy.js"))
        self.base = ["agent-browser", "--session", "mifal-look-" + secrets.token_hex(4),
                     "--config", str(work / "config.json"), "--json"]
        self.noscript = ["--profile", str(work / "noscript")]
        self.launch, self.started = [], False
        # agent-browser closes an idle browser, but not while a command still runs, as when this run is killed in the
        # middle of one. This shell outlives the run: when its input ends without a word, it cleans up.
        self.watcher = subprocess.Popen(
            ["/bin/sh", "-c", 'read -r word || { "$@" close; /bin/rm -rf "$0"; }', str(work), *self.base],
            env=self.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)

    def run(self, *args, stdin=None):
        launch, self.launch = self.launch, []
        started, self.started = self.started, False  # after a command that failed, a new Chrome is no surprise
        try:
            done = subprocess.run(self.base + launch + list(args), input=stdin, capture_output=True, text=True,
                                  env=self.env, timeout=180)
            out = json.loads(done.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            raise CannotLook(f"agent-browser {args[0]}: {e}")
        for one in out if isinstance(out, list) else [out]:
            if not one["success"]:
                kind = LostBrowser if LOST.search(one["error"]) else CannotLook
                raise kind(f"agent-browser {args[0]}: {one['error']}")
            # When Chrome has died between two commands, agent-browser starts a new one with an empty page, and this is
            # all it says. In a batch each answer is under another name.
            said = one.get("result") if isinstance(out, list) else one["data"]
            if started and isinstance(said, dict) and (said.get("lifecycle") or {}).get("launched"):
                raise LostBrowser(f"agent-browser {args[0]}: Chrome was gone, and a new one was started")
        self.started = True
        return None if isinstance(out, list) else out["data"]

    def js(self, script):
        return self.run("eval", "--stdin", stdin=script)["result"]

    def batch(self, commands):
        for start in range(0, len(commands), 60):
            self.run("batch", stdin=json.dumps(commands[start:start + 60]))

    def close(self):
        try:
            self.run("close")
            self.started = False
            return True
        except Exception as e:
            print(f"look.py: the browser session did not close: {one_line(e)}", file=sys.stderr)
            return False

    def done(self):
        """Close for good. A browser that does not close is left to the shell, with the work folder it needs."""
        if self.close():
            self.watcher.communicate(b"closed\n")
            shutil.rmtree(self.work, ignore_errors=True)
        else:
            self.watcher.stdin.close()


def one_line(e):
    said = " ".join(str(e).split())
    return said if isinstance(e, CannotLook) else f"{type(e).__name__}: {said}"


def discard(out, made):
    """Take back what a run that could not look wrote. --out was empty, so nothing under these names was there."""
    for path in (out / "stills", out / "film"):
        shutil.rmtree(path, ignore_errors=True)
    for path in (out / "SUMMARY.md", out / "look.json", out / "print.pdf", *out.glob("jump-*.png")):
        with contextlib.suppress(OSError):
            path.unlink()
    for folder in made:
        with contextlib.suppress(OSError):
            folder.rmdir()


def settled(mode):
    return ["wait", "60"] if mode == "noscript" else ["eval", "__look.settle()"]


def thin(items):
    """At most CAP of them, evenly spread, first and last included."""
    return items if len(items) <= CAP else [items[round(i * (len(items) - 1) / (CAP - 1))] for i in range(CAP)]


def among(words):
    """A test for whether a word seen elsewhere is one of these, whole or as its paragraph says it."""
    bare = lambda text: "".join(text.split())
    whole = {bare(one["text"]) for one in words} | {one["block"] for one in words}
    joined = " ".join(one["text"] for one in words)
    return lambda one: (bare(one["text"]) in whole or one["block"] in whole or
                        len(one["text"]) >= LONG and one["text"] in joined)


def gone(before, now, held, listed, broken, why):
    """The words seen with scripts that are not seen now: those lost, and those only a script could have shown."""
    there, holds = among(now), among(held)
    # What a live region says comes and goes, unless the page itself holds the words.
    missing = [one for one in before if not (one["text"][:80] in listed or there(one) or
                                             one["spoken"] and not holds(one))]
    # Words the page holds were written to be read: a script that has to uncover them is a fault, whatever they are.
    held_back = [one for one in missing if holds(one)]
    # A button of type button does nothing by itself, so a page is right to keep it back until its script runs.
    idle = [one for one in held_back if one["idle"]]
    hidden = [one for one in held_back if not one["idle"]]
    made = [one for one in missing if not holds(one)]
    lost = [{"text": one["text"][:80], "why": HELD} for one in hidden]
    waiting = [{"text": one["text"][:80], "why": IDLE} for one in idle]
    # Words that are there and out of reach are `broken`: such a page is not one that scripts build.
    if made and not hidden and not broken and len(made) == sum(not one["spoken"] for one in before) - len(idle):
        return lost, waiting + [{"text": "The whole page", "why": ALL_BY_SCRIPT}]
    # One word or number missing from a line that is otherwise there: a year, a name that rotates.
    around = {one["block"] for one in before if there(one)}
    filled = [one for one in made if len(one["text"].split()) == 1 and one["block"] in around]
    made = [one for one in made if one not in filled]
    return (lost + [{"text": one["text"][:80], "why": why} for one in made if not one["control"]],
            waiting + [{"text": one["text"][:80], "why": BY_SCRIPT} for one in made if one["control"]] +
            [{"text": one["text"][:80], "why": FILLED} for one in filled])


class Look:
    def __init__(self, browser, url, out, step):
        self.ab, self.url, self.out, self.step = browser, url, out, step
        self.found = {"unreachable": [], "empty": [], "overlaps": [], "overflow": [], "errors": []}
        self.apart, self.pictures, self.notes, self.seen = [], [], [], {}
        self.learned, self.patience, self.scripts = None, PATIENCE, True
        self.restless = False

    def pulse(self, mark=False):
        ticking = TICKING if self.learned is None else 0
        return self.ab.js(PULSE.replace("MARK", json.dumps(mark)).replace("TICKING", str(ticking)))

    def settle(self):
        """Wait until no request is out and the page's words and height have held still."""
        learning, start = self.learned is None, time.monotonic()
        held, since = None, 0
        # With scripts blocked nothing they would write late is coming.
        least = LEARN if learning else self.learned if self.scripts else 0
        while True:
            now = self.pulse()
            if (now["text"], now["height"]) != held:
                held, since = (now["text"], now["height"]), now["at"]
            if not now["busy"] and now["at"] - since >= STILL and now["at"] >= least:
                break
            if time.monotonic() - start >= self.patience:
                self.restless = True
                if self.patience == PATIENCE:
                    self.notes.append(f"The page's words or requests had not settled after {PATIENCE} s: it was looked "
                                      f"at as it was, and later loads were given {IMPATIENCE} s at most.")
                    self.patience, now = IMPATIENCE, dict(now, latest=0)
                break
            time.sleep(0.1)
        if learning:
            self.learned = now["latest"] + STILL if now["latest"] else 0

    def load(self):
        self.ab.run("errors", "--clear")
        self.ab.run("open", self.url)
        self.settle()
        return self.read()

    def read(self):
        page = self.ab.js(PAGE.replace("SELECTOR", json.dumps(self.step or "")))
        if page["status"] >= 400:
            raise CannotLook(f"the page answered {page['status']}")
        return page

    def picture(self, name, shows):
        self.pictures.append({"file": name, "shows": shows})
        return str(self.out / name)

    def check(self, page, mode, size, shown):
        pause, stops, checked, endless = settled(mode), page["stops"], 0, False
        while stops:
            self.ab.batch([command for y in stops for command in
                           (["eval", f"__look.go({y})"], pause, ["eval", "__look.check()"])]
                          # Nothing comes after the last stop to see what was late there.
                          + [["wait", "400"], ["eval", "__look.check()"]])
            checked, last = checked + len(stops), stops[-1]
            stops = self.ab.js(f"__look.more({last})")["more"]
            if stops and checked >= MAX_STOPS:
                self.notes.append(f"The page kept growing at {size}, {shown}: it was checked down to {last} px.")
                stops, endless = [], True
        return self.ab.js("__look.report()"), endless

    def size(self, page, mode, prefix, size, shown):
        """Photograph and check one size, once more when the words changed in the meantime."""
        for again in (False, True):
            self.pulse(mark=True)
            # Pictures first: the check scrolls everywhere, and a page that reveals its words once stays revealed.
            self.stills(page, mode, prefix, size, shown)
            got, endless = self.check(page, mode, size, shown)
            # A list without an end has new words however often it is looked at.
            if endless or not self.pulse()["moved"]:
                break
            if again:
                self.notes.append(f"The page's words kept changing at {size}, {shown}: its pictures may not show "
                                  "what was checked.")
            else:
                say(f"again {size}, its words changed")
                self.pictures = [p for p in self.pictures if not p["file"].startswith(f"stills/{prefix}{size}-")]
                for old in (self.out / "stills").glob(f"{prefix}{size}-*.png"):
                    old.unlink()
                self.settle()
                page = self.read()
        self.record(got, mode, size)

    def record(self, got, mode, size):
        where = {"mode": mode, "size": size}
        lost = got["lost"]
        if mode == "normal":
            self.seen[size] = got["seen"]
            if not got["words"]:
                self.found["empty"].append(where)
        elif mode in GONE:
            seen = {one["text"][:80] for one in self.seen.get(size, [])}
            lost = [dict(one, why=HELD) if one["why"] == "invisible" and one["text"] in seen else one for one in lost]
            # No sign that words are out of sight on purpose excuses words that scripts had to bring into it, except
            # where what moves by itself has them in sight at one moment and out of it at the next.
            held_back = [one for one in got["apart"] if one["text"] in seen and one["why"] not in MOVING]
            lost += [dict(one, why=HELD) for one in held_back]
            got["apart"] = [one for one in got["apart"] if one not in held_back]
            listed = {t["text"] for t in lost + got["apart"]}
            missing, controls = gone(self.seen.get(size, []), got["seen"], got["held"], listed,
                                     {t["text"] for t in lost}, GONE[mode])
            lost = lost + missing
            self.apart += [dict(where, **one) for one in controls]
        self.apart += [dict(where, **one) for one in got["apart"]]
        self.found["unreachable"] += [dict(where, **one) for one in lost]
        self.found["overlaps"] += [dict(where, a=a, b=b) for a, b in got["overlaps"]]
        if got["overflow"] > 1:
            self.found["overflow"].append(dict(where, px=got["overflow"]))
        if mode != "noscriptfile":  # refusing a page's files is itself what makes errors there
            self.found["errors"] += [dict(where, text=e["text"]) for e in self.ab.run("errors")["errors"]]

    def stills(self, page, mode, prefix, size, shown):
        if self.step and not page["matched"]:
            self.notes.append(f"--step matched nothing at {size}, {shown}: one picture per screen height instead.")
        if len(page["ys"]) > CAP:
            self.notes.append(f"Only {CAP} of {len(page['ys'])} moments were photographed at {size}, {shown}.")
        commands = []
        for number, y in enumerate(thin(page["ys"]), 1):
            path = self.picture(f"stills/{prefix}{size}-{number:02}.png", f"{size}, {shown}, scrolled to {y} px")
            commands += [["eval", f"__look.go({y})"], settled(mode), ["eval", "__look.finish()"], ["screenshot", path]]
        self.ab.batch(commands)

    def jumps(self, links):
        if len(links) > CAP:
            self.notes.append(f"Only {CAP} of {len(links)} links inside the page were followed.")
        taken = set()
        for target in links[:CAP]:
            self.load()
            name = base = re.sub(r'[^A-Za-z0-9_-]+', '-', target)[:60]
            number = 1
            while name.lower() in taken:  # a Mac's disk takes A and a for one name
                number += 1
                name = f"{base}-{number}"
            taken.add(name.lower())
            path = self.picture(f"jump-{name}.png", f"1440x900, after the link to #{target}")
            self.ab.batch([["eval", f"__look.jump({json.dumps(target)})"], ["wait", "1000"],
                           ["eval", "__look.finish()"], ["screenshot", path]])

    def paper(self):
        self.load()
        self.ab.run("pdf", self.picture("print.pdf", "the page on paper"))

    def film(self):
        if not shutil.which("ffmpeg"):
            return "not filmed: no film and no sheet, because ffmpeg is not on PATH"
        film, sheet = self.out / "film/film.mp4", self.out / "film/sheet.png"
        film.parent.mkdir(exist_ok=True)
        failures = []
        for width, height in FILM_SIZES:
            recording = False
            try:
                self.ab.run("set", "viewport", str(width), str(height))
                page = self.load()
                self.ab.run("record", "start", str(film), "--fps", "60")
                recording = True
                for y in thin(page["ys"]):
                    self.ab.js(f"__look.film({y})")
                recording = False
                frames = self.ab.run("record", "stop")["frames"]
                if not film.is_file() or not film.stat().st_size:
                    raise CannotLook("the recorder wrote no film")
                break
            except Exception as e:
                failures.append(one_line(e))
                if recording:
                    try:
                        self.ab.run("record", "stop")
                    except Exception as also:
                        failures.append(one_line(also))
                if film.exists():
                    film.unlink()
        else:
            return "FILM FAILED, twice at each of 1280x800 and 800x500: " + "; ".join(failures)
        size, said = f"{width}x{height}", "filmed"
        if (width, height) != FILM_SIZES[0]:
            said = (f"FILMED SMALL, at {size}: the recorder failed twice at 1280x800 ({failures[-1]}). "
                    "A page that stands still at this size shows none of its motion here.")
        self.found["overlaps"] += [{"mode": "film", "size": size, "a": a, "b": b}
                                   for a, b in self.ab.js("__look.report()")["overlaps"]]
        self.picture("film/film.mp4", f"{size}, down the page at 60 frames a second, with quick reversals")
        every = max(1, -(-frames // 30))
        try:
            made = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf",
                                   f"select=not(mod(n\\,{every})),scale=320:-1,tile=5x6", "-frames:v", "1",
                                   str(sheet)], capture_output=True, text=True, timeout=180)
            if made.returncode or not sheet.is_file():
                return f"{said}, but ffmpeg made no sheet: {' '.join(made.stderr.split())}"
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"{said}, but ffmpeg made no sheet: {one_line(e)}"
        self.picture("film/sheet.png", "frames of the film, left to right and then down")
        return said


def say(stage):
    print(f"looking: {stage}", flush=True)


def look(run, film, quick):
    (run.out / "stills").mkdir()
    filmed, film = "not filmed: --quick" if quick else "not filmed: --no-film", film and not quick
    for mode, prefix, shown, sizes in MODES:
        if quick:
            if mode not in ("normal", "noscript"):
                continue
            sizes = sizes[:2]
        if mode == "reduced":
            run.ab.run("set", "media", "reduced-motion")
        if mode == "noscriptfile":
            run.ab.close()  # a fresh browser, so that no script comes from its cache
            run.ab.run("network", "route", "*", "--abort", "--resource-type", "script")
        if mode == "noscript":
            run.ab.close()
            run.ab.launch, run.scripts = run.ab.noscript, False
        for width, height in sizes:
            size = f"{width}x{height}"
            run.ab.run("set", "viewport", str(width), str(height))
            say(f"{mode} {size}")
            page = run.load()
            run.size(page, mode, prefix, size, shown)
            if mode == "normal" and (width, height) == SIZES[0] and not quick:
                say("links")
                run.jumps(page["links"])
                say("print")
                run.paper()
        if mode == "normal" and film:
            say("film")
            filmed = run.film()
    return filmed


def grouped(entries, label):
    """One line for each fault, with every mode and size it was found at."""
    places = {}
    for entry in entries:
        places.setdefault(label(entry), {})[f"{entry['mode']} {entry['size']}"] = None
    return [f"- {what}: {', '.join(where)}" for what, where in places.items()]


def unreached(fault):
    hint = "; if it opens on hover or click, check it by hand" if fault["why"] == "invisible" else ""
    return f'"{fault["text"]}" ({fault["why"]}{hint})'


def write(run, filmed, quick):
    today = datetime.date.today().isoformat()
    notes = list(dict.fromkeys(run.notes))  # a size that was looked at twice says its note once
    sections = (("Text no reader can reach", "unreachable", unreached),
                ("Nothing to read", "empty", lambda f: "the page shows no text"),
                ("Headlines over each other (reported, not a failure)", "overlaps",
                 lambda f: f'"{f["a"]}" and "{f["b"]}"'),
                ("Sideways overflow", "overflow", lambda f: f"{f['px']} px"),
                ("Page errors", "errors", lambda f: " ".join(f["text"].split())))
    lines = [f"# A look at {run.url}", "", f"Date: {today}. 320x256 stands for 1280 wide at 400% zoom.", "",
             *([QUICK, ""] if quick else []), "## Found", ""]
    for title, key, label in sections:
        if run.found[key]:
            lines += [f"### {title}", "", *grouped(run.found[key], label), ""]
    if not any(run.found.values()):
        lines += ["Nothing.", ""]
    if run.apart:
        lines += ["## Listed apart, no failure", "", *grouped(run.apart, unreached), ""]
    lines += ["## Film", "", filmed, "", "## Pictures", "",
              *[f"- {p['file']}: {p['shows']}" for p in run.pictures], "",
              "## Not looked at", "", *[f"- {line}" for line in (*NOT_LOOKED_AT, *notes)]]
    (run.out / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {"url": run.url, "date": today, "quick": quick, "findings": run.found, "apart": run.apart, "film": filmed,
              "pictures": run.pictures, "notes": notes}
    (run.out / "look.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


def once(args, out, lost):
    """One whole look in a browser of its own: (the look, what became of the film)."""
    made = [one for one in (out, *out.parents) if not one.exists()]
    work, browser, looked = None, None, False
    try:
        out.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix="mifal-look-"))
        browser = Browser(work)
        run = Look(browser, args.url, out, args.step)
        if lost:
            run.notes.append(f"The browser was lost once ({lost}); all of this is from a second, fresh one.")
        filmed = look(run, not args.no_film, args.quick)
        write(run, filmed, args.quick)
        looked = True
        return run, filmed
    finally:
        if browser:
            browser.done()
        elif work:
            shutil.rmtree(work, ignore_errors=True)
        if not looked:
            discard(out, made)


def main():
    parser = argparse.ArgumentParser(prog="look.py", description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("url")
    parser.add_argument("--out", required=True, metavar="FOLDER", help="a new or empty folder")
    parser.add_argument("--step", metavar="SELECTOR", help="the elements whose moments to photograph")
    parser.add_argument("--no-film", action="store_true")
    parser.add_argument("--quick", action="store_true", help="two sizes, for use while building; not for acceptance")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(2))
    lost = None
    try:
        out = Path(args.out).resolve()
        if out.exists() and (not out.is_dir() or any(out.iterdir())):
            parser.error(f"--out must be a new or empty folder; {out} is not empty or not a folder")
        if not shutil.which("agent-browser"):
            raise CannotLook("agent-browser is not on PATH")
        try:
            run, filmed = once(args, out, lost)
        except LostBrowser as e:
            lost = one_line(e)
            print(f"look.py: the browser was lost ({lost}); starting again in a fresh one", file=sys.stderr)
            run, filmed = once(args, out, lost)
    except Exception as e:
        again = ("the browser was lost twice; the computer may be too busy, or the page may crash, hang or leave by "
                 "itself: ") if lost and isinstance(e, LostBrowser) else ""
        print(f"look.py: could not look: {again}{one_line(e)}", file=sys.stderr)
        return 2
    print(", ".join(f"{len(found)} {name}" for name, found in run.found.items()) +
          f", {len(run.apart)} listed apart (counted per mode and size)")
    print(filmed)
    print(f"Summary: {out / 'SUMMARY.md'}")
    if args.quick:
        print(QUICK)
    if run.restless:
        print("The page never held still, so it was looked at as it was: see SUMMARY.md before trusting this.")
    return 1 if any(run.found[key] for key in ("unreachable", "empty", "overflow", "errors")) else 0


if __name__ == "__main__":
    sys.exit(main())
