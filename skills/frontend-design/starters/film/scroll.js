// Scroll chooses the moment of the film. The video is never played, only sought, so it runs backwards as well.
const MOMENTS = [0, 5.9, 8.9, 11, 13.6, 18]; // seconds, one for each chapter
const STILLS = [0, 1, 2, 3, 4, 0].map(i => `still-${i}.webp`);
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const chapters = [...document.querySelectorAll('.chapter')];
const stage = document.querySelector('.stage'), screen = stage.querySelector('.screen');
const still = screen.querySelector('.still'), video = screen.querySelector('video');

// Which chapter is being read, as a number that runs smoothly from one to the next.
function reading() {
  const upright = matchMedia('(max-aspect-ratio: 1/1)').matches;
  const top = upright ? stage.getBoundingClientRect().height : 0;
  const line = top + (innerHeight - top) * (upright ? .2 : .5);
  const at = chapters.map(c => {
    const box = c.getBoundingClientRect();
    return box.top + (upright ? 0 : box.height / 2) - line;
  });
  if (at[0] >= 0) return 0;
  for (let i = 0; i < at.length - 1; i++) if (at[i + 1] > 0) return i + -at[i] / (at[i + 1] - at[i]);
  return at.length - 1;
}

let ready = false, loading = false, shown = null, asked = 0, last = 0, chapter = 0;

function tick(now) {
  asked = 0;
  const p = reading();
  const film = ready && !calm.matches;
  screen.classList.toggle('playing', film);
  if (!film) {
    const nearest = Math.round(p);
    if (nearest !== chapter) still.src = STILLS[chapter = nearest];
    return;
  }
  const i = Math.min(MOMENTS.length - 2, Math.floor(p)), f = clamp((p - i - .08) / .84);
  const goal = MOMENTS[i] + (MOMENTS[i + 1] - MOMENTS[i]) * f;
  shown = shown === null ? goal : shown + (goal - shown) * (1 - Math.exp(-clamp(now - last, 0, 100) / 110));
  last = now;
  if (Math.abs(goal - shown) < .02) shown = goal;
  const time = Math.min(shown, video.duration - .04);
  // One seek at a time: the decoder is never asked for a new frame while it is finding the last.
  if (!video.seeking && Math.abs(video.currentTime - time) > .02) video.currentTime = time;
  if (shown !== goal || video.seeking) ask();
}
function ask() {
  if (!asked) asked = requestAnimationFrame(tick);
}

// The film is fetched whole, so that seeking never depends on the server answering byte ranges.
async function load() {
  if (loading || calm.matches) return;
  loading = true;
  try {
    const answer = await fetch('film.mp4');
    if (!answer.ok) throw new Error(`film.mp4 answered ${answer.status}`);
    video.src = URL.createObjectURL(await answer.blob());
    await new Promise((done, failed) => {
      video.addEventListener('loadeddata', done, {once: true});
      video.addEventListener('error', () => failed(new Error('the film could not be decoded')), {once: true});
      video.load();
    });
    // iOS paints nothing for a video that has never played.
    await video.play().then(() => video.pause(), () => {});
    ready = true;
    ask();
  } catch (error) {
    console.warn('The page keeps its stills.', error.message);
  }
}

document.documentElement.classList.add('js');
addEventListener('scroll', ask, {passive: true});
addEventListener('resize', ask);
video.addEventListener('seeked', ask);
calm.addEventListener('change', () => { chapter = -1; load(); ask(); });
if (document.readyState === 'complete') load();
else addEventListener('load', load);
ask();
