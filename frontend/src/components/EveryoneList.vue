<script setup>
import { computed, ref } from "vue";
import { fmtDate, seededRandom } from "../lib.js";
import ElfAvatar from "./ElfAvatar.vue";
import GiftItems from "./GiftItems.vue";
import SadSnowman from "./SadSnowman.vue";

const props = defineProps({
  people: { type: Array, required: true },
  meId: String,
  // No-pairing mode: members may mark who they're buying for (and get emailed when those lists change).
  canChoose: Boolean,
  chosen: { type: Array, default: () => [] },
  busy: Boolean,
});
defineEmits(["toggle"]);

const q = ref("");
const filtered = computed(() => {
  const s = q.value.trim().toLowerCase();
  if (!s) return props.people;
  return props.people.filter((p) => p.name.toLowerCase().includes(s) || p.gifts.some((g) => g.text.toLowerCase().includes(s)));
});

// Wrapping paper, chosen per person (stable across visits). Each: paper CSS background + ribbon colour.
const PAPERS = [
  { bg: "repeating-linear-gradient(45deg, #c8102e 0 12px, #fff 12px 24px)", ribbon: "#1f7a3f" }, // candy cane
  { bg: "radial-gradient(circle, #f2c230 3px, transparent 3.5px) 0 0 / 22px 22px, #1f7a3f", ribbon: "#c8102e" }, // gold dots
  { bg: "repeating-linear-gradient(90deg, rgba(31,122,63,.55) 0 10px, transparent 10px 30px), repeating-linear-gradient(0deg, rgba(31,122,63,.55) 0 10px, transparent 10px 30px), #b3001b", ribbon: "#f2c230" }, // plaid
  { bg: "radial-gradient(circle, #fff 2px, transparent 2.5px) 0 0 / 18px 18px, radial-gradient(circle, #cfe3ff 1.5px, transparent 2px) 9px 9px / 18px 18px, #1d3d7a", ribbon: "#d8dee9" }, // snowy night
  { bg: "repeating-linear-gradient(-45deg, #f2c230 0 8px, #e0a400 8px 16px)", ribbon: "#c8102e" }, // gold foil
  { bg: "radial-gradient(circle, #fff 2.5px, transparent 3px) 0 0 / 16px 16px, #c8102e", ribbon: "#1f7a3f" }, // red polka
  { bg: "repeating-linear-gradient(0deg, #0f8b8d 0 10px, #e9f5f5 10px 14px, #0f8b8d 14px 24px, #c8102e 24px 27px)", ribbon: "#f2c230" }, // teal stripes
  { bg: "linear-gradient(135deg, transparent 75%, rgba(255,255,255,.35) 75%) 0 0 / 20px 20px, linear-gradient(45deg, transparent 75%, rgba(255,255,255,.35) 75%) 0 0 / 20px 20px, #7b3fb5", ribbon: "#f2c230" }, // purple diamonds
];
// Pale, icy, slightly drippy paper for the melting snowman's card.
const MELT_PAPER = {
  bg: "radial-gradient(ellipse 3px 5px at 50% 70%, rgba(111,182,234,.45) 98%, transparent) 0 0 / 26px 30px, linear-gradient(180deg, #eef6fc, #d6e9f6)",
  ribbon: "#9cc3e0",
  tilt: "4deg",
};

function wrap(p) {
  if (!p.gifts.length) return MELT_PAPER;
  const r = seededRandom(`${p.id}:paper`);
  return { ...r.pick(PAPERS), tilt: `${r.range(-5, 3).toFixed(1)}deg` };
}
</script>

<template>
  <div>
    <div class="input-group mb-3" style="max-width: 420px">
      <span class="input-group-text"><i class="bi bi-search"></i></span>
      <input v-model="q" class="form-control" placeholder="Search names or gifts" />
    </div>
    <div class="row g-4">
      <div v-for="p in filtered" :key="p.id" class="col-md-6 col-lg-4">
        <div class="present h-100" :class="{ me: p.id === meId, empty: !p.gifts.length }">
          <!-- wrapping paper, ribbon, bow, name tag, and the person's elf (or a sad melting snowman) -->
          <div class="paper" :style="{ background: wrap(p).bg }">
            <div class="ribbon-v" :style="{ background: wrap(p).ribbon }"></div>
            <div class="ribbon-h" :style="{ background: wrap(p).ribbon }"></div>
            <div class="bow" aria-hidden="true">🎀</div>
            <div class="tag" :style="{ '--tilt': wrap(p).tilt }">
              <span class="tag-hole"></span>
              <span class="tag-to">To:</span>
              <span class="tag-name">{{ p.name }}</span>
              <span v-if="p.id === meId" class="badge badge-admin">you</span>
            </div>
            <div class="avatar">
              <ElfAvatar v-if="p.gifts.length" :seed="p.id" />
              <SadSnowman v-else />
            </div>
          </div>

          <div class="inside">
            <GiftItems v-if="p.gifts.length" :gifts="p.gifts" />
            <p v-else class="melt-note mb-0">
              <template v-if="p.id === meId">No ideas yet, and this poor snowman is melting with sadness. Add some on <i>My wish list</i> before he's just a puddle!</template>
              <template v-else>No gift ideas yet… and this snowman is melting with sadness.</template>
            </p>
            <div v-if="p.giftsUpdatedAt && p.gifts.length" class="small text-muted mt-2">
              <i class="bi bi-stars"></i> Updated {{ fmtDate(p.giftsUpdatedAt) }}
            </div>
            <button v-if="canChoose && p.id !== meId" class="btn btn-sm mt-2" :disabled="busy"
              :class="chosen.includes(p.id) ? 'btn-xmas' : 'btn-outline-success'" @click="$emit('toggle', p.id)">
              <i class="bi" :class="chosen.includes(p.id) ? 'bi-check2-square' : 'bi-square'"></i>
              I'm buying for {{ p.name }}
            </button>
          </div>
        </div>
      </div>
      <p v-if="!filtered.length" class="text-muted">Nobody matches that search.</p>
    </div>
  </div>
</template>

<style scoped>
.present {
  position: relative;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 6px 18px rgba(80, 20, 20, 0.15);
  overflow: hidden;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.present:hover {
  transform: translateY(-3px) rotate(-0.4deg);
  box-shadow: 0 10px 24px rgba(80, 20, 20, 0.22);
}
.present.me {
  box-shadow: 0 0 0 3px var(--xmas-gold), 0 6px 18px rgba(80, 20, 20, 0.15);
}
.paper {
  position: relative;
  height: 118px;
}
.ribbon-v {
  position: absolute;
  top: 0;
  bottom: 0;
  right: 18%;
  width: 16px;
  box-shadow: inset 2px 0 0 rgba(255, 255, 255, 0.35), inset -2px 0 0 rgba(0, 0, 0, 0.12);
}
.ribbon-h {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 12px;
  box-shadow: inset 0 2px 0 rgba(255, 255, 255, 0.35), inset 0 -2px 0 rgba(0, 0, 0, 0.12);
}
.bow {
  position: absolute;
  right: calc(18% - 14px);
  top: -6px;
  font-size: 2.2rem;
  filter: drop-shadow(0 2px 2px rgba(0, 0, 0, 0.25));
}
.tag {
  position: absolute;
  left: 104px;
  right: calc(18% + 26px);
  top: 26px;
  background: #fffaf0;
  border-radius: 6px 14px 14px 6px;
  padding: 6px 10px 6px 18px;
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.25);
  transform: rotate(var(--tilt));
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 0 6px;
  min-width: 0;
}
.tag-hole {
  position: absolute;
  left: 6px;
  top: 50%;
  width: 6px;
  height: 6px;
  margin-top: -3px;
  border-radius: 50%;
  background: #c9b99a;
}
.tag-to {
  font-size: 0.75rem;
  color: #8a7a5a;
}
.tag-name {
  font-family: "Mountains of Christmas", cursive;
  font-weight: 700;
  font-size: 1.45rem;
  line-height: 1.1;
  color: var(--xmas-red);
  overflow-wrap: anywhere;
}
.avatar {
  position: absolute;
  left: 8px;
  bottom: -34px;
  width: 88px;
  height: 114px;
  z-index: 2;
  filter: drop-shadow(0 3px 3px rgba(0, 0, 0, 0.25));
}
.avatar :deep(svg) {
  width: 100%;
  height: 100%;
}
.inside {
  padding: 16px 16px 16px 108px;
  min-height: 96px;
}
.empty .inside {
  background: linear-gradient(180deg, #f4f9fd, #fff);
}
.melt-note {
  color: #4a6f8c;
  font-style: italic;
}
@media (max-width: 400px) {
  .inside { padding-left: 16px; padding-top: 44px; }
}
@media (prefers-reduced-motion: reduce) {
  .present, .present:hover { transition: none; transform: none; }
}
</style>
