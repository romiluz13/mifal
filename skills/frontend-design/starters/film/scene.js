// The film: a sunflower taken apart and grown again. draw(ctx, t) paints the whole picture for the moment t and
// keeps nothing between calls, so any frame can be rendered on its own, in any order.
// Replace first: this file. Then run render.py. Everything about time is here and nowhere else.
export const SIZE = 960, DURATION = 18, FPS = 30, GROUND = '#0d2262';
// The moment each chapter shows, in seconds: one for each chapter of index.html but the last, which ends the film
// and shows the first still again. render.py makes still-0.webp ... from these.
export const STILLS = [0, 5.9, 8.9, 11, 13.6];

const GOLDEN = 137.50776, SEEDS = 610, DISC = 300, TAU = Math.PI * 2;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const ease = t => (t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
function track(t, keys) {
  const next = keys.findIndex(([at]) => t <= at);
  if (next === 0) return keys[0][1];
  if (next < 0) return keys[keys.length - 1][1];
  const [a, from] = keys[next - 1], [b, to] = keys[next];
  return mix(from, to, ease(clamp((t - a) / (b - a))));
}
const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
const blend = (a, b, t) => {
  const x = rgb(a), y = rgb(b);
  return `rgb(${x.map((v, i) => Math.round(mix(v, y[i], clamp(t))))})`;
};
const hex = (a, b, t) => '#' + rgb(a).map((v, i) => Math.round(mix(v, rgb(b)[i], clamp(t))).toString(16).padStart(2, '0')).join('');

function count(t) {
  if (t < 1) return SEEDS;
  if (t < 3.2) return SEEDS ** (1 - ease((t - 1) / 2.2));
  // one by one, slow enough to watch each land
  if (t < 6.2) return Math.min(8, 1 + Math.floor((t - 3.2) / .36) + ease(clamp(((t - 3.2) % .36) / .2)));
  if (t < 9) return 8 * (SEEDS / 8) ** ease(clamp((t - 6.2) / 2.6));
  return SEEDS;
}
const angle = t => track(t, [[9, GOLDEN], [9.5, 137], [10, 137], [10.6, 144], [11.3, 144], [12.4, GOLDEN]]);

function petals(ctx, open, turn) {
  if (open <= .001) return;
  const layer = (n, offset, from, long, wide, base, tip, vein) => {
    for (let i = 0; i < n; i++) {
      ctx.save();
      ctx.rotate((i + offset) / n * TAU + turn);
      const wob = 1 + Math.sin(i * 7.3) * .07;
      const l = long * wob * open, w = wide * (.55 + .45 * open);
      const paint = ctx.createLinearGradient(from, 0, from + l, 0);
      paint.addColorStop(0, base);
      paint.addColorStop(1, tip);
      ctx.fillStyle = paint;
      ctx.beginPath();
      ctx.moveTo(from, 0);
      ctx.bezierCurveTo(from + l * .2, -w, from + l * .7, -w * .9, from + l, Math.sin(i * 3.1) * 8);
      ctx.bezierCurveTo(from + l * .7, w * .9, from + l * .2, w, from, 0);
      ctx.fill();
      ctx.strokeStyle = vein;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(from + 12, 0);
      ctx.quadraticCurveTo(from + l * .5, -5, from + l * .82, 0);
      ctx.stroke();
      ctx.restore();
    }
  };
  layer(34, .5, DISC - 24, 170, 34, '#c95a0a', '#ff9d12', 'rgba(120,48,0,.35)');
  layer(34, 0, DISC - 14, 138, 31, '#f08a00', '#ffd02e', 'rgba(170,80,0,.4)');
}

function seed(ctx, x, y, at, size, body, light) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(at);
  ctx.fillStyle = body;
  ctx.beginPath();
  ctx.moveTo(size * 1.08, 0);
  ctx.bezierCurveTo(size * .5, -size, -size * .9, -size * .9, -size * .92, 0);
  ctx.bezierCurveTo(-size * .9, size * .9, size * .5, size, size * 1.08, 0);
  ctx.fill();
  ctx.fillStyle = light;
  ctx.beginPath();
  ctx.ellipse(-size * .18, -size * .2, size * .42, size * .25, -.4, 0, TAU);
  ctx.fill();
  ctx.restore();
}

function words(ctx, text, alpha, x, y, size) {
  if (alpha <= .01) return;
  ctx.globalAlpha = alpha;
  ctx.fillStyle = '#fff4d9';
  ctx.font = `${size}px Gloock, Georgia, serif`;
  ctx.textAlign = 'center';
  ctx.fillText(text, x, y);
  ctx.globalAlpha = 1;
}

export function draw(ctx, t) {
  const bloom = track(t, [[1, 1], [2.2, 0], [15.6, 0], [17.4, 1]]);
  const n = count(t), turn = angle(t) * Math.PI / 180;
  const twentyOne = track(t, [[12.5, 0], [13, 1], [14.1, 1], [14.5, 0]]), thirtyFour = track(t, [[14.1, 0], [14.5, 1], [15.4, 1], [15.9, 0]]);
  ctx.fillStyle = GROUND;
  ctx.fillRect(0, 0, SIZE, SIZE);
  ctx.save();
  ctx.translate(SIZE / 2, SIZE / 2);
  petals(ctx, bloom, 0);
  if (bloom > 0) {
    ctx.globalAlpha = clamp(bloom * 1.5);
    ctx.fillStyle = '#3a1705';
    ctx.beginPath();
    ctx.arc(0, 0, (DISC + 10) * (.6 + .4 * bloom), 0, TAU);
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  // Each seed stands one turn after the seed before it; new ones arrive in the middle and push the rest out.
  const spacing = DISC / Math.sqrt(Math.max(n, 26));
  const size = spacing * .93;
  for (let k = 0; k < Math.ceil(n - 1e-6); k++) {
    const age = n - k, grown = clamp(age);
    const r = spacing * Math.sqrt(age + .4), at = k * turn, out = r / DISC;
    let body = out < .42 ? hex('#ffd23a', '#e8780f', out / .42) : hex('#e8780f', '#86360c', (out - .42) / .5);
    let apart = hex('#fff0b3', '#ffab0d', age / Math.max(n, 9) * 1.4);
    if (age / n > .72) apart = hex('#ffab0d', '#f9661c', (age / n - .72) / .28);
    body = hex(apart, body, bloom);
    if (twentyOne > 0) body = hex(body, ['#fff4d9', '#ffae00', '#e8432a'][(k % 21) % 3], twentyOne);
    if (thirtyFour > 0) body = hex(body, ['#fff4d9', '#ff7a1a'][(k % 34) % 2], thirtyFour);
    const young = out < .42 && bloom > .5;
    seed(ctx, Math.cos(at) * r, Math.sin(at) * r, at, size * grown * (young ? .72 + out * .65 : 1), body,
      young ? 'rgba(255,250,210,.55)' : 'rgba(255,240,200,.22)');
  }
  // While seeds land one at a time, show the turn between the newest and the one before it.
  const show = track(t, [[3.5, 0], [3.9, 1], [6.4, 1], [6.9, 0]]);
  if (show > 0 && n > 1.02) {
    const newest = Math.ceil(n - 1e-6) - 1, a = (newest - 1) * turn, b = newest * turn;
    ctx.globalAlpha = show;
    ctx.strokeStyle = '#fff4d9';
    ctx.lineWidth = 4;
    ctx.setLineDash([2, 12]);
    ctx.lineCap = 'round';
    for (const [k, at] of [[newest - 1, a], [newest, b]]) {
      const r = spacing * Math.sqrt(n - k + .4);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(Math.cos(at) * r, Math.sin(at) * r);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(0, 0, 58, a, b);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, 0, 7, 0, TAU);
    ctx.fillStyle = '#fff4d9';
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  ctx.restore();
  const reading = track(t, [[3.3, 0], [3.8, 1], [12.3, 1], [12.7, 0]]);
  words(ctx, `${angle(t).toFixed(1)}°`, reading, SIZE / 2, SIZE - 66, 76);
  words(ctx, '21 spirals', twentyOne, SIZE / 2, SIZE - 70, 66);
  words(ctx, '34 spirals', thirtyFour, SIZE / 2, SIZE - 70, 66);
}
