<script setup>
/**
 * Two snowmen on the snowy ground lobbing snowballs at each other. Uses the Web Animations API
 * (transform/opacity only, so it is GPU-composited) with a timer between throws: no per-frame JavaScript.
 */
import { onBeforeUnmount, onMounted, ref } from "vue";

const layer = ref(null);
const left = ref(null);
const right = ref(null);
let timer = 0;
let thrower = Math.random() < 0.5 ? "left" : "right";
const QUIPS = ["Splat!", "Bonk!", "Gotcha!", "Brrr!", "Poof!", "Bullseye!", "Ha!"];

const rand = (a, b) => a + Math.random() * (b - a);
// `?snowfight=test` in the page URL: first throw at 300 ms and every throw hits (for checking the animation).
const TEST = new URLSearchParams(window.location.search).get("snowfight") === "test";
const log = (...a) => TEST && console.info("[snowfight]", ...a);

/** Centre of an element relative to the layer, with an optional vertical fraction (0 = top, 1 = bottom). */
function point(el, fy = 0.5) {
  const l = layer.value.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  return { x: r.left + r.width / 2 - l.left, y: r.top + r.height * fy - l.top, w: r.width, h: r.height };
}

function spawn(cls, text = "") {
  const el = document.createElement("span");
  el.className = cls;
  el.textContent = text;
  layer.value.appendChild(el);
  return el;
}

function puff(x, y, spread, count) {
  for (let i = 0; i < count; i++) {
    const bit = spawn("snow-bit");
    const angle = rand(-Math.PI, 0); // upwards half circle
    const dist = rand(spread * 0.4, spread);
    bit.animate(
      [
        { transform: `translate(${x}px, ${y}px) scale(1)`, opacity: 1 },
        { transform: `translate(${x + Math.cos(angle) * dist}px, ${y + Math.sin(angle) * dist + 10}px) scale(.3)`, opacity: 0 },
      ],
      { duration: rand(450, 750), easing: "cubic-bezier(.2,.7,.4,1)" },
    ).onfinish = () => bit.remove();
  }
}

function sayQuip(x, y) {
  const word = spawn("snow-quip", QUIPS[Math.floor(Math.random() * QUIPS.length)]);
  log("quip", word.textContent, `at ${Math.round(x)},${Math.round(y)}`);
  word.animate(
    [
      { transform: `translate(${x}px, ${y}px) translate(-50%, 0) scale(.6)`, opacity: 0 },
      { transform: `translate(${x}px, ${y - 22}px) translate(-50%, 0) scale(1.1)`, opacity: 1, offset: 0.25 },
      { transform: `translate(${x}px, ${y - 40}px) translate(-50%, 0) scale(1)`, opacity: 0 },
    ],
    { duration: 1300, easing: "ease-out" },
  ).onfinish = () => word.remove();
}

function throwOne() {
  if (!layer.value || document.hidden) return schedule();
  const fromEl = thrower === "left" ? left.value : right.value;
  const toEl = thrower === "left" ? right.value : left.value;
  const dir = thrower === "left" ? 1 : -1;
  const from = point(fromEl, 0.45);
  const target = point(toEl, 0.4);

  // Wind-up: lean back, then fling forward.
  fromEl.animate(
    [{ transform: "rotate(0)" }, { transform: `rotate(${-14 * dir}deg)`, offset: 0.45 }, { transform: `rotate(${10 * dir}deg)`, offset: 0.7 }, { transform: "rotate(0)" }],
    { duration: 650, easing: "ease-in-out" },
  );

  const outcome = TEST ? 0 : Math.random();
  const hit = outcome < 0.6;
  const duck = !hit && outcome < 0.78; // the target ducks and it sails over
  let end;
  if (hit) end = { x: target.x - dir * target.w * 0.2, y: target.y };
  else if (duck) end = { x: target.x + dir * rand(60, 110), y: target.y + target.h * 0.55 };
  else end = { x: target.x - dir * rand(35, 80), y: target.y + target.h * 0.55 }; // falls short

  const start = { x: from.x + dir * from.w * 0.35, y: from.y };
  const peak = Math.max(50, Math.abs(end.x - start.x) * 0.35) + rand(-10, 25);
  const steps = 16;
  const frames = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const x = start.x + (end.x - start.x) * t;
    const y = start.y + (end.y - start.y) * t - 4 * peak * t * (1 - t); // parabola
    frames.push({ transform: `translate(${x}px, ${y}px) rotate(${t * 540 * dir}deg)` });
  }
  const flight = Math.min(1300, 500 + Math.abs(end.x - start.x) * 1.6);
  log("throw", thrower, hit ? "hit" : duck ? "duck" : "short", `from ${Math.round(start.x)},${Math.round(start.y)} to ${Math.round(end.x)},${Math.round(end.y)} peak ${Math.round(peak)}px`);

  setTimeout(() => {
    if (!layer.value) return;
    if (duck) {
      toEl.animate(
        [{ transform: "scaleY(1)" }, { transform: "scaleY(.72) translateY(8%)", offset: 0.25 }, { transform: "scaleY(.72) translateY(8%)", offset: 0.7 }, { transform: "scaleY(1)" }],
        { duration: flight * 0.9, delay: flight * 0.25, easing: "ease-in-out" },
      );
    }
    const ball = spawn("snowball");
    ball.animate(frames, { duration: flight, easing: "linear" }).onfinish = () => {
      ball.remove();
      if (!layer.value) return;
      log("landed", hit ? "hit" : "miss");
      if (hit) {
        puff(end.x, end.y, 34, 10);
        sayQuip(target.x, target.y - target.h * 0.6);
        toEl.animate(
          [{ transform: "rotate(0)" }, { transform: `rotate(${12 * dir}deg)` }, { transform: `rotate(${-7 * dir}deg)` }, { transform: `rotate(${4 * dir}deg)` }, { transform: "rotate(0)" }],
          { duration: 600, easing: "ease-out" },
        );
      } else {
        puff(end.x, end.y, 18, 6);
      }
    };
  }, 380); // release at the end of the wind-up

  // Usually they take turns; sometimes one gets a second throw in.
  if (Math.random() < 0.8) thrower = thrower === "left" ? "right" : "left";
  schedule();
}

function schedule(first = false) {
  clearTimeout(timer);
  timer = setTimeout(throwOne, TEST && first ? 300 : rand(1600, 4200));
}

onMounted(() => {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  schedule(true);
});
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <div ref="layer" class="fight">
    <span ref="left" class="fighter left">⛄</span>
    <span ref="right" class="fighter right">⛄</span>
  </div>
</template>

<style scoped>
.fight {
  position: absolute;
  inset: 0;
}
.fighter {
  position: absolute;
  bottom: 12px;
  font-size: 2.7rem;
  line-height: 1;
  transform-origin: 50% 100%;
}
.left {
  left: 26vw;
}
.right {
  left: 50vw;
}
/* elements created from script are not scoped, so these use :deep */
.fight :deep(.snowball) {
  position: absolute;
  top: -8px;
  left: -8px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 35%, #fff 0 45%, #dbe7f0 100%);
  box-shadow: 0 1px 3px rgba(40, 70, 100, 0.45);
}
.fight :deep(.snow-bit) {
  position: absolute;
  top: -3px;
  left: -3px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 0 2px rgba(40, 70, 100, 0.5);
}
.fight :deep(.snow-quip) {
  position: absolute;
  top: 0;
  left: 0;
  font-family: "Mountains of Christmas", cursive;
  font-weight: 700;
  font-size: 1.15rem;
  color: var(--xmas-red);
  text-shadow: 0 0 3px #fff, 0 0 6px #fff;
  white-space: nowrap;
}
@media (max-width: 576px) {
  .fighter { font-size: 2rem; }
  .left { left: 14vw; }
  .right { left: 52vw; }
}
</style>
