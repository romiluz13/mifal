// The model, with nothing about the page in it: twenty-two cars on a circle. Each driver only looks at the car ahead,
// and that is enough to make jams. game.js plays it; still.mjs draws it for readers without script.
export const ROAD = {length: 230, cars: 22, carLength: 4.5, vmax: 12, comfortable: 11, sharpness: 1.6, urgency: 1.4, matching: 1, calm: .9};
export const STEP = 1 / 30, SAMPLE = .5, KEPT = 48;
const desired = gap => {
  const {vmax, comfortable, sharpness, carLength} = ROAD, shift = Math.tanh((comfortable - carLength) / sharpness);
  return Math.max(0, vmax * (Math.tanh((gap - comfortable) / sharpness) + shift) / (1 + shift));
};
export const CRUISE = desired(ROAD.length / ROAD.cars);
export let cars, history;
let clock, sampled;
export function reset() {
  cars = Array.from({length: ROAD.cars}, (_, i) => ({x: i * ROAD.length / ROAD.cars, v: CRUISE, braking: 0}));
  history = [];
  clock = sampled = 0;
}

export function advance(isSteady) {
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


// A jam that has already formed and left its trail: what the page shows first, live or still.
export function jam() {
  reset();
  for (let i = 0; i < 90; i++) advance(false);
  cars[7].braking = 1.5;
  for (let i = 0; i < 600; i++) advance(false);
}

export const angle = x => x / ROAD.length * Math.PI * 2 - Math.PI / 2;
export const fill = (c, i) => (i === 0 ? '#1857e0' : c.v < CRUISE * .4 ? '#e3341c' : c.v < CRUISE * .8 ? '#ff8c1a' : '#fff6df');
