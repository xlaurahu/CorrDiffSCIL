// CorrDiff NIM Guide: copy buttons, image-sequence players, table-of-contents highlight.
// Source: website/static/site.js (copied to docs/ by build.py).

const PLAY = '<svg viewBox="0 0 16 16"><path d="M4 2.5v11l9-5.5z"/></svg>';
const PAUSE = '<svg viewBox="0 0 16 16"><path d="M4 2h3v12H4zM9 2h3v12H9z"/></svg>';

// ---- copy buttons on code blocks
document.querySelectorAll(".highlight").forEach((block) => {
  const btn = document.createElement("button");
  btn.className = "copy-btn";
  btn.type = "button";
  btn.textContent = "Copy";
  btn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(block.querySelector("pre").innerText);
      btn.textContent = "Copied";
    } catch {
      btn.textContent = "Press Ctrl+C";
    }
    setTimeout(() => (btn.textContent = "Copy"), 1600);
  });
  block.appendChild(btn);
});

// ---- image-sequence players (Hurricane Helene animation, hourly precipitation)
document.querySelectorAll(".player").forEach((el) => {
  const src = el.dataset.src;
  const vars = el.dataset.vars.split(",").map((p) => p.split(":"));
  const frames = el.dataset.frames.split(",");
  const labels = el.dataset.labels.split("|");
  const interval = Number(el.dataset.interval) || 1100;
  const img = el.querySelector("img");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let v = vars[0][0];
  let i = 0;
  let timer = null;

  const url = (variable, k) => src.replace("{var}", variable).replace("{frame}", frames[k]);
  const preload = (variable) => frames.forEach((_, k) => { new Image().src = url(variable, k); });

  const bar = document.createElement("div");
  bar.className = "player-bar";

  const play = document.createElement("button");
  play.type = "button";
  play.className = "play-btn";

  const seg = document.createElement("div");
  seg.className = "seg";
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", "Variable");
  vars.forEach(([key, name]) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = name;
    b.setAttribute("aria-pressed", String(key === v));
    b.addEventListener("click", () => {
      v = key;
      seg.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      preload(v);
      show(i);
    });
    seg.appendChild(b);
  });

  const timeline = document.createElement("div");
  timeline.className = "timeline";
  const range = document.createElement("input");
  range.type = "range";
  range.min = 0;
  range.max = frames.length - 1;
  range.step = 1;
  range.value = 0;
  range.setAttribute("aria-label", "Time step");
  const label = document.createElement("span");
  label.className = "frame-label";
  label.setAttribute("aria-live", "polite");
  timeline.append(range, label);

  range.addEventListener("input", () => { stop(); show(Number(range.value)); });
  play.addEventListener("click", () => (timer ? stop() : start()));

  function show(k) {
    i = k;
    img.src = url(v, i);
    range.value = i;
    label.textContent = labels[i];
    const varName = vars.find(([key]) => key === v)[1];
    img.alt = `${img.dataset.base}: ${varName}, ${labels[i]}`;
  }
  function start() {
    timer = setInterval(() => show((i + 1) % frames.length), interval);
    play.innerHTML = PAUSE;
    play.setAttribute("aria-label", "Pause animation");
  }
  function stop() {
    clearInterval(timer);
    timer = null;
    play.innerHTML = PLAY;
    play.setAttribute("aria-label", "Play animation");
  }

  bar.append(play, seg, timeline);
  el.appendChild(bar);
  img.dataset.base = img.alt;
  preload(v);
  show(0);

  // Autoplay only while visible, and never when the user prefers reduced motion.
  stop();
  if (!reduceMotion && "IntersectionObserver" in window) {
    let userPaused = false;
    play.addEventListener("click", () => (userPaused = !timer));
    range.addEventListener("input", () => (userPaused = true));
    new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && !timer && !userPaused) start();
      else if (!entry.isIntersecting && timer) stop();
    }, { threshold: 0.4 }).observe(el);
  }
});

// ---- highlight the current section in the "On this page" sidebar
const tocLinks = [...document.querySelectorAll(".toc a")];
if (tocLinks.length) {
  const targets = tocLinks.map((a) => document.getElementById(decodeURIComponent(a.hash.slice(1)))).filter(Boolean);
  const setActive = () => {
    let current = targets[0];
    for (const t of targets) if (t.getBoundingClientRect().top < 140) current = t;
    tocLinks.forEach((a) => a.classList.toggle("active", a.hash === "#" + current.id));
  };
  document.addEventListener("scroll", setActive, { passive: true });
  setActive();
}
