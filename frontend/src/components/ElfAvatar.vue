<script setup>
/**
 * A happy elf, generated pseudo-randomly from `seed` (a person's id): the same person always gets the same
 * elf, and different people get different hats, scarves, tunics, pants, shoes, hair, faces and props.
 */
import { computed } from "vue";
import { seededRandom } from "../lib.js";

const props = defineProps({ seed: { type: String, required: true } });

const SKIN = ["#ffdbac", "#f9d7b5", "#f1c27d", "#e0ac69", "#c68642", "#8d5524"];
const HAIR = ["#3b2314", "#1c1c1c", "#a0522d", "#e6be8a", "#b55239", "#f2f2f2", "#6b4226"];
const BRIGHT = ["#c8102e", "#1f7a3f", "#2a6fdb", "#7b3fb5", "#e07b00", "#d63384", "#0f8b8d", "#e0a400"];
const PANTS = ["#1f7a3f", "#c8102e", "#3b3b98", "#6b4226", "#2d2d2d", "#e0a400", "#7b3fb5", "#0f8b8d"];
const SHOES = ["#6b4226", "#c8102e", "#1f7a3f", "#2d2d2d", "#e0a400", "#7b3fb5", "#2a6fdb"];
const TUNIC = ["#2e8b57", "#c8102e", "#1f7a3f", "#0f8b8d", "#b5651d", "#3b3b98"];
const TRIM = ["#ffffff", "#fff4d6", "#e0a400"];

const elf = computed(() => {
  const r = seededRandom(props.seed);
  const tunic = r.pick(TUNIC);
  const hat = r.pickNot(BRIGHT, tunic);
  const scarf = r.pickNot(BRIGHT, hat, tunic);
  const pants = r.pickNot(PANTS, tunic);
  return {
    uid: `e${Math.floor(r.next() * 1e9).toString(36)}`, // unique ids for this elf's <pattern>s
    skin: r.pick(SKIN),
    hair: r.pick(HAIR),
    tunic,
    trim: r.pick(TRIM),
    hat,
    hatStyle: r.pick(["tall", "floppy", "striped", "curly"]),
    hatLean: r.range(-7, 7),
    hatSide: r.chance(0.5) ? 1 : -1,
    hatTip: r.pick(["pompom", "bell", "star"]),
    hatStripe: r.pickNot(TRIM.concat(BRIGHT), hat),
    scarf,
    scarf2: r.pickNot(["#ffffff", ...BRIGHT], scarf),
    scarfPattern: r.pick(["solid", "stripes", "dots"]),
    scarfSide: r.chance(0.5) ? 1 : -1,
    pants,
    pants2: r.pickNot(PANTS.concat(BRIGHT), pants),
    pantsStyle: r.pick(["solid", "stripes", "harlequin", "checks"]),
    shoes: r.pickNot(SHOES, pants),
    shoeStyle: r.pick(["curl", "curl", "pointy", "boot"]),
    shoeBells: r.chance(0.5),
    eyes: r.pick(["dots", "happy", "wink", "dots"]),
    mouth: r.pick(["smile", "open", "grin"]),
    freckles: r.chance(0.3),
    prop: r.pick(["gift", "candy", "none", "gift", "cocoa"]),
    propColor: r.pickNot(BRIGHT, tunic),
    delay: `${-r.range(0, 3).toFixed(2)}s`,
  };
});

function hatPath(e) {
  if (e.hatStyle === "floppy" || e.hatStyle === "curly") {
    // droops to one side; drawn to the right and mirrored with hatSide
    return "M33 35 C 35 6, 66 -4, 84 20 C 72 12, 62 16, 67 35 Z";
  }
  const tx = 50 + e.hatLean;
  return `M33 35 Q ${(33 + tx) / 2 - 3} 18 ${tx} 2 Q ${(67 + tx) / 2 + 3} 18 67 35 Z`;
}
const hatTipPos = (e) => (e.hatStyle === "floppy" || e.hatStyle === "curly" ? { x: 84, y: 21 } : { x: 50 + e.hatLean, y: 2 });

// Tunic outline: shoulders, then a zigzag hem from right to left.
const hemPoints = ["34,61", "66,61", ...Array.from({ length: 9 }, (_, i) => `${71 - i * 5.25},${i % 2 ? 96 : 91}`)].join(" ");
</script>

<template>
  <svg class="elf" viewBox="0 0 100 130" role="img" aria-label="A happy elf" :style="{ '--d': elf.delay }">
    <defs>
      <pattern :id="elf.uid + 'hs'" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
        <rect width="8" height="8" :fill="elf.hat" /><rect width="4" height="8" :fill="elf.hatStripe" />
      </pattern>
      <pattern :id="elf.uid + 'ss'" width="6" height="6" patternUnits="userSpaceOnUse">
        <rect width="6" height="6" :fill="elf.scarf" />
        <rect v-if="elf.scarfPattern === 'stripes'" width="3" height="6" :fill="elf.scarf2" />
        <circle v-else-if="elf.scarfPattern === 'dots'" cx="3" cy="3" r="1.2" :fill="elf.scarf2" />
      </pattern>
      <pattern :id="elf.uid + 'ps'" width="6" height="6" patternUnits="userSpaceOnUse">
        <rect width="6" height="6" :fill="elf.pants" />
        <rect v-if="elf.pantsStyle === 'stripes'" width="6" height="3" :fill="elf.pants2" />
        <template v-else-if="elf.pantsStyle === 'checks'">
          <rect width="3" height="3" :fill="elf.pants2" /><rect x="3" y="3" width="3" height="3" :fill="elf.pants2" />
        </template>
      </pattern>
    </defs>

    <g class="body">
      <!-- shoes -->
      <g v-if="elf.shoeStyle === 'boot'" :fill="elf.shoes">
        <rect x="33" y="111" width="16" height="11" rx="4" /><rect x="51" y="111" width="16" height="11" rx="4" />
      </g>
      <g v-else :fill="elf.shoes">
        <path v-if="elf.shoeStyle === 'curl'" d="M48 113 L48 121 Q 38 124 30 120 Q 23 117 22 110 Q 26 115 31 114 Z" />
        <path v-else d="M48 113 L48 121 Q 36 123 22 118 Q 34 113 48 113 Z" />
        <g transform="translate(100,0) scale(-1,1)">
          <path v-if="elf.shoeStyle === 'curl'" d="M48 113 L48 121 Q 38 124 30 120 Q 23 117 22 110 Q 26 115 31 114 Z" />
          <path v-else d="M48 113 L48 121 Q 36 123 22 118 Q 34 113 48 113 Z" />
        </g>
      </g>
      <g v-if="elf.shoeBells && elf.shoeStyle !== 'boot'" fill="#f2c230" stroke="#b8860b" stroke-width=".6">
        <circle cx="22" :cy="elf.shoeStyle === 'curl' ? 110 : 118" r="2.2" />
        <circle :cx="78" :cy="elf.shoeStyle === 'curl' ? 110 : 118" r="2.2" />
      </g>

      <!-- legs -->
      <rect x="37" y="91" width="11" height="23" rx="2" :fill="elf.pantsStyle === 'harlequin' ? elf.pants : `url(#${elf.uid}ps)`" />
      <rect x="52" y="91" width="11" height="23" rx="2" :fill="elf.pantsStyle === 'harlequin' ? elf.pants2 : `url(#${elf.uid}ps)`" />

      <!-- right arm (down, holding something) -->
      <path d="M65 65 L74 82" :stroke="elf.tunic" stroke-width="7" stroke-linecap="round" />
      <g v-if="elf.prop === 'gift'">
        <rect x="70" y="80" width="13" height="11" rx="1.5" :fill="elf.propColor" />
        <rect x="75.3" y="80" width="2.4" height="11" fill="#f2c230" /><rect x="70" y="84.3" width="13" height="2.4" fill="#f2c230" />
        <path d="M76.5 80 q -4 -5 -5 0 M76.5 80 q 4 -5 5 0" stroke="#f2c230" stroke-width="1.6" fill="none" />
      </g>
      <g v-else-if="elf.prop === 'candy'">
        <path d="M76 98 L76 76 Q 76 70 81 70 Q 86 70 86 75" stroke="#fff" stroke-width="3.4" fill="none" stroke-linecap="round" />
        <path d="M76 98 L76 76 Q 76 70 81 70 Q 86 70 86 75" stroke="#c8102e" stroke-width="3.4" fill="none" stroke-dasharray="2.5 2.5" stroke-linecap="butt" />
      </g>
      <g v-else-if="elf.prop === 'cocoa'">
        <rect x="70" y="80" width="10" height="10" rx="2" :fill="elf.propColor" />
        <path d="M80 82 q 4 1 0 6" stroke-width="1.6" fill="none" :stroke="elf.propColor" />
        <path class="steam" d="M73 78 q -2 -3 0 -6 M77 78 q -2 -3 0 -6" stroke="#bbb" stroke-width="1" fill="none" />
      </g>
      <circle cx="75" cy="84" r="4" :fill="elf.skin" />

      <!-- tunic with zigzag hem, belt, buttons -->
      <polygon :points="hemPoints" :fill="elf.tunic" />
      <rect x="31" y="81" width="38" height="5" fill="#2b1d12" />
      <rect x="46" y="80" width="8" height="7" rx="1" fill="none" stroke="#f2c230" stroke-width="1.6" />
      <circle cx="50" cy="69" r="1.3" :fill="elf.trim" /><circle cx="50" cy="75" r="1.3" :fill="elf.trim" />

      <!-- left arm, waving -->
      <g class="wave">
        <path d="M35 65 L24 50" :stroke="elf.tunic" stroke-width="7" stroke-linecap="round" />
        <circle cx="22.5" cy="47.5" r="4" :fill="elf.skin" />
      </g>

      <!-- scarf -->
      <g :transform="elf.scarfSide < 0 ? 'translate(100,0) scale(-1,1)' : ''">
        <rect x="55" y="60" width="7" height="19" rx="2" :fill="`url(#${elf.uid}ss)`" transform="rotate(10 58 60)" />
        <path d="M56 81 l0 3 M58.5 81.4 l0 3 M61 81.8 l0 3" :stroke="elf.scarf" stroke-width="1.2" transform="rotate(10 58 60)" />
      </g>
      <rect x="36" y="56" width="28" height="7" rx="3.5" :fill="`url(#${elf.uid}ss)`" />

      <!-- head -->
      <polygon points="37,44 23,35 37,51" :fill="elf.skin" />
      <polygon points="63,44 77,35 63,51" :fill="elf.skin" />
      <circle cx="50" cy="45" r="14" :fill="elf.skin" />
      <path d="M36.5 40 Q 50 47 63.5 40 L 64 35 L 36 35 Z" :fill="elf.hair" />
      <!-- eyes -->
      <g fill="#2b1d12" stroke="#2b1d12" stroke-width="1.6" stroke-linecap="round">
        <template v-if="elf.eyes === 'dots'"><circle cx="44.5" cy="46" r="1.8" stroke="none" /><circle cx="55.5" cy="46" r="1.8" stroke="none" /></template>
        <template v-else-if="elf.eyes === 'happy'"><path d="M42 47 Q 44.5 44 47 47" fill="none" /><path d="M53 47 Q 55.5 44 58 47" fill="none" /></template>
        <template v-else><circle cx="44.5" cy="46" r="1.8" stroke="none" /><path d="M53 46.5 L 58 46.5" fill="none" /></template>
      </g>
      <circle cx="40.5" cy="51" r="2.6" fill="#ff7b8a" opacity=".55" /><circle cx="59.5" cy="51" r="2.6" fill="#ff7b8a" opacity=".55" />
      <g v-if="elf.freckles" fill="#a0522d" opacity=".6">
        <circle cx="42" cy="50" r=".5" /><circle cx="43.5" cy="51.5" r=".5" /><circle cx="58" cy="50" r=".5" /><circle cx="56.5" cy="51.5" r=".5" />
      </g>
      <!-- mouth -->
      <path v-if="elf.mouth === 'smile'" d="M44.5 52.5 Q 50 57.5 55.5 52.5" stroke="#7a2a1a" stroke-width="1.6" fill="none" stroke-linecap="round" />
      <g v-else-if="elf.mouth === 'open'">
        <path d="M44.5 52 Q 50 60 55.5 52 Z" fill="#7a2a1a" /><path d="M46.8 55.6 Q 50 53.6 53.2 55.6 Q 50 58 46.8 55.6 Z" fill="#ff7b8a" />
      </g>
      <g v-else>
        <path d="M44 52 Q 50 59 56 52 Z" fill="#7a2a1a" /><path d="M45 52.4 L 55 52.4 L 54 54.2 L 46 54.2 Z" fill="#fff" />
      </g>

      <!-- hat -->
      <g :transform="(elf.hatStyle === 'floppy' || elf.hatStyle === 'curly') && elf.hatSide < 0 ? 'translate(100,0) scale(-1,1)' : ''">
        <path :d="hatPath(elf)" :fill="elf.hatStyle === 'striped' || elf.hatStyle === 'curly' ? `url(#${elf.uid}hs)` : elf.hat" />
        <circle v-if="elf.hatTip === 'pompom'" :cx="hatTipPos(elf).x" :cy="hatTipPos(elf).y" r="4" :fill="elf.trim" />
        <g v-else-if="elf.hatTip === 'bell'">
          <circle :cx="hatTipPos(elf).x" :cy="hatTipPos(elf).y + 1.5" r="3.4" fill="#f2c230" stroke="#b8860b" stroke-width=".7" />
          <circle :cx="hatTipPos(elf).x" :cy="hatTipPos(elf).y + 3" r=".8" fill="#6b4c00" />
        </g>
        <path v-else :transform="`translate(${hatTipPos(elf).x} ${hatTipPos(elf).y})`"
          d="M0 -4.5 L1.3 -1.3 L4.5 -1.3 L2 .8 L3 4 L0 2 L-3 4 L-2 .8 L-4.5 -1.3 L-1.3 -1.3 Z" fill="#f2c230" stroke="#b8860b" stroke-width=".5" />
      </g>
      <rect x="31" y="32" width="38" height="7" rx="3.5" :fill="elf.trim" />
    </g>
  </svg>
</template>

<style scoped>
.elf {
  overflow: visible;
}
.body {
  animation: bob 2.4s ease-in-out infinite;
  animation-delay: var(--d);
}
.wave {
  transform-origin: 35px 65px;
  animation: wave 1.6s ease-in-out infinite;
  animation-delay: var(--d);
}
.steam {
  animation: steam 2s ease-in-out infinite;
}
@keyframes bob {
  50% { transform: translateY(-2.5px); }
}
@keyframes wave {
  0%, 100% { transform: rotate(0deg); }
  50% { transform: rotate(-22deg); }
}
@keyframes steam {
  0%, 100% { opacity: 0.2; transform: translateY(1px); }
  50% { opacity: 0.8; transform: translateY(-1.5px); }
}
@media (prefers-reduced-motion: reduce) {
  .body, .wave, .steam { animation: none; }
}
</style>
