// The drawing is in index.html. This file moves it. Every frame is a function of one number, how far the reader has
// scrolled through the scene, so scrolling back rewinds the story exactly. Keep it that way: never add up state.
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const ease = t => (t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
// Value at p along [[p, value], ...], eased between neighbours.
function track(p, keys) {
  const next = keys.findIndex(([at]) => p <= at);
  if (next === 0) return keys[0][1];
  if (next < 0) return keys[keys.length - 1][1];
  const [a, from] = keys[next - 1], [b, to] = keys[next];
  return mix(from, to, ease(clamp((p - a) / (b - a))));
}
const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
function shade(p, keys) {
  const parts = [0, 1, 2].map(i => Math.round(track(p, keys.map(([at, hex]) => [at, rgb(hex)[i]]))));
  return `rgb(${parts})`;
}

// The story, as numbers against scroll. Change these to retime it.
const BOAT = [[0, 0], [.06, 0], [.17, .085], [.22, .11], [.34, .3], [.41, .33], [.52, .56], [.59, .6], [.69, .735], [.74, .76], [.83, .89], [.89, .93], [.97, 1]];
// How much world fits across a wide screen, and across an upright one.
const WIDE = [[0, 1750], [.09, 1500], [.15, 950], [.22, 950], [.33, 1500], [.40, 1400], [.52, 1800], [.59, 1650], [.69, 1150], [.74, 1150], [.84, 1500], [.90, 1600], [.99, 5300]];
const UPRIGHT = [[0, 880], [.09, 800], [.15, 520], [.22, 520], [.33, 840], [.40, 760], [.52, 960], [.59, 900], [.69, 620], [.74, 620], [.84, 860], [.90, 900], [.99, 3000]];
const SKY = [[0, '#f9d3bd'], [.2, '#fbe6c6'], [.38, '#bfe4ee'], [.56, '#a9dcef'], [.7, '#f8d38a'], [.82, '#f19a72'], [.9, '#6d5f8f'], [.97, '#17245a']];
const SUN = [[0, '#ffc46e'], [.38, '#fff0a8'], [.7, '#ffc24a'], [.86, '#ff6a3d']];

const scene = document.querySelector('.scene'), stage = scene.querySelector('.stage'), view = scene.querySelector('.view');
const svg = stage.querySelector('svg'), copies = [...scene.querySelectorAll('.copy')];
const [course, far, clouds, sun, dusk, stars, lit, moon, day, night, rise, wheel, birds] =
  ['course', 'far', 'clouds', 'sun', 'dusk', 'stars', 'lit', 'moon', 'boat-day', 'boat-night', 'rise', 'wheel', 'birds'].map(id => svg.querySelector('#' + id));
const flow = svg.querySelector('.flow'), swell = svg.querySelector('#swell');
const served = svg.getAttribute('viewBox');
const length = course.getTotalLength();
const NS = 'http://www.w3.org/2000/svg';

// Stars and the water climbing back to the sky: placed once, by rule, so every frame agrees.
function sprinkle(group, n, place) {
  for (let i = 0; i < n; i++) {
    const dot = document.createElementNS(NS, 'circle');
    const roll = k => (Math.sin((i + 1) * k) * 43758.5453) % 1;
    Object.entries(place(Math.abs(roll(12.9898)), Math.abs(roll(78.233)), Math.abs(roll(39.425)))).forEach(([k, v]) => dot.setAttribute(k, v.toFixed(1)));
    group.append(dot);
  }
}
sprinkle(stars, 130, (a, b, c) => ({cx: -600 + a * 7000, cy: -1500 + b * 2100, r: 2 + c * 6}));
sprinkle(rise, 34, (a, b, c) => ({cx: 5180 + a * 650, cy: 640 + b * 560, r: 5 + c * 7}));
const drops = [...rise.querySelectorAll('circle')].map(d => ({d, y: Number(d.getAttribute('cy'))}));

let frame, live = false;
function measure() {
  const W = svg.clientWidth, H = svg.clientHeight;
  frame = {W, H, upright: getComputedStyle(stage).getPropertyValue('--layout').trim() === 'stack',
    words: Math.max(...copies.map(c => c.offsetTop + c.offsetHeight))};
  // If a step's words are taller than the screen, leave the page as plain reading.
  return frame.words <= view.clientHeight + 1;
}

function draw(p) {
  const step = copies.reduce((found, c, i) => (p >= Number(c.dataset.from) ? i : found), 0);
  copies.forEach((c, i) => c.classList.toggle('on', i === step));
  const s = track(p, BOAT) * length;
  const here = course.getPointAtLength(s), ahead = course.getPointAtLength(Math.min(length, s + 30)), behind = course.getPointAtLength(Math.max(0, s - 30));
  const {W, H, upright, words} = frame;
  const across = track(p, upright ? UPRIGHT : WIDE);
  const scale = W / across, out = ease(clamp((p - .89) / .1));
  // Where on the screen the boat sits: beside the words, or under them.
  const under = clamp((words + (H - words) * .62) / H, .6, .86);
  const ax = mix(upright ? .5 : .68, .5, out), ay = mix(upright ? under : track(p, [[0, .72], [.2, .64]]), .8, out);
  const cx = mix(here.x, upright ? 4600 : 2850, out), cy = mix(here.y, 1100, out);
  const left = cx - ax * W / scale, top = cy - ay * H / scale;
  svg.setAttribute('viewBox', `${left} ${top} ${W / scale} ${H / scale}`);

  const tilt = clamp(Math.atan2(ahead.y - behind.y, ahead.x - behind.x) * 30, -11, 11) + Math.sin(s / 34) * 3;
  const size = Math.max(1, across / (upright ? 1050 : 1500));
  const at = `translate(${here.x} ${here.y - 12 + Math.sin(s / 21) * 3}) rotate(${tilt}) scale(${size})`;
  day.setAttribute('transform', at);
  night.setAttribute('transform', at);

  const dark = clamp((p - .8) / .17);
  dusk.setAttribute('opacity', dark * .48);
  night.setAttribute('opacity', clamp((dark - .45) * 2.4));
  stars.setAttribute('opacity', clamp((p - .88) / .09));
  lit.style.fill = dark > .25 ? '#ffd366' : '#27424c';
  stage.style.setProperty('--sky', shade(p, SKY));

  // The sun and moon hang in the frame, not in the world.
  const box = (fx, fy) => [left + fx * W / scale, top + fy * H / scale];
  const [sx, sy] = box(track(p, [[0, upright ? .82 : .9], [.5, upright ? .84 : .74], [.92, upright ? .9 : .96]]), track(p, [[0, .5], [.45, upright ? .44 : .13], [.75, .2], [.93, .9]]));
  sun.setAttribute('cx', sx);
  sun.setAttribute('cy', sy);
  sun.setAttribute('r', 46 / scale);
  sun.setAttribute('fill', shade(p, SUN));
  sun.setAttribute('opacity', 1 - clamp((p - .86) / .06));
  const [mx, my] = box(upright ? .8 : .82, track(p, [[.86, .66], [.99, upright ? .46 : .18]]));
  moon.setAttribute('transform', `translate(${mx} ${my}) scale(${.6 / scale})`);
  moon.setAttribute('opacity', clamp((p - .88) / .06));

  // Farther things move less than the land.
  far.setAttribute('transform', `translate(${(left + W / scale / 2 - 1400) * .45} 0)`);
  clouds.setAttribute('transform', `translate(${(left - 200) * .3 + p * 420} 0)`);
  birds.setAttribute('transform', `translate(${900 + p * 3900} ${330 + Math.sin(p * 17) * 70})`);
  wheel.setAttribute('transform', `rotate(${p * 2400})`);
  flow.setAttribute('stroke-dashoffset', -p * 5200);
  swell.setAttribute('transform', `translate(${Math.sin(p * 46) * 26} 0)`);
  const up = clamp((p - .91) / .09);
  rise.setAttribute('opacity', clamp(up * 3) * .85);
  drops.forEach(({d, y}, i) => d.setAttribute('cy', y - up * (240 + (i % 7) * 70)));
}

let asked = 0, shown = null, last = 0;
function target() {
  const box = scene.getBoundingClientRect();
  const p = clamp(-box.top / (box.height - stage.clientHeight));
  // With less motion asked for, the picture cuts from step to step and never glides.
  return reduced.matches ? Number(copies.reduce((found, c) => (p >= Number(c.dataset.from) ? c : found), copies[0]).dataset.hold) : p;
}
function tick(now) {
  asked = 0;
  if (!live) return;
  const goal = target();
  shown = shown === null || reduced.matches ? goal : shown + (goal - shown) * (1 - Math.exp(-clamp(now - last, 0, 100) / 80));
  if (Math.abs(goal - shown) < .0003) shown = goal;
  last = now;
  draw(shown);
  if (shown !== goal) ask();
}
function ask() {
  if (!asked) asked = requestAnimationFrame(tick);
}
function fit() {
  document.documentElement.classList.add('js');
  live = measure();
  if (!live) {
    document.documentElement.classList.remove('js');
    stage.style.removeProperty('--sky');
    svg.setAttribute('viewBox', served);
    return;
  }
  shown = target();
  draw(shown);
}

fit();
addEventListener('scroll', ask, {passive: true});
addEventListener('resize', fit);
reduced.addEventListener('change', fit);
document.fonts.ready.then(fit);
document.querySelector('.again').addEventListener('click', event => {
  event.preventDefault();
  scrollTo({top: 0, behavior: reduced.matches ? 'instant' : 'smooth'});
  document.querySelector('.skip').focus({preventScroll: true});
});
