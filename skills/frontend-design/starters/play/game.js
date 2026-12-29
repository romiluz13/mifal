// Twenty-two cars on a circle. Each driver only looks at the car ahead, and that is enough to make jams.
// Replace first: ROAD (the model), then paint() (how it looks), then DEMO (what it shows by itself).
const ROAD = {length: 230, cars: 22, carLength: 4.5, vmax: 12, comfortable: 11, sharpness: 1.6, urgency: 1.4, matching: 1, calm: .9};
const PACE = 1.7; // seconds of road time for each second watched
const STEP = 1 / 30, SAMPLE = .5, KEPT = 48;
const DEMO = [
  {for: 3.5, caption: 'Everyone cruises. No jam.'},
  {for: 1, brake: true, caption: 'Now one driver touches the brake.'},
  {for: 8, caption: 'The cars go forwards. The stop travels backwards.'},
  {for: 13, steady: true, caption: 'The blue car holds an even speed and leaves room.'},
  {for: 3, steady: true, caption: 'Flowing again.'},
];

const root = document.documentElement;
const hero = document.querySelector('.hero'), canvas = hero.querySelector('canvas'), ctx = canvas.getContext('2d');
const state = hero.querySelector('#state'), speed = hero.querySelector('#speed'), caption = hero.querySelector('#caption');
const controls = hero.querySelector('.controls'), brake = hero.querySelector('#brake'), steady = hero.querySelector('#steady'), pause = hero.querySelector('#pause');
const calm = matchMedia('(prefers-reduced-motion: reduce)');

const desired = gap => {
  const {vmax, comfortable, sharpness, carLength} = ROAD, shift = Math.tanh((comfortable - carLength) / sharpness);
  return Math.max(0, vmax * (Math.tanh((gap - comfortable) / sharpness) + shift) / (1 + shift));
};
const CRUISE = desired(ROAD.length / ROAD.cars);
let cars, history, clock, sampled;
function reset() {
  cars = Array.from({length: ROAD.cars}, (_, i) => ({x: i * ROAD.length / ROAD.cars, v: CRUISE, braking: 0}));
  history = [];
  clock = sampled = 0;
}

function advance(isSteady) {
  const next = cars.map((c, i) => {
    const front = cars[(i + 1) % cars.length];
    const gap = (front.x - c.x + ROAD.length) % ROAD.length;
    let a = ROAD.urgency * (desired(gap) - c.v) + ROAD.matching * (front.v - c.v) * Math.min(3, 10 / gap);
    if (i === 0 && isSteady) {
      const room = gap - ROAD.carLength;
      a = .7 * (CRUISE * ROAD.calm - c.v) + 1.5 * Math.max(0, 1 - room / 6) * (front.v - c.v);
      if (room < 3) a = Math.min(a, -4 * (3 - room));
    }
    if (c.braking > 0) a = -5;
    return Math.max(-8, Math.min(a, 3));
  });
  cars.forEach((c, i) => {
    c.a = next[i];
    c.v = Math.max(0, c.v + next[i] * STEP);
    const room = (cars[(i + 1) % cars.length].x - c.x + ROAD.length) % ROAD.length - ROAD.carLength;
    if (c.v * STEP > room - .2) c.v = Math.max(0, (room - .2) / STEP);
    c.x = (c.x + c.v * STEP) % ROAD.length;
    c.braking = Math.max(0, c.braking - STEP);
  });
  clock += STEP;
  if (clock - sampled >= SAMPLE) {
    sampled = clock;
    history.push(cars.map(c => ({x: c.x, v: c.v})));
    if (history.length > KEPT) history.shift();
  }
}

const angle = x => x / ROAD.length * Math.PI * 2 - Math.PI / 2;
const fill = (c, i) => (i === 0 ? '#1857e0' : c.v < CRUISE * .4 ? '#e3341c' : c.v < CRUISE * .8 ? '#ff8c1a' : '#fff6df');

function paint() {
  const k = canvas.width / 1000;
  ctx.setTransform(k, 0, 0, k, 0, 0);
  ctx.clearRect(0, 0, 1000, 1000);
  // where every car has been, newest at the rim: a jam shows as a dark arm turning the other way
  const tracks = {fast: new Path2D(), slow: new Path2D()};
  history.forEach((row, t) => {
    if (!t) return;
    row.forEach((b, i) => {
      const a = history[t - 1][i], r = 372 - (history.length - 1 - t) * 4.2;
      const from = angle(a.x), to = angle(b.x < a.x ? b.x + ROAD.length : b.x);
      const path = tracks[b.v < CRUISE * .5 ? 'slow' : 'fast'];
      path.moveTo(500 + Math.cos(from) * (r - 4.2), 500 + Math.sin(from) * (r - 4.2));
      path.lineTo(500 + Math.cos(to) * r, 500 + Math.sin(to) * r);
    });
  });
  ctx.lineCap = 'round';
  ctx.strokeStyle = 'rgba(35,35,39,.17)';
  ctx.lineWidth = 3;
  ctx.stroke(tracks.fast);
  ctx.strokeStyle = 'rgba(35,35,39,.88)';
  ctx.lineWidth = 10;
  ctx.stroke(tracks.slow);

  ctx.beginPath();
  ctx.arc(500, 500, 430, 0, Math.PI * 2);
  ctx.strokeStyle = '#232327';
  ctx.lineWidth = 86;
  ctx.stroke();
  ctx.strokeStyle = 'rgba(255,246,223,.35)';
  ctx.lineWidth = 2;
  ctx.setLineDash([14, 18]);
  ctx.stroke();
  ctx.setLineDash([]);

  cars.forEach((c, i) => {
    const at = angle(c.x);
    ctx.save();
    ctx.translate(500 + Math.cos(at) * 430, 500 + Math.sin(at) * 430);
    ctx.rotate(at);
    ctx.fillStyle = 'rgba(0,0,0,.35)';
    round(-12, -23, 30, 54, 9);
    ctx.fillStyle = fill(c, i);
    round(-15, -27, 30, 54, 9);
    ctx.fillStyle = 'rgba(35,35,39,.72)';
    round(-11, -2, 22, 15, 4);
    round(-10, -18, 20, 7, 3);
    if (c.braking > 0 || c.a < -1.5) {
      ctx.shadowColor = '#ff2a12';
      ctx.shadowBlur = 24 * k;
      ctx.fillStyle = '#ff2a12';
      round(-15, -30, 9, 7, 2);
      round(6, -30, 9, 7, 2);
    }
    if (i === 0) {
      ctx.shadowBlur = 0;
      ctx.strokeStyle = '#fff6df';
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.roundRect(-19, -31, 38, 62, 12);
      ctx.stroke();
    }
    ctx.restore();
  });
}
function round(x, y, w, h, r) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
  ctx.fill();
}

function report() {
  const stopped = cars.filter(c => c.v < CRUISE * .25).length;
  const word = stopped ? 'Jam' : Math.min(...cars.map(c => c.v)) < CRUISE * .7 ? 'Slowing' : 'Flowing';
  write(state, word);
  state.classList.toggle('jam', word === 'Jam');
  write(speed, stopped ? `${stopped} ${stopped === 1 ? 'car' : 'cars'} stopped` : 'Every car is moving');
}
// Writing the same words again would replace them under a reader's selection.
function write(element, words) {
  if (element.textContent !== words) element.textContent = words;
}

let demo = true, beat = 0, left = DEMO[0].for, paused = false, near = true, frame = 0, last = 0, owed = 0, shownReport = 0;

function scene(i) {
  beat = i % DEMO.length;
  const part = DEMO[beat];
  left = part.for;
  caption.textContent = part.caption;
  steady.setAttribute('aria-pressed', !!part.steady);
  if (part.brake) cars[7].braking = 2.4;
}

function tick(now) {
  frame = 0;
  if (paused || !near || document.hidden) return;
  const dt = last ? Math.min(.05, (now - last) / 1000) : 0;
  last = now;
  if (demo) {
    left -= dt;
    if (left <= 0) scene(beat + 1);
  }
  if (brake.classList.contains('held')) cars[0].braking = Math.max(cars[0].braking, .2);
  for (owed += dt * PACE; owed >= STEP; owed -= STEP) advance(steady.getAttribute('aria-pressed') === 'true');
  paint();
  if (now - shownReport > 300) { shownReport = now; report(); }
  run();
}
function run() {
  if (!frame && !paused && near && !document.hidden) frame = requestAnimationFrame(tick);
}
function wake() {
  last = 0;
  run();
}
function setPaused(value) {
  paused = value;
  pause.setAttribute('aria-pressed', value);
  pause.firstChild.textContent = value ? 'Play ' : 'Pause ';
  wake();
}
// Any touch of a control ends the demonstration and hands the road over.
function take() {
  if (demo) {
    demo = false;
    steady.setAttribute('aria-pressed', false);
    caption.textContent = 'You are driving the blue car. Brake to start a jam, then drive steady to clear it.';
    caption.setAttribute('aria-live', 'polite');
  }
  if (paused) setPaused(false);
}
function tap() {
  take();
  steady.setAttribute('aria-pressed', false);
  cars[0].braking = 1.3;
}
function toggleSteady() {
  take();
  const on = steady.getAttribute('aria-pressed') !== 'true';
  steady.setAttribute('aria-pressed', on);
  caption.textContent = on ? 'Steady: you hold an even speed and leave room ahead.' : 'You drive like everyone else again.';
}

brake.addEventListener('pointerdown', () => { tap(); brake.classList.add('held'); });
for (const type of ['pointerup', 'pointercancel', 'pointerleave', 'blur']) brake.addEventListener(type, () => brake.classList.remove('held'));
// A keyboard or a screen reader presses without a pointer.
brake.addEventListener('click', event => { if (!event.detail) tap(); });
steady.addEventListener('click', toggleSteady);
pause.addEventListener('click', () => setPaused(!paused));
addEventListener('keydown', event => {
  if (event.repeat || event.metaKey || event.ctrlKey || event.altKey) return;
  const key = event.key.toLowerCase();
  if (key === 'b' || (key === ' ' && event.target === canvas)) {
    event.preventDefault();
    tap();
    brake.classList.add('held');
  } else if (key === 's') toggleSteady();
  else if (key === 'p') setPaused(!paused);
});
addEventListener('keyup', event => { if (event.key.toLowerCase() === 'b' || event.key === ' ') brake.classList.remove('held'); });
canvas.addEventListener('pointerdown', event => {
  const box = canvas.getBoundingClientRect();
  const x = (event.clientX - box.left) / box.width * 1000 - 500, y = (event.clientY - box.top) / box.height * 1000 - 500;
  const gap = (car) => Math.hypot(Math.cos(angle(car.x)) * 430 - x, Math.sin(angle(car.x)) * 430 - y);
  const hit = cars.reduce((best, car) => (gap(car) < gap(best) ? car : best), cars[0]);
  if (gap(hit) < 70) { take(); hit.braking = 1.3; }
});

function size() {
  const side = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2));
  if (side && canvas.width !== side) canvas.width = canvas.height = side;
  paint();
}

if (ctx && ctx.roundRect) {
  reset();
  root.classList.add('js');
  hero.classList.add('live');
  controls.hidden = false;
  if (calm.matches) {
    // Show a jam that has already formed, standing still, and wait to be asked.
    for (let i = 0; i < 90; i++) advance(false);
    cars[7].braking = 1.5;
    for (let i = 0; i < 700; i++) advance(false);
    demo = false;
    caption.textContent = 'A jam, held still. Press Play to set the road moving.';
    setPaused(true);
  } else {
    for (let i = 0; i < 500; i++) advance(false);
    scene(0);
  }
  report();
  new ResizeObserver(size).observe(canvas);
  new IntersectionObserver(([e]) => { near = e.isIntersecting; if (near) wake(); }).observe(canvas);
  document.addEventListener('visibilitychange', wake);
  calm.addEventListener('change', () => { if (calm.matches) { demo = false; setPaused(true); } });
  wake();
}
