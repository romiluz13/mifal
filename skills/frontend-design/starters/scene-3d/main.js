import * as THREE from 'three';

// Replace first: STOPS (where the camera stands), then build() (what it looks at), then the two skies.
const STOPS = {
  // pos and at are world points; night runs 0 (dusk) to 1; shift moves the subject off centre, out of the words' way.
  // boat is where it lies, [x, z], for the last view.
  wide: {
    w: 1600, h: 1000, fov: 36, boat: [-.6, 126],
    stops: [
      {pos: [-30, 13, 77], at: [0, 18, 0], shift: [.2, 0], night: 0},
      {pos: [8.5, 33.2, 14.5], at: [0, 31.7, 0], shift: [.2, 0], night: .24},
      {pos: [25, 1.7, 27], at: [0, 10.5, 0], shift: [.2, 0], night: .55},
      {pos: [-6, 5, 168], at: [0, 23, 0], shift: [.19, 0], night: 1},
    ],
  },
  tall: {
    w: 900, h: 1600, fov: 56, boat: [0, 118],
    stops: [
      {pos: [-27, 14, 70], at: [0, 17, 0], shift: [0, .17], night: 0},
      {pos: [9, 33, 17], at: [0, 31.4, 0], shift: [0, .17], night: .24},
      {pos: [29, 2, 33], at: [0, 11, 0], shift: [.02, .15], night: .55},
      {pos: [-5, 6, 150], at: [0, 21, 0], shift: [0, .14], night: 1},
    ],
  },
};
const FIRST_MOMENT = 2.2; // seconds: the still picture and the first live frame are both this instant

const stage = document.querySelector('.stage');
const canvas = stage.querySelector('canvas');
const pause = document.querySelector('.pause');
const sections = [...document.querySelectorAll('.stop')];
const links = [...document.querySelectorAll('.stops a')];
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const upright = matchMedia('(max-aspect-ratio: 4/5)');
const still = new URLSearchParams(location.search).get('still');

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a)); return t * t * (3 - 2 * t); };
const colour = hex => new THREE.Color(hex);

// The same noise shapes the rock and streaks the tower every time, so the still picture stays true.
function hash(x, y, z) {
  const n = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453;
  return n - Math.floor(n);
}
function noise(x, y, z) {
  const ix = Math.floor(x), iy = Math.floor(y), iz = Math.floor(z);
  const fx = x - ix, fy = y - iy, fz = z - iz;
  const u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy), w = fz * fz * (3 - 2 * fz);
  const at = (a, b, c) => hash(ix + a, iy + b, iz + c);
  return mix(mix(mix(at(0, 0, 0), at(1, 0, 0), u), mix(at(0, 1, 0), at(1, 1, 0), u), v),
    mix(mix(at(0, 0, 1), at(1, 0, 1), u), mix(at(0, 1, 1), at(1, 1, 1), u), v), w);
}
const rough = (x, y, z) => noise(x, y, z) * .6 + noise(x * 2.3, y * 2.3, z * 2.3) * .28 + noise(x * 5.1, y * 5.1, z * 5.1) * .12;

const SKY = /* glsl */`
uniform float uNight, uTime, uMoonUp;
uniform vec3 uSun, uMoon;
uniform vec3 uHigh, uMid, uLow, uGlow, uNightHigh, uNightLow;
vec3 h23(vec2 p){vec3 q=fract(vec3(p.xyx)*vec3(.1031,.103,.0973));q+=dot(q,q.yxz+33.33);return fract((q.xxy+q.yzz)*q.zyx);}
float h21(vec2 p){p=fract(p*vec2(123.34,345.45));p+=dot(p,p+34.345);return fract(p.x*p.y);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,s=0.;for(int i=0;i<4;i++){s+=a*vn(p);p=p*2.03+7.1;a*=.5;}return s;}
// the sky without the two discs and the stars: what the far sea fades into
vec3 air(vec3 d, out float cloud){
  float h=max(d.y,0.);
  vec3 flatd=normalize(vec3(d.x,0.,d.z)+1e-5), flats=normalize(vec3(uSun.x,0.,uSun.z));
  float toward=max(dot(flatd,flats),0.);
  vec3 low=mix(uLow,uGlow,pow(toward,3.));
  vec3 dusk=mix(low,uMid,smoothstep(0.,.17,h));
  dusk=mix(dusk,uHigh,smoothstep(.12,.62,h));
  dusk+=uGlow*pow(max(dot(d,uSun),0.),24.)*.55;
  vec3 night=mix(uNightLow,uNightHigh,smoothstep(0.,.4,h));
  vec3 col=mix(dusk,night,uNight);
  // long, thin clouds, lit from underneath while the sun is still up
  vec2 q=d.xz/(h+.14);
  float c=fbm(vec2(q.x*.55,q.y*2.1)+vec2(uTime*.006,0.));
  cloud=smoothstep(.5,.82,c)*smoothstep(.015,.07,h)*(1.-smoothstep(.2,.5,h));
  vec3 lit=mix(uMid*1.15,uGlow*1.25,pow(toward,2.));
  return mix(col,mix(lit,uNightLow*.7,uNight),cloud*.8);
}
vec3 sky(vec3 d){
  float cloud;
  vec3 col=air(d,cloud);
  float above=smoothstep(-.0015,.0015,d.y);
  float s0=max(dot(d,uSun),0.);
  col+=(vec3(1.,.72,.42)*smoothstep(.99976,.99988,s0)*3.*above+vec3(1.,.5,.2)*pow(s0,900.)*.55)*(1.-uNight);
  float m=dot(d,uMoon);
  col+=vec3(.82,.88,1.)*(smoothstep(.99978,.99988,m)*1.5*above+pow(max(m,0.),900.)*.22)*uMoonUp;
  // a grid wrapped round the sky, one star at most in a cell, thrown anywhere in it so that none line up
  vec2 g=vec2((atan(d.z,d.x)/6.2831853+.5)*1445.,d.y*230.);
  vec3 r=h23(floor(g));
  float wide=sqrt(max(1.-d.y*d.y,.04));
  float spot=1.-smoothstep(.0004,.0017,length((fract(g)-.3-.4*r.xy)*vec2(.0043482*wide,.0043478/wide)));
  float s=(r.z-.985)/.015;
  col+=vec3(.85,.9,1.)*step(0.,s)*(.45+.55*s)*spot*(.7+.3*sin(uTime*2.+r.x*90.))*uNight*smoothstep(.03,.2,d.y)*(1.-cloud);
  return col;
}`;

const WAVES = /* glsl */`
// height and slope of four crossing swells; xy is slope, z is height
vec3 swell(vec2 p, float t){
  vec3 r=vec3(0.);
  const vec4 W[4]=vec4[4](vec4(.92,.39,21.,.3),vec4(.55,-.83,12.,.17),vec4(-.2,.98,6.3,.07),vec4(.99,.1,3.4,.035));
  for(int i=0;i<4;i++){
    vec4 w=W[i]; vec2 dir=normalize(w.xy); float k=6.2831/w.z;
    float ph=dot(dir,p)*k+t*sqrt(9.8*k);
    r.z+=w.w*sin(ph); r.xy+=dir*k*w.w*cos(ph);
  }
  return r;
}`;

function skyUniforms() {
  return {
    uNight: {value: 0}, uTime: {value: FIRST_MOMENT}, uMoonUp: {value: 0},
    uSun: {value: new THREE.Vector3()}, uMoon: {value: new THREE.Vector3()},
    uHigh: {value: colour('#163f5c')}, uMid: {value: colour('#5f939b')}, uLow: {value: colour('#e99c6c')},
    uGlow: {value: colour('#ffc267')}, uNightHigh: {value: colour('#030b16')}, uNightLow: {value: colour('#163b55')},
  };
}

function seaGeometry() {
  // Rings that widen with distance: fine water near the rock, cheap water at the horizon.
  const rings = 150, around = 240, pos = [], index = [];
  for (let i = 0; i <= rings; i++) {
    const r = i === 0 ? 0 : 6 * Math.pow(900 / 6, (i - 1) / (rings - 1));
    for (let j = 0; j <= around; j++) {
      const a = j / around * Math.PI * 2;
      pos.push(Math.cos(a) * r, 0, Math.sin(a) * r);
    }
  }
  for (let i = 0; i < rings; i++) for (let j = 0; j < around; j++) {
    const a = i * (around + 1) + j, b = a + around + 1;
    index.push(a, a + 1, b, a + 1, b + 1, b);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(index);
  return g;
}

function sea(uniforms) {
  const material = new THREE.ShaderMaterial({
    uniforms,
    vertexShader: /* glsl */`
      uniform float uTime;
      varying vec3 vWorld;
      ${WAVES}
      void main(){
        vec3 p=position;
        float far=1.-smoothstep(90.,420.,length(p.xz));
        p.y=swell(p.xz,uTime).z*far;
        vWorld=p;
        gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
      }`,
    fragmentShader: /* glsl */`
      varying vec3 vWorld;
      uniform vec3 uDeep, uNightDeep, uLamp;
      uniform float uFlash;
      ${SKY}
      ${WAVES}
      void main(){
        vec3 toEye=cameraPosition-vWorld; float dist=length(toEye); vec3 v=toEye/dist;
        vec3 w=swell(vWorld.xz,uTime);
        float fade=1./(1.+dist*.012);
        vec2 p=vWorld.xz;
        vec2 rip=vec2(fbm(p*.9+uTime*.55)-fbm(p*.9+vec2(5.2,1.3)-uTime*.45),
                      fbm(p*.9+vec2(9.1,4.7)+uTime*.5)-fbm(p*.9+vec2(2.8,8.3)-uTime*.4));
        vec2 big=vec2(fbm(p*.17-uTime*.1)-.47,fbm(p*.17+31.+uTime*.12)-.47);
        vec3 n=normalize(vec3(-w.x*fade-rip.x*.55*fade-big.x*.16,1.,-w.y*fade-rip.y*.55*fade-big.y*.16));
        vec3 r=reflect(-v,n); r.y=abs(r.y)+.012; r=normalize(r);
        float f=.025+.975*pow(1.-max(dot(n,v),0.),4.);
        vec3 deep=mix(uDeep,uNightDeep,uNight);
        deep+=vec3(.0,.055,.05)*max(w.z,0.)*(1.-uNight);
        vec3 col=mix(deep,sky(r),f);
        col+=vec3(1.,.66,.36)*pow(max(dot(r,uSun),0.),260.)*5.*(1.-uNight)*smoothstep(-.02,.02,uSun.y);
        col+=vec3(.7,.8,1.)*pow(max(dot(r,uMoon),0.),300.)*2.4*uMoonUp;
        vec3 l=normalize(uLamp-vWorld);
        col+=vec3(1.,.68,.32)*pow(max(dot(r,l),0.),120.)*(.5*uNight+2.2*uFlash)*smoothstep(12.,40.,length(p));
        // surf against the rock
        float d=length(p/vec2(16.6,13.8));
        float n1=fbm(p*.75+vec2(uTime*.35,-uTime*.2));
        float ring=smoothstep(1.34,1.02,d+(n1-.5)*.55);
        float line=smoothstep(.55,.95,sin(d*24.-uTime*1.7+n1*7.))*smoothstep(1.75,1.15,d);
        float foam=clamp(ring*smoothstep(.32,.68,n1)*1.5+line*smoothstep(.45,.7,n1)*.55,0.,1.);
        col=mix(col,mix(vec3(.82,.72,.64),vec3(.13,.19,.26),uNight),foam);
        float fog=1.-exp(-pow(dist/520.,1.6));
        float cloud;
        col=mix(col,air(normalize(vec3(-v.x,.004,-v.z)),cloud),fog);
        gl_FragColor=vec4(col,1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(seaGeometry(), material);
  mesh.frustumCulled = false;
  return mesh;
}

function rock(sx, sy, sz, detail, seed, top = 99) {
  const g = new THREE.IcosahedronGeometry(1, detail);
  const p = g.attributes.position, v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i).normalize();
    const n = rough(v.x * 2.1 + seed, v.y * 2.1, v.z * 2.1);
    const ridge = 1 - Math.abs(noise(v.x * 4.5 + seed, v.y * 9, v.z * 4.5) - .5) * 2;
    const r = .68 + n * .62 + ridge * ridge * .1;
    v.set(v.x * r * sx, v.y * r * sy, v.z * r * sz);
    if (v.y > top) v.y = top + (v.y - top) * .12;
    p.setXYZ(i, v.x, v.y, v.z);
  }
  g.computeVertexNormals();
  const colours = new Float32Array(p.count * 3), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  const wet = colour('#1d2426'), weed = colour('#46432c'), stone = colour('#7d6655'), pale = colour('#9a8370'), turf = colour('#6d7440');
  for (let i = 0; i < p.count; i += 3) {
    a.fromBufferAttribute(p, i); b.fromBufferAttribute(p, i + 1); c.fromBufferAttribute(p, i + 2);
    const mid = a.clone().add(b).add(c).divideScalar(3);
    const flat = b.clone().sub(a).cross(c.clone().sub(a)).normalize().y;
    const grain = noise(mid.x * .7, mid.y * 1.9, mid.z * .7);
    let paint = stone.clone().lerp(pale, smooth(.35, .75, grain));
    if (mid.y < 2.1) paint = weed.clone().lerp(stone, smooth(1.1, 2.1, mid.y));
    if (mid.y < 1.05) paint = wet.clone();
    if (flat > .84 && mid.y > top - 1.2) paint = turf.clone().lerp(stone, smooth(.55, .8, grain));
    paint.multiplyScalar(.85 + hash(mid.x, mid.y, mid.z) * .3);
    for (let k = 0; k < 3; k++) paint.toArray(colours, (i + k) * 3);
  }
  g.setAttribute('color', new THREE.BufferAttribute(colours, 3));
  const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({vertexColors: true, flatShading: true, roughness: .93}));
  mesh.castShadow = mesh.receiveShadow = true;
  return mesh;
}

function towerSkin() {
  const c = document.createElement('canvas');
  c.width = 1024; c.height = 2048;
  const g = c.getContext('2d');
  g.fillStyle = '#efe4cf';
  g.fillRect(0, 0, 1024, 2048);
  g.fillStyle = '#a93426';
  for (const [from, to] of [[.2, .38], [.6, .78]]) g.fillRect(0, (1 - to) * 2048, 1024, (to - from) * 2048);
  // stone courses and joints
  for (let row = 0; row < 48; row++) {
    const y = row * 2048 / 48;
    g.fillStyle = 'rgba(60,35,25,.22)';
    g.fillRect(0, y, 1024, 2);
    for (let col = 0; col < 12; col++) g.fillRect((col + (row % 2) * .5) * 1024 / 12, y, 2, 2048 / 48);
    for (let col = 0; col < 13; col++) {
      const n = hash(row, col, 3);
      g.fillStyle = n > .5 ? `rgba(255,245,225,${(n - .5) * .14})` : `rgba(50,30,20,${(.5 - n) * .14})`;
      g.fillRect((col - (row % 2) * .5) * 1024 / 12, y + 2, 1024 / 12 - 2, 2048 / 48 - 2);
    }
  }
  // weather runs down from the gallery and salt climbs from the sea
  for (let i = 0; i < 190; i++) {
    const x = hash(i, 1, 1) * 1024, from = hash(i, 2, 2) < .5 ? 0 : hash(i, 3, 3) * 1400, len = 80 + hash(i, 4, 4) * 420;
    const run = g.createLinearGradient(0, from, 0, from + len);
    run.addColorStop(0, 'rgba(74,58,44,.2)');
    run.addColorStop(1, 'rgba(74,58,44,0)');
    g.fillStyle = run;
    g.fillRect(x, from, 2 + hash(i, 5, 5) * 7, len);
  }
  const salt = g.createLinearGradient(0, 1700, 0, 2048);
  salt.addColorStop(0, 'rgba(70,68,52,0)');
  salt.addColorStop(1, 'rgba(70,68,52,.55)');
  g.fillStyle = salt;
  g.fillRect(0, 1700, 1024, 348);
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  return map;
}

function glow(stops) {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  stops.forEach(([at, paint]) => r.addColorStop(at, paint));
  g.fillStyle = r;
  g.fillRect(0, 0, 128, 128);
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

function build(renderer) {
  const scene = new THREE.Scene();
  const uniforms = {...skyUniforms(), uDeep: {value: colour('#0a3440')}, uNightDeep: {value: colour('#020d16')},
    uLamp: {value: new THREE.Vector3(0, 31.6, 0)}, uFlash: {value: 0}};
  const skyMaterial = new THREE.ShaderMaterial({
    uniforms, side: THREE.BackSide, depthWrite: false,
    vertexShader: 'varying vec3 vWorld; void main(){vWorld=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vWorld,1.);}',
    fragmentShader: `varying vec3 vWorld; ${SKY} void main(){gl_FragColor=vec4(sky(normalize(vWorld-cameraPosition)),1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1400, 48, 24), skyMaterial);
  scene.add(dome, sea(uniforms));

  // The materials are lit by the very sky they stand under.
  uniforms.uSun.value.set(.285, .04, -.958).normalize();
  const around = new THREE.Scene();
  around.add(new THREE.Mesh(dome.geometry, skyMaterial));
  let skylight;
  // It lives only on the graphics card, so it is made again whenever a lost context comes back.
  function reflect() {
    const hour = [uniforms.uNight.value, uniforms.uMoonUp.value, uniforms.uSun.value.y];
    uniforms.uNight.value = uniforms.uMoonUp.value = 0;
    uniforms.uSun.value.set(.285, .04, -.958).normalize();
    skylight?.dispose();
    const pmrem = new THREE.PMREMGenerator(renderer);
    skylight = pmrem.fromScene(around, .02, 1, 2000);
    scene.environment = skylight.texture;
    pmrem.dispose();
    [uniforms.uNight.value, uniforms.uMoonUp.value, uniforms.uSun.value.y] = hour;
  }
  reflect();

  const key = new THREE.DirectionalLight('#ffb470', 3.4);
  key.position.set(-70, 24, 26);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, {left: -34, right: 34, top: 42, bottom: -16, near: 20, far: 160});
  key.shadow.bias = -.0004;
  key.shadow.normalBias = .06;
  const fill = new THREE.HemisphereLight('#a9cfdc', '#33231e', .55);
  scene.add(key, fill);

  const std = (hex, more = {}) => new THREE.MeshStandardMaterial({color: hex, roughness: .8, ...more});
  const put = (geometry, material, x, y, z, parent = scene) => {
    const m = new THREE.Mesh(geometry, material);
    m.position.set(x, y, z);
    m.castShadow = m.receiveShadow = true;
    parent.add(m);
    return m;
  };

  const island = rock(16, 7.2, 13.2, 38, 3.1, 4.7);
  scene.add(island);
  [[-22, 8, 3.6, 2.6], [-17, -12, 2.4, 3], [21, 7, 4.4, 3.2], [25, 1, 2, 2.2], [-9, 17, 2.2, 1.8], [13, 16, 3, 2.4], [-30, -2, 1.6, 1.5]]
    .forEach(([x, z, r, h], i) => {
      const s = rock(r, h, r * .8, 6, i * 7.7);
      s.position.set(x, -.3, z);
      scene.add(s);
    });

  // tower
  const radius = t => 2.3 + 1.95 * Math.pow(1 - t, 2.4);
  const profile = [];
  for (let i = 0; i <= 40; i++) profile.push(new THREE.Vector2(radius(i / 40), i / 40 * 25));
  put(new THREE.LatheGeometry(profile, 96), std('#ffffff', {map: towerSkin(), roughness: .86}), 0, 4.2, 0);
  const iron = std('#1c2a30', {roughness: .5, metalness: .65});
  const stone = std('#d8c9b0');
  const windows = [];
  const face = -.3; // radians round the tower, toward the first view
  [[.14, 0], [.3, .5], [.5, -.1], [.7, .45]].forEach(([t, turn], i) => {
    const a = face + turn, r = radius(t) - .06, y = 4.2 + t * 25;
    const frame = new THREE.Group();
    frame.position.set(Math.sin(a) * r, y, Math.cos(a) * r);
    frame.rotation.y = a;
    scene.add(frame);
    const pane = std('#15222a', {roughness: .2, metalness: .3, emissive: '#ffb257', emissiveIntensity: 0});
    put(new THREE.BoxGeometry(.62, .95, .24), pane, 0, 0, .04, frame);
    put(new THREE.CylinderGeometry(.31, .31, .24, 20, 1, false, Math.PI / 2, Math.PI).rotateX(-Math.PI / 2), pane, 0, .475, .04, frame);
    put(new THREE.BoxGeometry(.9, .14, .36), stone, 0, -.55, .08, frame);
    if (i !== 2) windows.push(pane);
  });
  const door = new THREE.Group();
  door.position.set(Math.sin(face) * 4.1, 5.6, Math.cos(face) * 4.1);
  door.rotation.y = face;
  put(new THREE.BoxGeometry(1.25, 2.3, .4), std('#1f4a50'), 0, 0, 0, door);
  put(new THREE.BoxGeometry(1.7, .26, .6), stone, 0, 1.28, .05, door);
  scene.add(door);

  // gallery
  put(new THREE.CylinderGeometry(3.15, 2.36, .9, 64), stone, 0, 28.75, 0);
  put(new THREE.CylinderGeometry(3.35, 3.35, .34, 64), iron, 0, 29.35, 0);
  const post = new THREE.CylinderGeometry(.045, .045, 1.15, 6);
  for (let i = 0; i < 30; i++) {
    const a = i / 30 * Math.PI * 2;
    put(post, iron, Math.sin(a) * 3.2, 30.05, Math.cos(a) * 3.2);
  }
  for (const y of [30.15, 30.62]) put(new THREE.TorusGeometry(3.2, .055, 6, 90).rotateX(Math.PI / 2), iron, 0, y, 0);

  // lantern room
  put(new THREE.CylinderGeometry(2.14, 2.14, .75, 48), std('#8e2d22', {roughness: .6}), 0, 29.85, 0);
  const bar = new THREE.BoxGeometry(.09, 2.85, .09);
  for (let i = 0; i < 12; i++) {
    const a = (i + .5) / 12 * Math.PI * 2;
    put(bar, iron, Math.sin(a) * 2.02, 31.65, Math.cos(a) * 2.02);
  }
  for (const y of [30.25, 33.05]) put(new THREE.TorusGeometry(2.04, .1, 8, 72).rotateX(Math.PI / 2), iron, 0, y, 0);
  const glass = new THREE.Mesh(new THREE.CylinderGeometry(2, 2, 2.8, 48, 1, true),
    new THREE.MeshPhysicalMaterial({color: '#bfe3e0', transparent: true, opacity: .09, roughness: .03, envMapIntensity: 2.4, side: THREE.DoubleSide, depthWrite: false}));
  glass.position.y = 31.65;
  scene.add(glass);
  const roof = [[2.42, 0], [2.3, .2], [1.85, .72], [1.15, 1.25], [.5, 1.52], [.28, 1.8], [0, 1.86]].map(([x, y]) => new THREE.Vector2(x, y));
  const verdigris = std('#3f7d70', {roughness: .42, metalness: .55});
  put(new THREE.LatheGeometry(roof, 48), verdigris, 0, 33.08, 0);
  put(new THREE.SphereGeometry(.34, 24, 16), verdigris, 0, 35.2, 0);
  put(new THREE.CylinderGeometry(.04, .06, 1.5, 8), iron, 0, 36.1, 0);
  put(new THREE.BoxGeometry(1.3, .06, .05), iron, 0, 36.5, 0);
  put(new THREE.ConeGeometry(.17, .42, 4).rotateZ(-Math.PI / 2), iron, .82, 36.5, 0);

  // the lens: rings of glass, with three bull's-eyes close together, so the light flashes in threes
  const lens = new THREE.Group();
  lens.position.y = 31.65;
  scene.add(lens);
  const crystal = new THREE.MeshPhysicalMaterial({color: '#cfeee4', metalness: .45, roughness: .06, envMapIntensity: 2.6,
    emissive: '#ffae52', emissiveIntensity: .1, transparent: true, opacity: .78});
  for (let i = -6; i <= 6; i++) {
    const y = i * .178, r = 1.16 * Math.sqrt(1 - (y / 1.42) ** 2);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(r, .056, 8, 64).rotateX(Math.PI / 2), crystal);
    ring.position.y = y;
    lens.add(ring);
  }
  const brass = std('#b98a45', {metalness: .85, roughness: .3});
  for (let i = 0; i < 6; i++) {
    const a = i / 6 * Math.PI * 2 + .2;
    put(new THREE.CylinderGeometry(.028, .028, 2.35, 6), brass, Math.sin(a) * 1.19, 0, Math.cos(a) * 1.19, lens);
  }
  put(new THREE.CylinderGeometry(.75, .95, .28, 32), brass, 0, -1.3, 0, lens);
  put(new THREE.CylinderGeometry(.34, .6, .24, 32), brass, 0, 1.24, 0, lens);
  const panels = [0, .78, 1.56];
  for (const a of panels) {
    const eye = new THREE.Group();
    eye.position.set(Math.sin(a) * 1.2, 0, Math.cos(a) * 1.2);
    eye.rotation.y = a;
    [.13, .27, .42].forEach((r, i) => {
      const t = new THREE.Mesh(new THREE.TorusGeometry(r, .05, 8, 40), crystal);
      t.position.z = .1 - i * .04;
      eye.add(t);
    });
    lens.add(eye);
  }
  const flame = new THREE.Mesh(new THREE.SphereGeometry(.3, 20, 14), new THREE.MeshBasicMaterial({color: new THREE.Color(5, 3.4, 1.7)}));
  flame.position.y = 31.65;
  const sprite = (map, size) => {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({map, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending}));
    s.scale.setScalar(size);
    s.position.y = 31.65;
    scene.add(s);
    return s;
  };
  const halo = sprite(glow([[0, 'rgba(255,214,150,.85)'], [.25, 'rgba(255,170,80,.28)'], [1, 'rgba(255,150,60,0)']]), 5);
  const flare = sprite(glow([[0, 'rgba(255,248,230,1)'], [.08, 'rgba(255,224,170,.8)'], [.4, 'rgba(255,170,90,.12)'], [1, 'rgba(255,160,70,0)']]), 1);
  flare.material.depthTest = false;
  scene.add(flame);
  const lampLight = new THREE.PointLight('#ffbd6a', 20, 40, 1.6);
  lampLight.position.set(0, 31.65, 0);
  scene.add(lampLight);

  const beamMaterial = new THREE.ShaderMaterial({
    uniforms: {uPower: {value: 0}}, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: 'varying vec3 vN,vV; varying float vA; void main(){vec4 m=modelViewMatrix*vec4(position,1.); vN=normalMatrix*normal; vV=-m.xyz; vA=uv.y; gl_Position=projectionMatrix*m;}',
    fragmentShader: `uniform float uPower; varying vec3 vN,vV; varying float vA;
      void main(){float edge=pow(abs(dot(normalize(vN),normalize(vV))),2.4);
        gl_FragColor=vec4(vec3(1.,.82,.55)*uPower*edge*pow(vA,2.1),1.);
        #include <colorspace_fragment>
      }`,
  });
  const beams = new THREE.Group();
  beams.position.y = 31.65;
  const cone = new THREE.ConeGeometry(4.2, 90, 40, 1, true).translate(0, -45, 0).rotateX(-Math.PI / 2);
  for (const a of panels) {
    const b = new THREE.Mesh(cone, beamMaterial);
    b.rotation.y = a;
    beams.add(b);
  }
  scene.add(beams);

  // keeper's house
  const house = new THREE.Group();
  house.position.set(8.4, 4.5, .8);
  house.rotation.y = -.12;
  scene.add(house);
  put(new THREE.BoxGeometry(5.6, 2.9, 3.8), std('#e8dac0'), 0, 1.45, 0, house);
  const gable = new THREE.Shape().moveTo(-2.25, 0).lineTo(2.25, 0).lineTo(0, 1.75);
  put(new THREE.ExtrudeGeometry(gable, {depth: 6, bevelEnabled: false}).translate(0, 0, -3).rotateY(Math.PI / 2), std('#2b464e', {roughness: .65}), 0, 2.85, 0, house);
  put(new THREE.BoxGeometry(.6, 1.5, .6), std('#9a4533'), 1.8, 4.2, 0, house);
  const hearth = std('#3a2a1c', {emissive: '#ffad4d', emissiveIntensity: 1.6});
  for (const x of [-1.8, -.5, 1.7]) put(new THREE.BoxGeometry(.62, .8, .08), hearth, x, 1.55, 1.92, house);
  put(new THREE.BoxGeometry(.85, 1.7, .08), std('#8e2d22'), .65, .9, 1.92, house);
  const window = new THREE.PointLight('#ffad4d', 5, 14, 1.6);
  window.position.set(8, 6, 4);
  scene.add(window);
  // a low wall along the edge of the turf
  for (let i = 0; i < 16; i++) {
    const a = -.9 + i * .13;
    const s = put(new THREE.BoxGeometry(1.15, .55 + hash(i, 9, 9) * .25, .5), std('#8d7a68', {flatShading: true}), Math.sin(a) * 11.2, 4.85, Math.cos(a) * 8.4);
    s.rotation.y = a;
  }

  // gulls, circling well behind the tower: the camera never gets near enough to show how simple they are
  const feather = std('#4a4a48', {side: THREE.DoubleSide, roughness: .9});
  const wing = side => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, .22, side * .75, .06, 0, 0, 0, -.2, side * .75, .06, 0, side * 1.35, -.02, -.3, 0, 0, -.2], 3));
    g.computeVertexNormals();
    return new THREE.Mesh(g, feather);
  };
  const gulls = Array.from({length: 7}, (_, i) => {
    const bird = new THREE.Group(), l = wing(-1), r = wing(1);
    bird.add(l, r);
    scene.add(bird);
    return {bird, l, r, r0: 10 + hash(i, 1, 8) * 12, y: 22 + hash(i, 2, 8) * 18, a: hash(i, 3, 8) * 6.28, speed: .11 + hash(i, 4, 8) * .09};
  });

  // a boat far out: the last view is what its sailor sees
  const boat = new THREE.Group();
  const tar = std('#14222b', {roughness: .7});
  const hull = new THREE.Shape().moveTo(-3.2, .9).quadraticCurveTo(-2.4, -.5, 0, -.55).quadraticCurveTo(2.6, -.45, 3.6, 1.15).lineTo(-3.2, .9);
  put(new THREE.ExtrudeGeometry(hull, {depth: 1.6, bevelEnabled: true, bevelSize: .12, bevelThickness: .12, bevelSegments: 2}).translate(0, 0, -.8), tar, 0, .1, 0, boat);
  put(new THREE.CylinderGeometry(.06, .09, 6.2, 8), tar, .3, 3.8, 0, boat);
  const sail = new THREE.Shape().moveTo(0, 0).quadraticCurveTo(-1.2, 2.2, -.05, 5).lineTo(-2.7, .25);
  put(new THREE.ShapeGeometry(sail), std('#d9ccb4', {side: THREE.DoubleSide, emissive: '#2a2a30'}), .2, 1.5, 0, boat);
  put(new THREE.SphereGeometry(.13, 10, 8), new THREE.MeshBasicMaterial({color: new THREE.Color(5, 3, 1.3)}), .3, 6.95, 0, boat);
  boat.rotation.y = .25;
  boat.scale.setScalar(.8);
  scene.add(boat);

  const sunColour = colour('#ffb470'), moonColour = colour('#8fb2ff');
  const from = new THREE.Vector3(-70, 24, 26), to = new THREE.Vector3(44, 40, -20);
  const eye = new THREE.Vector3();

  return {
    scene,
    reflect,
    // Everything that changes is a function of the hour and of the clock, never of what came before.
    set(night, t, camera, [boatX, boatZ]) {
      uniforms.uNight.value = night;
      uniforms.uTime.value = t;
      uniforms.uSun.value.set(.285, mix(.04, -.11, night), -.958).normalize();
      // the moon comes up from behind the sea, and only once the sun has gone
      const rise = smooth(.6, 1, night);
      uniforms.uMoon.value.set(.21, mix(-.04, .19, rise), -.96).normalize();
      uniforms.uMoonUp.value = smooth(0, .3, rise);
      key.color.copy(sunColour).lerp(moonColour, night);
      key.intensity = mix(3.4, .75, night);
      key.position.copy(from).lerp(to, smooth(.5, 1, night));
      fill.intensity = mix(.55, .22, night);
      scene.environmentIntensity = mix(.85, .2, night);
      windows.forEach((w, i) => (w.emissiveIntensity = smooth(.15 + i * .12, .4 + i * .12, night) * 2.4));
      hearth.emissiveIntensity = 1.3 + night * 1.5 + Math.sin(t * 9) * .08;
      window.intensity = 3 + night * 14;
      const turn = t * Math.PI * 2 / 9;
      lens.rotation.y = beams.rotation.y = turn;
      crystal.emissiveIntensity = .08 + night * .5;
      eye.copy(camera.position).sub(lens.position);
      const away = eye.length(), heading = Math.atan2(eye.x, eye.z);
      const flash = panels.reduce((sum, a) => sum + Math.pow(Math.max(Math.cos(a + turn - heading), 0), 130), 0);
      flare.scale.setScalar(away * (.03 + .24 * flash));
      flare.material.opacity = smooth(20, 45, away) * Math.min(1, flash * 1.1) * mix(.55, 1, night);
      uniforms.uFlash.value = flash * night;
      halo.scale.setScalar(mix(4.5, 11, night));
      lampLight.intensity = 14 + night * 55;
      beamMaterial.uniforms.uPower.value = .03 + .42 * smooth(.1, .9, night);
      // Close to the lamp the beam sweeps behind the words, so it burns lower there.
      beamMaterial.uniforms.uPower.value *= mix(.4, 1, smooth(16, 40, away));
      gulls.forEach(({bird, l, r, r0, y, a, speed}) => {
        const at = a + t * speed;
        bird.position.set(23 + Math.sin(at) * r0, y + Math.sin(at * 3) * .8, -70 + Math.cos(at) * r0);
        bird.rotation.y = at + Math.PI / 2;
        const beat = Math.sin(t * 3.1 + a * 9) * .45;
        l.rotation.z = -beat;
        r.rotation.z = beat;
        bird.scale.setScalar(1.7 * (1 - smooth(.3, .6, night)));
      });
      // The camera pulls back through the boat's own water, so the boat sails in from the side once it is past.
      boat.position.set(boatX + (1 - smooth(.9, 1, night)) * 40, Math.sin(t * 1.1) * .16, boatZ);
      boat.rotation.z = Math.sin(t * .8) * .04;
    },
  };
}

function open() {
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true, powerPreference: 'high-performance'});
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const camera = new THREE.PerspectiveCamera(36, 1.6, .5, 4000);
  const world = build(renderer);

  const a = new THREE.Vector3(), b = new THREE.Vector3(), target = new THREE.Vector3();
  let width = 0, height = 0, shape = upright.matches ? 'tall' : 'wide';

  // The frame is laid over the canvas the way object-fit: cover lays the still picture over the stage, so the
  // two match at every size.
  function draw(p, t) {
    const ref = STOPS[shape], i = Math.min(ref.stops.length - 2, Math.floor(p)), f = smooth(.1, .9, p - i);
    const from = ref.stops[i], to = ref.stops[i + 1];
    camera.position.copy(a.fromArray(from.pos)).lerp(b.fromArray(to.pos), f);
    camera.position.y += Math.sin(f * Math.PI) * (i === 0 ? 3 : 0);
    target.copy(a.fromArray(from.at)).lerp(b.fromArray(to.at), f);
    camera.lookAt(target);
    const cover = Math.max(width / ref.w, height / ref.h), fw = ref.w * cover, fh = ref.h * cover;
    camera.fov = ref.fov;
    camera.aspect = ref.w / ref.h;
    camera.setViewOffset(fw, fh, (fw - width) / 2 - mix(from.shift[0], to.shift[0], f) * fw,
      (fh - height) / 2 + mix(from.shift[1], to.shift[1], f) * fh, width, height);
    world.set(mix(from.night, to.night, f), t, camera, ref.boat);
    renderer.render(world.scene, camera);
  }

  if (still) {
    shape = still === 'tall' ? 'tall' : 'wide';
    ({w: width, h: height} = STOPS[shape]);
    renderer.setSize(width, height, false);
    draw(0, FIRST_MOMENT);
    window.still = canvas.toDataURL('image/webp', .84);
    return;
  }

  let shown = null, time = FIRST_MOMENT, last = 0, asked = 0, frames = 0, near = true, lost = false, paused = false;

  function progress() {
    const mid = innerHeight / 2;
    const centres = sections.map(s => { const r = s.getBoundingClientRect(); return r.top + Math.min(r.height, innerHeight) / 2 - mid; });
    if (centres[0] >= 0) return 0;
    for (let i = 0; i < centres.length - 1; i++) {
      if (centres[i + 1] > 0) return i + -centres[i] / (centres[i + 1] - centres[i]);
    }
    return centres.length - 1;
  }

  const words = document.querySelectorAll('.say > *'), range = document.createRange();
  function makeWay() {
    const b = pause.getBoundingClientRect();
    pause.classList.toggle('under', [...words].some(el => {
      range.selectNodeContents(el);
      return [...range.getClientRects()].some(r => r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top);
    }));
  }

  function tick(now) {
    asked = 0;
    if (lost || !near || document.hidden) return;
    const dt = last ? Math.min(.1, (now - last) / 1000) : 0;
    last = now;
    const goal = calm.matches ? Math.round(progress()) : progress();
    shown = shown === null || calm.matches ? goal : shown + (goal - shown) * (1 - Math.exp(-dt / .16));
    if (Math.abs(goal - shown) < .001) shown = goal;
    const moving = !calm.matches && !paused;
    if (moving) time += dt;
    draw(shown, time);
    canvas.dataset.frames = ++frames;
    links.forEach((link, i) => i === Math.round(shown) ? link.setAttribute('aria-current', 'step') : link.removeAttribute('aria-current'));
    if (moving || shown !== goal) ask();
  }
  function ask() {
    if (!asked) asked = requestAnimationFrame(tick);
  }
  function wake() {
    last = 0;
    pause.hidden = lost || calm.matches;
    makeWay();
    ask();
  }
  function size() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    shape = upright.matches ? 'tall' : 'wide';
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(width, height, false);
    if (shown !== null) draw(shown, time);
    makeWay();
    ask();
  }

  // Without .live the still stays with the first words, so it is never seen beside the night's.
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    lost = true;
    stage.classList.remove('live');
    pause.hidden = true;
    links.forEach(link => link.removeAttribute('aria-current'));
  });
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false;
    world.reflect();
    shown = calm.matches ? Math.round(progress()) : progress();
    size();
    stage.classList.add('live');
    wake();
  });
  pause.addEventListener('click', () => {
    paused = !paused;
    pause.textContent = paused ? 'Move the sea' : 'Pause the sea';
    wake();
  });
  size();
  shown = calm.matches ? Math.round(progress()) : progress();
  draw(shown, time);
  stage.classList.add('live');
  wake();

  new ResizeObserver(size).observe(canvas);
  new IntersectionObserver(([e]) => { near = e.isIntersecting; if (near) wake(); }).observe(stage);
  addEventListener('scroll', () => { makeWay(); ask(); }, {passive: true});
  document.addEventListener('visibilitychange', wake);
  calm.addEventListener('change', wake);
}

document.documentElement.classList.add('js');
const footer = document.querySelector('footer'), nav = document.querySelector('.stops');
new IntersectionObserver(([e]) => [nav, pause].forEach(el => el.classList.toggle('gone', e.isIntersecting)), {rootMargin: '0px 0px -40% 0px'}).observe(footer);
try {
  open();
} catch (error) {
  document.documentElement.classList.add('no-walk');
  console.warn('The live scene could not start, so the page keeps its still picture.', error.message);
}
