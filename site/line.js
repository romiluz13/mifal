// The drawing is in index.html. This file moves it: every frame is a function of one number, how far
// the reader has scrolled through the scene, so scrolling back rewinds the story exactly.
// Drawing units: the floor is y 0 and up is negative.
const LEAD = 250, BUILD = 960, CHECK = 1600, GATE = 1790, END = 2150, RAIL = -500, BELT = -172, TOP = -540;
const YELLOW = '#ffd43b', MINT = '#8fd9b4', RED = '#ff8f78', PAPER = [255, 248, 230], CORAL = [250, 124, 99];

const STOP = .418; // where the gate lands: the lamp, the price and the reviewer change with it

const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const ease = t => (t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const span = (p, a, b) => ease(clamp((p - a) / (b - a)));
function track(p, keys) {
  const next = keys.findIndex(([at]) => p <= at);
  if (next === 0) return keys[0][1];
  if (next < 0) return keys[keys.length - 1][1];
  const [a, from] = keys[next - 1], [b, to] = keys[next];
  return mix(from, to, span(p, a, b));
}

const at = (el, x, y, more = '') => el.setAttribute('transform', `translate(${x} ${y}) ${more}`);
const see = (el, amount) => el.setAttribute('opacity', amount);
const paint = (el, colour) => el.setAttribute('fill', colour);

// Two bones from shoulder to hand; the elbow falls where their lengths put it.
function reach({bones, elbow, hand}, sx, sy, hx, hy, bend) {
  const bone = 78;
  let dx = hx - sx, dy = hy - sy, far = Math.hypot(dx, dy) || 1;
  const fit = Math.min(1, bone * 1.98 / far);
  dx *= fit; dy *= fit; far *= fit;
  const out = Math.sqrt(bone * bone - far * far / 4) * bend;
  const ex = sx + dx / 2 - dy / far * out, ey = sy + dy / 2 + dx / far * out, x = sx + dx, y = sy + dy;
  bones.forEach(b => b.setAttribute('d', `M${sx} ${sy} L${ex} ${ey} L${x} ${y}`));
  at(elbow, ex, ey);
  at(hand, x, y, `rotate(${Math.atan2(y - ey, x - ex) * 180 / Math.PI})`);
}
function look(robot, dx, dy) {
  const far = Math.hypot(dx, dy) || 1, k = Math.min(1, far / 160) * 9;
  robot.pupils.forEach(pupil => at(pupil, dx / far * k, dy / far * k));
}

function line(scene, moved) {
  const page = document.documentElement;
  const $ = s => scene.querySelector(s), $$ = s => [...scene.querySelectorAll(s)];
  const stage = $('.stage'), view = $('.view'), svg = $('svg'), hero = $('.hero-copy'), lede = $('.lede'), copies = $$('.copy');
  const steps = copies.map(el => ({el, from: Number(el.dataset.from || 0), hold: Number(el.dataset.hold || 0)}));
  const arm = el => ({bones: [...el.querySelectorAll('.ink, .skin')], elbow: el.querySelector('.elbow'), hand: el.querySelector('.hand')});
  const [lead, builder, reviewer] = ['.lead-robot', '.builder-robot', '.reviewer-robot'].map(s => ({
    head: $(`${s} .head`), pupils: $$(`${s} .pupil`), near: arm($(`${s} .near`)), far: arm($(`${s} .far`))}));
  const [work, ticks, one, two, tag, tagFace, price, gate, lamp, brief, finding, secondBrief, print] =
    ['#work', '#ticks', '#part-one', '#part-two', '#price-tag', '#price-tag rect', '#price', '#gate', '#lamp', '#brief', '#finding', '#second-brief', '.print'].map($);
  const rollers = $$('.roll'), eyes = $$('.blink');
  const served = svg.getAttribute('viewBox');
  let frame, live = false, shown = null, last = 0, asked = 0, now = -1;

  // Where the words end decides how large the drawing may be, so the two never overlap.
  function measure() {
    const layout = getComputedStyle(stage).getPropertyValue('--layout').trim();
    const W = svg.clientWidth, full = svg.clientHeight, H = view.clientHeight;
    const below = Math.max(...copies.slice(1).map(c => c.offsetTop + c.offsetHeight));
    const heroRight = hero.offsetLeft + lede.offsetWidth, heroBelow = hero.offsetTop + hero.offsetHeight;
    const floor = H * (layout === 'stack' ? .86 : .9), room = top => (floor - top) / -TOP;
    let small, large, largeFloor = floor, heroAt = W / 2;
    if (layout === 'side') {
      small = Math.min(H * .00098, room(below + 6));
      large = Math.min(H * .00152, room(64), (W - heroRight) / 510);
      heroAt = (heroRight + W) / 2 + 50 * large; // the cabinet at the lead's side makes the pair lean left
    } else if (layout === 'stack') {
      small = Math.min(H * .00088, room(below + 6));
      large = Math.min(room(heroBelow + 6), W / 400);
      // With little room under the words, the lead stands behind the lower edge instead of shrinking.
      if (large < .4) { large = .4; largeFloor = heroBelow + 6 - TOP * large; }
    } else {
      small = large = room(62);
    }
    frame = {W, full, floor, small, large, largeFloor, heroAt, wide: W / small > 1250};
    return Math.max(below, heroBelow) <= H;
  }

  function ride(el, p, {start, sent, there, taken, end}, from, to, into) {
    const t = clamp((p - sent) / (there - sent)), gone = span(p, taken, end);
    const x = mix(from[0], to[0], span(t, .16, .84)), y = mix(mix(from[1], RAIL, span(t, 0, .22)), to[1], span(t, .8, 1));
    const size = span(p, start, sent) * (1 - gone);
    at(el, mix(x, into[0], gone), mix(y, into[1], gone), `scale(${size})`);
    see(el, size > .02 ? 1 : 0);
    return [x, y];
  }

  function camera(p) {
    const {W, full, floor, small, large, largeFloor, heroAt, wide} = frame, opening = 1 - span(p, .04, .13);
    const scale = mix(small, large, opening);
    const follow = track(p, wide
      ? [[0, LEAD], [.05, LEAD], [.14, 640], [.24, 900], [.34, 960], [.41, 1420], [.53, 1420], [.60, 700], [.66, 800], [.72, 960], [.78, 1450], [.83, 1500], [.94, 2010]]
      : [[0, LEAD], [.10, LEAD + 60], [.20, BUILD - 30], [.34, BUILD], [.40, CHECK + 60], [.54, CHECK + 60], [.595, LEAD + 60], [.615, LEAD + 60], [.665, BUILD - 30], [.725, BUILD], [.765, CHECK + 60], [.82, CHECK + 90], [.93, 2255]]);
    const left = follow - mix(W / 2, heroAt, opening) / scale, top = -mix(floor, largeFloor, opening) / scale;
    svg.setAttribute('viewBox', `${left} ${top} ${W / scale} ${full / scale}`);
  }

  function draw(p) {
    const step = steps.reduce((found, s, i) => (p >= s.from ? i : found), 0);
    if (step !== now) {
      now = step;
      copies.forEach((c, i) => c.classList.toggle('on', i === step));
      if (!reduced.matches) eyes.forEach(eye => eye.animate({transform: ['none', 'scaleY(.08)', 'none']}, {duration: 260, delay: 350}));
    }
    const stopped = track(p, [[.412, 0], [.424, 1], [.528, 1], [.542, 0]]);
    scene.style.backgroundColor = `rgb(${PAPER.map((from, i) => Math.round(mix(from, CORAL[i], stopped)))})`;
    camera(p);

    const x = track(p, [[.17, 690], [.24, BUILD + 10], [.34, BUILD + 10], [.40, CHECK + 20], [.555, CHECK + 20], [.64, BUILD + 10], [.725, BUILD + 10], [.765, CHECK + 20], [.82, CHECK + 20], [.93, END - 90]]);
    at(work, x, BELT);
    ticks.setAttribute('stroke-dashoffset', -x);
    rollers.forEach(r => r.setAttribute('transform', `rotate(${x * 3.3})`));
    const first = span(p, .25, .28), second = span(p, .29, .32), fixed = p > .70;
    at(one, (1 - first) * 20, (1 - first) * -120); see(one, clamp(first * 3));
    at(two, (1 - second) * -20, (1 - second) * -120); see(two, clamp(second * 3));
    see(tag, p > .325 ? 1 : 0);
    price.textContent = fixed ? '90.01' : '90.009';
    paint(tagFace, fixed ? MINT : p > STOP ? RED : '#fff');

    at(gate, 0, (1 - track(p, [[.403, 0], [STOP, 1], [.805, 1], [.825, 0]])) * -150);
    paint(lamp, p >= .79 ? '#35c27c' : p > STOP ? '#ff4d2e' : YELLOW);

    const b1 = ride(brief, p, {start: .108, sent: .122, there: .205, taken: .222, end: .24}, [LEAD + 200, -390], [BUILD - 100, -420], [BUILD - 20, -270]);
    const f1 = ride(finding, p, {start: .52, sent: .536, there: .592, taken: .594, end: .606}, [CHECK - 130, -425], [LEAD + 215, -380], [LEAD + 196, -350]);
    const b2 = ride(secondBrief, p, {start: .612, sent: .624, there: .672, taken: .69, end: .705}, [LEAD + 200, -390], [BUILD - 100, -420], [BUILD - 20, -270]);
    const [lookX, lookY] = p < .1 ? [LEAD + 420, -260] : p < .21 ? b1 : p < .535 ? [x, BELT - 60] : p < .605 ? f1 : p < .675 ? b2 : [x, BELT - 60];
    look(lead, lookX - LEAD, lookY + 372);
    look(builder, lookX - BUILD, lookY + 398);
    look(reviewer, lookX - CHECK, lookY + 398);
    at(lead.head, 0, -372, `rotate(${track(p, [[0, 4], [.09, 7], [.13, -5], [.2, 0], [STOP, 0], [.43, 5], [.6, 5], [.63, -4], [.7, 0]])})`);
    at(reviewer.head, 0, -372, `rotate(${track(p, [[.40, 0], [STOP, -9], [.55, -9], [.575, 0]])})`);

    const paper = p < .3 ? track(p, [[0, .35], [.09, 1], [.096, 1], [.110, 0]]) : track(p, [[.572, 0], [.594, 1], [.600, 1], [.612, 0]]);
    at(print, 0, -240, `scale(1 ${paper}) translate(0 240)`); see(print, paper > .02 ? 1 : 0);
    const lift = Math.max(track(p, [[.075, 0], [.108, 1], [.14, 1], [.18, 0]]), track(p, [[.56, 0], [.588, 1], [.64, 1], [.67, 0]]));
    reach(lead.near, 84, -262, mix(150, 196, lift), mix(-168, -350, lift), -1);
    reach(lead.far, -84, -262, mix(-128, -58, paper), mix(-140, -176, paper), 1);
    const busy = Math.max(track(p, [[.235, 0], [.25, 1], [.32, 1], [.35, 0]]), track(p, [[.66, 0], [.68, 1], [.71, 1], [.73, 0]]));
    reach(builder.near, 82, -262, mix(140, 74, busy), mix(-150, -262 + Math.sin(p * 900) * 9, busy), -1);
    reach(builder.far, -82, -262, -140, -150, 1);
    const probe = Math.max(track(p, [[.385, 0], [.41, 1], [.53, 1], [.56, 0]]), track(p, [[.755, 0], [.775, 1], [.80, 1], [.82, 0]]));
    const halt = track(p, [[.405, 0], [STOP, 1], [.552, 1], [.578, 0]]);
    reach(reviewer.near, 82, -262, mix(150, 96, probe), mix(-150, -214, probe), -1);
    reach(reviewer.far, -82, -262, mix(-140, -130, halt), mix(-150, -404, halt), 1);
  }

  function step(time) {
    asked = 0;
    if (!live) return;
    const box = scene.getBoundingClientRect();
    let target = clamp(-box.top / (box.height - stage.clientHeight));
    if (reduced.matches) target = steps.reduce((hold, s) => (target >= s.from ? s.hold : hold), 0);
    if (shown === null || reduced.matches) shown = target;
    else shown += (target - shown) * (1 - Math.exp(-clamp(time - last, 0, 100) / 75));
    if (Math.abs(target - shown) < .0004) shown = target;
    last = time;
    draw(shown);
    moved();
    if (shown !== target) ask();
  }
  function ask() {
    if (asked) return;
    if (shown === null || performance.now() - last > 100) last = performance.now();
    asked = requestAnimationFrame(step);
  }
  // The page as it is served: for paper, and for a screen too small to hold a step's words.
  function still() {
    live = false;
    page.className = '';
    draw(.48);
    svg.setAttribute('viewBox', served);
    scene.style.backgroundColor = '';
    moved();
  }
  function fit() {
    const moving = live;
    page.className = 'js';
    live = measure();
    if (!live) return still();
    if (moving) return ask();
    shown = null;
    step(performance.now());
  }
  // The page changes its height with its form, so the reader goes back to the same share of the same section.
  // The place is noted while scrolling: by the time a resize is heard, the browser has already moved the page.
  const sections = [...document.querySelectorAll('main > section')], LINE = 80;
  let place;
  function note() {
    const section = sections.find(s => s.getBoundingClientRect().bottom > LINE) || sections.at(-1);
    const {top, height} = section.getBoundingClientRect();
    place = {section, share: (LINE - top) / height};
  }
  function keep(change) {
    const was = page.className;
    change();
    if (page.className === was) return;
    const {top, height} = place.section.getBoundingClientRect();
    scrollBy({top: top + place.share * height - LINE, behavior: 'instant'});
    if (!live) return moved();
    shown = null;
    step(performance.now());
  }
  fit();
  note();
  scene.classList.add('ready');
  addEventListener('scroll', () => { note(); ask(); }, {passive: true});
  addEventListener('resize', () => keep(fit));
  reduced.addEventListener('change', ask);
  addEventListener('beforeprint', () => keep(still));
  addEventListener('afterprint', () => keep(fit));
  document.fonts.ready.then(fit);
}

// The header takes the colour of the section under it, so nothing shows through its links.
function header(mast, scene) {
  const sections = [...document.querySelectorAll('main > section')];
  const tint = () => {
    const under = sections.find(s => s.getBoundingClientRect().bottom > mast.offsetHeight + 1);
    const pinned = document.documentElement.className === 'js' && under === scene && scene.getBoundingClientRect().bottom >= innerHeight;
    mast.style.backgroundColor = pinned ? 'transparent' : getComputedStyle(under).backgroundColor;
    mast.classList.toggle('dark', under.matches('.install, .design'));
  };
  addEventListener('scroll', tint, {passive: true});
  addEventListener('resize', tint);
  tint();
  return tint;
}

function copying(button, status, commands) {
  button.hidden = false;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(commands.textContent.replace(/^\$ /gm, ''));
      status.textContent = 'Copied. Paste them in a terminal.';
    } catch {
      getSelection().selectAllChildren(commands);
      status.textContent = 'The browser did not allow it. The commands are selected: copy them yourself.';
    }
  });
}

const byId = id => document.getElementById(id), scene = document.querySelector('.scene');
const tint = header(document.querySelector('.mast'), scene);
try {
  line(scene, tint);
} catch (error) {
  document.documentElement.className = '';
  tint();
  console.error(error);
}
copying(byId('copy'), byId('copied'), byId('commands'));
