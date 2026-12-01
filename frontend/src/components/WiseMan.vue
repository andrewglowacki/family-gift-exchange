<script setup>
/**
 * One of the three wise men riding a camel (facing right, the way the procession travels), carrying his gift:
 * 0 = gold, 1 = frankincense, 2 = myrrh.
 */
import { computed } from "vue";

const props = defineProps({ n: { type: Number, default: 0 } });

const LOOKS = [
  { robe: "#6b2fa0", cape: "#e0a400", skin: "#f1d3b3", beard: "#f2f2f2", blanket: "#c8102e", stripe: "#f2c230", gift: "gold" },
  { robe: "#b3001b", cape: "#1f7a3f", skin: "#d9a066", beard: "#3b2314", blanket: "#1f5fb5", stripe: "#ffffff", gift: "frankincense" },
  { robe: "#2a5bb5", cape: "#e8e0c8", skin: "#8d5524", beard: "#1c1c1c", blanket: "#1f7a3f", stripe: "#f2c230", gift: "myrrh" },
];
const look = computed(() => LOOKS[props.n % 3]);
</script>

<template>
  <svg class="wise" viewBox="0 0 80 72" role="img" :aria-label="`A wise man on a camel, bringing ${look.gift}`" :style="{ '--n': n }">
    <!-- far legs -->
    <line class="leg a" x1="22" y1="42" x2="22" y2="66" stroke="#a8824a" stroke-width="3" stroke-linecap="round" />
    <line class="leg b" x1="50" y1="42" x2="51" y2="66" stroke="#a8824a" stroke-width="3" stroke-linecap="round" />

    <g class="ride">
      <!-- camel: tail, body with hump, neck, head -->
      <path d="M13 32 Q 8 36 9 42" stroke="#a8824a" stroke-width="2" fill="none" stroke-linecap="round" />
      <path d="M13 34 Q 14 24 24 24 Q 30 11 38 22 Q 46 20 52 27 Q 58 29 59 35 Q 54 44 36 44 Q 16 44 13 34 Z" fill="#c8a165" />
      <path d="M53 30 L 61 13 L 67 14 L 60 34 Z" fill="#c8a165" />
      <ellipse cx="67" cy="13.5" rx="6.5" ry="3.8" fill="#c8a165" />
      <ellipse cx="72" cy="15" rx="2.6" ry="2" fill="#b08850" />
      <circle cx="66" cy="12" r=".9" fill="#2b1d12" />
      <path d="M62 10.5 L 60.5 8 L 63.5 9.5 Z" fill="#a8824a" />
      <!-- bridle and reins up to the rider -->
      <path d="M64 14.5 L 70 16.5" stroke="#5a3a1a" stroke-width="1" />
      <path d="M64 15 Q 50 22 40 25" stroke="#5a3a1a" stroke-width=".8" fill="none" />

      <!-- saddle blanket with stripes and tassels -->
      <path d="M22 26 Q 31 19 42 25 L 44 36 Q 32 39 20 36 Z" :fill="look.blanket" />
      <path d="M21 33 Q 32 36 43.5 33" :stroke="look.stripe" stroke-width="1.6" fill="none" />
      <g :fill="look.stripe"><circle cx="21" cy="37.5" r="1.2" /><circle cx="27" cy="38.5" r="1.2" /><circle cx="33" cy="38.8" r="1.2" /><circle cx="39" cy="38.3" r="1.2" /></g>

      <!-- the rider: cape behind, robe, arm holding the gift forward -->
      <path d="M26 24 Q 23 12 30 6 L 34 8 Q 30 14 31 26 Z" :fill="look.cape" />
      <path d="M27 26 Q 28 11 33 8 Q 39 11 40 26 Z" :fill="look.robe" />
      <path d="M36 15 Q 41 17 44 20" :stroke="look.robe" stroke-width="4.2" stroke-linecap="round" fill="none" />
      <circle cx="45" cy="20.5" r="1.9" :fill="look.skin" />

      <!-- gifts -->
      <g v-if="look.gift === 'gold'">
        <rect x="43" y="15.5" width="7" height="5" rx=".8" fill="#e0a400" stroke="#8a6200" stroke-width=".6" />
        <path d="M43 15.8 Q 46.5 12.5 50 15.8" fill="#f2c230" stroke="#8a6200" stroke-width=".6" />
        <circle cx="46.5" cy="17.8" r=".8" fill="#8a6200" />
      </g>
      <g v-else-if="look.gift === 'frankincense'">
        <path d="M45 17 L 45 19" stroke="#8a6200" stroke-width=".7" />
        <path d="M42.5 21 Q 45 25.5 47.5 21 Z" fill="#c0c0c0" stroke="#7a7a7a" stroke-width=".6" />
        <path class="smoke" d="M45 20 q -2 -3 0 -5 q 2 -2 0 -5" stroke="#d6d6d6" stroke-width="1" fill="none" stroke-linecap="round" />
      </g>
      <g v-else>
        <path d="M43.5 14 L 48.5 14 L 48 15.5 Q 51 18 49.5 21.5 L 42.5 21.5 Q 41 18 44 15.5 Z" fill="#7b3f1f" stroke="#4a2410" stroke-width=".6" />
        <rect x="44.6" y="12.4" width="2.8" height="1.8" rx=".5" fill="#e0a400" />
      </g>

      <!-- head, beard, crown -->
      <circle cx="33.5" cy="5.5" r="3.6" :fill="look.skin" />
      <path d="M30.5 6 Q 31 11.5 34.5 11.5 Q 37 10.5 37 6.5 Q 35.5 8 33.8 7.6 Q 32 8 30.5 6 Z" :fill="look.beard" />
      <circle cx="35" cy="4.8" r=".55" fill="#2b1d12" />
      <path d="M30.2 3 L 30.2 -1.2 L 31.8 1 L 33.5 -2 L 35.2 1 L 36.8 -1.2 L 36.8 3 Z" fill="#f2c230" stroke="#b8860b" stroke-width=".5" />
      <circle cx="33.5" cy="1.6" r=".8" fill="#c8102e" />
      <rect x="30.1" y="2.6" width="6.8" height="1.2" fill="#e0a400" />
    </g>

    <!-- near legs -->
    <line class="leg b" x1="25" y1="42" x2="26" y2="66" stroke="#c8a165" stroke-width="3.2" stroke-linecap="round" />
    <line class="leg a" x1="47" y1="42" x2="47" y2="66" stroke="#c8a165" stroke-width="3.2" stroke-linecap="round" />
  </svg>
</template>

<style scoped>
.wise {
  overflow: visible;
  display: block;
}
/* a slow, swaying camel walk; each rider a little out of step */
.leg {
  transform-box: fill-box;
  transform-origin: 50% 0;
  animation: step 1.4s ease-in-out infinite alternate;
  animation-delay: calc(var(--n) * -0.45s);
}
.leg.b {
  animation-direction: alternate-reverse;
}
.ride {
  animation: sway 0.7s ease-in-out infinite alternate;
  animation-delay: calc(var(--n) * -0.45s);
}
.smoke {
  animation: smoke 2.2s ease-in-out infinite;
}
@keyframes step {
  from { transform: rotate(-14deg); }
  to { transform: rotate(14deg); }
}
@keyframes sway {
  from { transform: translateY(0) rotate(0deg); }
  to { transform: translateY(-1.5px) rotate(-1deg); }
}
@keyframes smoke {
  0%, 100% { opacity: 0.2; }
  50% { opacity: 0.9; }
}
@media (prefers-reduced-motion: reduce) {
  .leg, .ride, .smoke { animation: none; }
}
</style>
