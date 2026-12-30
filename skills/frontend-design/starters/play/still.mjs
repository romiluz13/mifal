// Draws the jam that road.js makes into index.html, for readers without script. Run: node still.mjs
import {readFileSync, writeFileSync} from 'node:fs';
import {ROAD, CRUISE, cars, history, jam, angle, fill} from './road.js';

jam();
const n = v => v.toFixed(1);
const point = (x, r) => `${n(500 + Math.cos(angle(x)) * r)} ${n(500 + Math.sin(angle(x)) * r)}`;
const trails = {fast: '', slow: ''};
for (let car = 0; car < ROAD.cars; car++) {
  for (let t = 1; t < history.length; t++) {
    const a = history[t - 1][car], b = history[t][car], r = 372 - (history.length - 1 - t) * 4.2;
    // The oldest trails stop short of the words in the middle.
    if (r - 4.2 >= 200) trails[b.v < CRUISE * .5 ? 'slow' : 'fast'] += `M${point(a.x, r - 4.2)}L${point(b.x, r)}`;
  }
}
const ring = 'cx="500" cy="500" r="430" fill="none"';
const drawing = `<circle ${ring} stroke="#232327" stroke-width="86"/><circle ${ring} stroke="#fff6df" stroke-width="2" stroke-dasharray="14 18" opacity=".35"/>
<path d="${trails.fast}" stroke="#232327" stroke-width="3" stroke-linecap="round" opacity=".16"/><path d="${trails.slow}" stroke="#232327" stroke-width="10" stroke-linecap="round" opacity=".85"/>`
  + cars.map((c, i) => `<rect x="-15" y="-27" width="30" height="54" rx="9" fill="${fill(c, i)}" transform="rotate(${n(c.x / ROAD.length * 360 - 90)} 500 500) translate(930 500)"/>`).join('');

const page = new URL('index.html', import.meta.url);
writeFileSync(page, readFileSync(page, 'utf8').replace(/(<!-- still\.mjs -->\n)[\s\S]*?(\n<!-- \/still\.mjs -->)/,
  (_, open, close) => open + drawing + close));
