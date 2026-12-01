<script setup>
import SantaSleigh from "./SantaSleigh.vue";
import SnowballFight from "./SnowballFight.vue";
import WiseMan from "./WiseMan.vue";

// Decorative background. Everything is pure CSS transform/opacity animation (GPU-composited, no JS loop),
// sits behind the page content and ignores the mouse.
const rand = (a, b) => a + Math.random() * (b - a);

const flakes = Array.from({ length: 34 }, (_, i) => ({
  glyph: ["❄", "❅", "❆", "•"][i % 4],
  style: {
    left: `${rand(0, 100)}vw`,
    fontSize: `${rand(0.6, 1.7)}rem`,
    opacity: rand(0.35, 0.9),
    animationDuration: `${rand(9, 22)}s`,
    animationDelay: `${-rand(0, 22)}s`,
  },
}));

// Ground runners: reindeer gallop left to right, snowmen waddle right to left.
const runners = [
  { glyph: "🦌", cls: "reindeer", dur: 14, delay: 0, size: 2.4, bottom: 18 },
  { glyph: "🦌", cls: "reindeer", dur: 11, delay: -6, size: 1.9, bottom: 30 },
  { glyph: "🦌", cls: "reindeer", dur: 17, delay: -12, size: 2.1, bottom: 8 },
  { glyph: "⛄", cls: "snowman", dur: 32, delay: -4, size: 2.6, bottom: 12 },
  { glyph: "⛄", cls: "snowman", dur: 41, delay: -25, size: 2.1, bottom: 26 },
].map((r) => ({
  ...r,
  style: { animationDuration: `${r.dur}s`, animationDelay: `${r.delay}s`, fontSize: `${r.size}rem`, bottom: `${r.bottom}px` },
}));
</script>

<template>
  <div class="scene" aria-hidden="true">
    <span v-for="(f, i) in flakes" :key="'f' + i" class="flake" :style="f.style">{{ f.glyph }}</span>

    <!-- Santa's sleigh: picks a path clear of the page content -->
    <SantaSleigh />

    <!-- snowy hills -->
    <svg class="hills" viewBox="0 0 1200 120" preserveAspectRatio="none">
      <path d="M0 70 Q 150 20 300 60 T 600 55 T 900 50 T 1200 60 V120 H0 Z" fill="#e9f1f7" />
      <path d="M0 90 Q 200 55 400 85 T 800 80 T 1200 85 V120 H0 Z" fill="#ffffff" />
    </svg>

    <!-- Nativity: stable, Holy Family, shepherd's sheep, and the Star of Bethlehem -->
    <div class="nativity">
      <svg viewBox="0 0 240 190">
        <defs>
          <radialGradient id="halo"><stop offset="0" stop-color="#fff6c2" /><stop offset="1" stop-color="#ffd54a" stop-opacity="0" /></radialGradient>
        </defs>
        <!-- star -->
        <g class="star" transform="translate(120 18)">
          <circle r="16" fill="url(#halo)" />
          <polygon points="0,-14 3,-3 14,0 3,3 0,14 -3,3 -14,0 -3,-3" fill="#ffd54a" stroke="#f3a712" stroke-width=".8" />
        </g>
        <!-- stable -->
        <rect x="48" y="88" width="144" height="88" fill="#6b4526" />
        <rect x="48" y="88" width="144" height="88" fill="url(#halo)" opacity=".35" />
        <g stroke="#4a2e17" stroke-width="2" opacity=".55">
          <line x1="48" y1="110" x2="192" y2="110" /><line x1="48" y1="132" x2="192" y2="132" /><line x1="48" y1="154" x2="192" y2="154" />
        </g>
        <polygon points="30,92 120,46 210,92 200,98 120,58 40,98" fill="#a07a3f" stroke="#6b4f22" stroke-width="2" />
        <rect x="44" y="92" width="8" height="86" fill="#4a2e17" /><rect x="188" y="92" width="8" height="86" fill="#4a2e17" />
        <!-- straw floor -->
        <ellipse cx="120" cy="176" rx="80" ry="9" fill="#e0b94f" />
        <!-- Mary, kneeling in blue -->
        <path d="M78 176 Q 76 140 92 132 Q 104 136 104 176 Z" fill="#3b6ab3" />
        <circle cx="91" cy="126" r="7" fill="#f1d3b3" />
        <path d="M82 128 Q 91 112 100 128 Q 98 120 91 118 Q 84 120 82 128 Z" fill="#2c4f8a" />
        <!-- manger with baby Jesus -->
        <circle cx="120" cy="152" r="17" fill="url(#halo)" class="glow" />
        <polygon points="104,152 136,152 131,170 109,170" fill="#8a5a2b" stroke="#5a3a1a" stroke-width="1.5" />
        <path d="M106 152 Q 120 145 134 152" fill="#e9c75b" />
        <ellipse cx="121" cy="149" rx="8" ry="4" fill="#fbf3e4" />
        <circle cx="113" cy="148" r="3.6" fill="#f1d3b3" />
        <!-- Joseph with staff -->
        <path d="M138 176 Q 138 132 150 124 Q 162 132 162 176 Z" fill="#7a5230" />
        <circle cx="150" cy="117" r="7" fill="#f1d3b3" />
        <path d="M143 118 Q 150 104 157 118 Q 155 111 150 110 Q 145 111 143 118 Z" fill="#5c3d22" />
        <line x1="168" y1="108" x2="166" y2="176" stroke="#5a3a1a" stroke-width="2.5" stroke-linecap="round" />
        <path d="M168 108 Q 174 102 170 98" stroke="#5a3a1a" stroke-width="2.5" fill="none" stroke-linecap="round" />
        <!-- sheep -->
        <g transform="translate(26 166)">
          <g fill="#fff" stroke="#9aa5ad" stroke-width="1.2"><circle cx="0" cy="0" r="7" /><circle cx="8" cy="-2" r="7" /><circle cx="15" cy="1" r="6" /></g>
          <ellipse cx="21" cy="-1" rx="4" ry="3.4" fill="#3d3d3d" /><line x1="3" y1="5" x2="3" y2="11" stroke="#3d3d3d" stroke-width="2" />
          <line x1="13" y1="5" x2="13" y2="11" stroke="#3d3d3d" stroke-width="2" />
        </g>
        <g transform="translate(208 170) scale(-.8 .8)">
          <g fill="#fff" stroke="#9aa5ad" stroke-width="1.2"><circle cx="0" cy="0" r="7" /><circle cx="8" cy="-2" r="7" /><circle cx="15" cy="1" r="6" /></g>
          <ellipse cx="21" cy="-1" rx="4" ry="3.4" fill="#3d3d3d" />
        </g>
      </svg>
    </div>

    <!-- two snowmen having a snowball fight -->
    <SnowballFight />

    <!-- the three wise men following the star -->
    <div class="magi">
      <WiseMan v-for="n in 3" :key="n" :n="n - 1" class="magus" />
    </div>

    <span v-for="(r, i) in runners" :key="'r' + i" class="runner" :class="r.cls" :style="r.style">
      <span :class="{ flip: r.cls === 'reindeer' }">{{ r.glyph }}</span>
    </span>
  </div>
</template>

<style scoped>
.scene {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  overflow: hidden;
}
.flip {
  display: inline-block;
  transform: scaleX(-1);
}

.flake {
  position: absolute;
  top: -2rem;
  color: #fff;
  text-shadow: 0 0 3px rgba(0, 0, 0, 0.25);
  animation: fall linear infinite;
}
@keyframes fall {
  to { transform: translateY(110vh) rotate(360deg); }
}


.hills {
  position: absolute;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 90px;
}

.nativity {
  position: absolute;
  right: 3vw;
  bottom: 6px;
  width: clamp(170px, 20vw, 260px);
}
.nativity > svg {
  position: relative;
  display: block;
  width: 100%;
}
.star {
  animation: twinkle 3s ease-in-out infinite;
  transform-box: fill-box;
  transform-origin: center;
}
@keyframes twinkle {
  0%, 100% { opacity: 1; scale: 1; }
  50% { opacity: 0.75; scale: 1.18; }
}
.glow {
  animation: glow 4s ease-in-out infinite;
}
@keyframes glow {
  50% { opacity: 0.55; }
}

.magi {
  position: absolute;
  bottom: 14px;
  left: 0;
  display: flex;
  gap: 0.6rem;
  flex-direction: row-reverse; /* the leader (gold) walks in front */
  animation: magi 75s linear infinite;
  animation-delay: -20s;
}
@keyframes magi {
  0% { transform: translateX(-20vw); opacity: 0; }
  4% { opacity: 1; }
  92% { opacity: 1; }
  100% { transform: translateX(66vw); opacity: 0; }
}
.magus {
  width: 66px;
  height: 60px;
}

.runner {
  position: absolute;
  left: 0;
  animation-timing-function: linear;
  animation-iteration-count: infinite;
}
.runner > span {
  display: inline-block;
}
.reindeer {
  animation-name: run-right;
}
.reindeer > span {
  animation: gallop 0.45s ease-in-out infinite;
}
.snowman {
  animation-name: run-left;
}
.snowman > span {
  animation: waddle 0.9s ease-in-out infinite;
}
@keyframes run-right {
  from { transform: translateX(-10vw); }
  to { transform: translateX(110vw); }
}
@keyframes run-left {
  from { transform: translateX(110vw); }
  to { transform: translateX(-10vw); }
}
@keyframes gallop {
  0%, 100% { transform: scaleX(-1) translateY(0) rotate(0); }
  50% { transform: scaleX(-1) translateY(-14px) rotate(-8deg); }
}
@keyframes waddle {
  0%, 100% { transform: rotate(-7deg); }
  50% { transform: rotate(7deg) translateY(-3px); }
}

@media (max-width: 576px) {
  .magus { width: 48px; height: 44px; }
  .runner { scale: 0.75; }
}
@media (prefers-reduced-motion: reduce) {
  .scene * { animation: none !important; }
  .flake, .runner, .magi, .fight { display: none; }
}
</style>
