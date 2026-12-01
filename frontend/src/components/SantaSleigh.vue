<script setup>
/**
 * Santa's sleigh flies across the sky, but only through a horizontal "lane" of the screen that is free of
 * solid page elements (bars, banners, cards, panels, buttons). He may fly past plain text. Before each flight it measures what is on screen and picks a lane;
 * if there is none (e.g. a long page fills the view), it waits and tries again later. If a panel scrolls
 * into its path mid-flight, it fades almost out until the way is clear.
 */
import { onBeforeUnmount, onMounted, ref } from "vue";

// What Santa must fly around: solid panels and banners (bars, cards, alerts, list panels, controls).
// Plain text (headings, paragraphs, labels, the footer) is fine to fly past.
const UI = [
  "nav.navbar", ".ticker", ".candy-stripe", ".card", ".present", ".assignment-card", ".alert", ".list-group",
  ".modal-dialog", ".btn", ".nav-link.active", ".form-control", ".form-select", ".input-group", ".link-box",
].join(",");
const SKY_BOTTOM_MARGIN = 95; // stay above the snowy hills
const LANE_PADDING = 6; // clear space above and below the sleigh

const el = ref(null);
let raf = 0;
let timer = 0;
let obstacles = [];
let lastMeasure = 0;
let flight = null;

function measure() {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  obstacles = [];
  document.querySelectorAll(UI).forEach((node) => {
    if (node.closest(".scene")) return;
    const r = node.getBoundingClientRect();
    if (!(r.width && r.height && r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw)) return;
    // A see-through element (no background or border) only "occupies" its content box:
    // its padding is empty sky as far as the sleigh is concerned.
    const cs = getComputedStyle(node);
    const seeThrough = cs.backgroundColor === "rgba(0, 0, 0, 0)" && cs.backgroundImage === "none" && !parseFloat(cs.borderTopWidth);
    const pt = seeThrough ? parseFloat(cs.paddingTop) : 0;
    const pb = seeThrough ? parseFloat(cs.paddingBottom) : 0;
    obstacles.push({ top: r.top + pt, bottom: r.bottom - pb, left: r.left, right: r.right });
  });
  lastMeasure = performance.now();
}

/** Vertical gaps between minY and maxY with no UI at any x, at least `need` pixels tall. */
function freeLanes(minY, maxY, need) {
  const spans = obstacles
    .map((o) => [Math.max(minY, o.top), Math.min(maxY, o.bottom)])
    .filter(([a, b]) => b > a)
    .sort((a, b) => a[0] - b[0]);
  const lanes = [];
  let y = minY;
  for (const [a, b] of spans) {
    if (a - y >= need) lanes.push([y, a]);
    y = Math.max(y, b);
  }
  if (maxY - y >= need) lanes.push([y, maxY]);
  return lanes;
}

function schedule(ms) {
  clearTimeout(timer);
  timer = setTimeout(launch, ms);
}

function launch() {
  const node = el.value;
  if (!node || document.hidden) return schedule(5000);
  measure();
  const h = node.offsetHeight;
  const w = node.offsetWidth;
  const lanes = freeLanes(0, window.innerHeight - SKY_BOTTOM_MARGIN, h + 2 * LANE_PADDING);
  if (!lanes.length) return schedule(4000); // nowhere clear right now: try again soon
  // Prefer the highest lane (it's the sky, after all), with a little variety.
  const [top, bottom] = lanes[Math.random() < 0.7 ? 0 : Math.floor(Math.random() * lanes.length)];
  const room = bottom - top - h - 2 * LANE_PADDING;
  const y = top + LANE_PADDING + Math.random() * room;
  const vw = window.innerWidth;
  flight = {
    start: performance.now(),
    duration: Math.max(9000, vw * 11), // a calm ~90px per second
    from: -w - 20,
    to: vw + 20,
    y,
    bob: Math.min(6, room / 2 + LANE_PADDING / 2),
    opacity: 1,
  };
  node.style.visibility = "visible";
  raf = requestAnimationFrame(step);
}

function overlaps(x, y, w, h) {
  return obstacles.some((o) => o.left < x + w && o.right > x && o.top < y + h && o.bottom > y);
}

function step(now) {
  const node = el.value;
  if (!node || !flight) return;
  const t = (now - flight.start) / flight.duration;
  if (t >= 1) {
    node.style.visibility = "hidden";
    flight = null;
    schedule(8000 + Math.random() * 12000);
    return;
  }
  if (now - lastMeasure > 400) measure(); // the page may have scrolled or changed
  const x = flight.from + (flight.to - flight.from) * t;
  const y = flight.y + Math.sin(t * Math.PI * 6) * flight.bob;
  const blocked = overlaps(x, y, node.offsetWidth, node.offsetHeight);
  flight.opacity += ((blocked ? 0.08 : 1) - flight.opacity) * 0.15; // ease in/out of hiding
  node.style.opacity = flight.opacity.toFixed(3);
  node.style.transform = `translate(${x}px, ${y}px) rotate(${Math.cos(t * Math.PI * 6) * -3 - 4}deg)`;
  raf = requestAnimationFrame(step);
}

function onResize() {
  if (flight) flight.to = window.innerWidth + 20;
}

onMounted(() => {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  window.addEventListener("resize", onResize);
  schedule(1500);
});
onBeforeUnmount(() => {
  cancelAnimationFrame(raf);
  clearTimeout(timer);
  window.removeEventListener("resize", onResize);
});
</script>

<template>
  <!-- Flies left to right: the reindeer team leads, harnessed to the sleigh; Santa sits in the sleigh holding the reins. -->
  <div ref="el" class="sleigh">
    <svg viewBox="0 0 224 66" role="img" aria-label="Santa in his sleigh, pulled by reindeer">
      <!-- harness: one trace from the sleigh's front through every reindeer's collar -->
      <path d="M78 40 Q 92 40 112 33 Q 132 37 154 33 Q 174 37 196 33" stroke="#5a3a1a" stroke-width="1.4" fill="none" />
      <!-- reins: from Santa's hands to the lead reindeer -->
      <path d="M53 29 Q 120 14 197 25" stroke="#3b2314" stroke-width=".9" fill="none" />

      <!-- the reindeer team, each facing the way they fly -->
      <g v-for="(x, i) in [96, 138, 180]" :key="x" :transform="`translate(${x} 18)`" class="deer" :style="{ '--i': i }">
        <!-- back legs (far, then near) -->
        <line class="leg back" x1="9" y1="21" x2="7" y2="33" stroke="#6b4423" stroke-width="2.4" stroke-linecap="round" />
        <line class="leg front" x1="26" y1="21" x2="29" y2="33" stroke="#6b4423" stroke-width="2.4" stroke-linecap="round" />
        <!-- body, belly, tail -->
        <ellipse cx="18" cy="17" rx="13" ry="6.8" fill="#8b5a2b" />
        <ellipse cx="18" cy="20" rx="9" ry="3" fill="#c49a6c" />
        <circle cx="5" cy="14" r="2.6" fill="#fff" />
        <!-- near legs -->
        <line class="leg front2" x1="28" y1="20" x2="32" y2="32" stroke="#8b5a2b" stroke-width="2.6" stroke-linecap="round" />
        <line class="leg back2" x1="11" y1="21" x2="10" y2="33" stroke="#8b5a2b" stroke-width="2.6" stroke-linecap="round" />
        <!-- neck, head, snout, ear, eye -->
        <path d="M25 14 L 31 3 L 36 5 L 31 17 Z" fill="#8b5a2b" />
        <g class="head">
          <ellipse cx="35" cy="3" rx="5.5" ry="3.6" fill="#8b5a2b" />
          <ellipse cx="40" cy="4.2" rx="2.6" ry="2" fill="#7a4e24" />
          <circle cx="42" cy="3.6" r="1.1" fill="#2b1d12" />
          <circle cx="35" cy="1.8" r=".8" fill="#1c1c1c" />
          <path d="M31 0 L 28 -3 L 32 -1 Z" fill="#6b4423" />
          <!-- antlers -->
          <path d="M33 -1 L 31 -9 M31 -6 L 27 -9 M32 -4 L 29 -5 M35 -1 L 37 -10 M36.3 -6 L 40 -9 M36.8 -4 L 40 -4"
            stroke="#d9c39a" stroke-width="1.2" stroke-linecap="round" fill="none" />
        </g>
        <!-- collar with a bell -->
        <path d="M29.5 9 L 34.5 12" stroke="#b3001b" stroke-width="2.4" stroke-linecap="round" />
        <circle cx="32" cy="13.5" r="1.6" fill="#f2c230" stroke="#b8860b" stroke-width=".4" />
      </g>

      <!-- the sleigh -->
      <g>
        <!-- runner with a curled front, and struts -->
        <path d="M4 58 L 70 58 Q 84 58 84 48 Q 84 42 79 43" stroke="#d4a017" stroke-width="2.6" fill="none" stroke-linecap="round" />
        <path d="M16 50 L 16 58 M40 52 L 40 58 M62 50 L 62 58" stroke="#d4a017" stroke-width="2" />
        <!-- sack of presents behind Santa -->
        <path d="M6 33 Q 2 14 14 9 Q 24 7 26 20 L 26 33 Z" fill="#8b6b3d" />
        <rect x="9" y="5" width="7" height="6" rx="1" fill="#1f7a3f" transform="rotate(-12 12 8)" />
        <rect x="16" y="3" width="6" height="7" rx="1" fill="#2a6fdb" transform="rotate(10 19 6)" />
        <path d="M11 11 Q 15 14 22 11" stroke="#5a3a1a" stroke-width="1.6" fill="none" />
        <!-- Santa, seated: coat, arm reaching forward to the reins, head, beard, hat -->
        <rect x="27" y="17" width="20" height="18" rx="6" fill="#c8102e" />
        <path d="M44 24 Q 50 26 53 29" stroke="#c8102e" stroke-width="5" stroke-linecap="round" fill="none" />
        <circle cx="54" cy="29.5" r="2.4" fill="#2b2b2b" />
        <circle cx="38" cy="12" r="6.5" fill="#f6cfa6" />
        <path d="M31.5 12 Q 32 23 38.5 24 Q 45 23 44.5 12 Q 41 16 38 15 Q 35 16 31.5 12 Z" fill="#fff" />
        <circle cx="40.5" cy="10.5" r=".9" fill="#2b1d12" />
        <circle cx="42.5" cy="13" r="1.4" fill="#ff8a8a" opacity=".8" />
        <path d="M31 9 Q 33 -1 42 2 Q 46 4 45 9 Z" fill="#c8102e" />
        <path d="M33 3 Q 27 3 26 9" stroke="#c8102e" stroke-width="3.4" fill="none" stroke-linecap="round" />
        <circle cx="25.5" cy="10" r="2.2" fill="#fff" />
        <rect x="30" y="7.5" width="16" height="3.4" rx="1.7" fill="#fff" />
        <!-- sleigh body: high back on the left, sweeping down and curling at the front -->
        <path d="M3 22 Q 2 50 14 50 L 64 50 Q 76 50 80 38 Q 82 31 76 30 Q 72 38 64 38 L 24 38 Q 18 38 16 30 Q 14 22 3 22 Z"
          fill="#b3001b" stroke="#7a0012" stroke-width="1" />
        <path d="M8 44 Q 40 47 70 43" stroke="#f2c230" stroke-width="1.6" fill="none" />
        <circle cx="40" cy="45" r="2" fill="#f2c230" />
      </g>
    </svg>
  </div>
</template>

<style scoped>
.sleigh {
  position: absolute;
  top: 0;
  left: 0;
  width: 168px;
  visibility: hidden;
  will-change: transform, opacity;
  filter: drop-shadow(0 2px 2px rgba(0, 0, 0, 0.2));
}
.sleigh svg {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}
/* galloping legs: near and far pairs swing in opposite phases, each reindeer a little out of step */
.leg {
  transform-box: fill-box;
  transform-origin: 50% 0;
  animation: gallop 0.5s ease-in-out infinite alternate;
  animation-delay: calc(var(--i) * -0.17s);
}
.leg.back,
.leg.front2 {
  animation-direction: alternate-reverse;
}
.head {
  transform-box: fill-box;
  transform-origin: 30% 80%;
  animation: nod 0.5s ease-in-out infinite alternate;
  animation-delay: calc(var(--i) * -0.17s);
}
@keyframes gallop {
  from { transform: rotate(-28deg); }
  to { transform: rotate(28deg); }
}
@keyframes nod {
  from { transform: rotate(-4deg); }
  to { transform: rotate(4deg); }
}
@media (max-width: 576px) {
  .sleigh { width: 126px; }
}
@media (prefers-reduced-motion: reduce) {
  .leg, .head { animation: none; }
}
</style>
