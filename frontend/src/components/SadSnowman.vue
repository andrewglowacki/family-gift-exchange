<script setup>
/** A sad, melting snowman for people who haven't added any gift ideas yet. */
</script>

<template>
  <svg class="snowman" viewBox="0 0 100 130" role="img" aria-label="A sad snowman, slowly melting into a puddle">
    <!-- puddle -->
    <ellipse class="puddle" cx="50" cy="121" rx="42" ry="7" fill="#cfe8f7" />
    <ellipse cx="38" cy="120" rx="10" ry="1.6" fill="#fff" opacity=".7" />
    <ellipse cx="66" cy="122" rx="6" ry="1.2" fill="#fff" opacity=".6" />

    <g class="slump">
      <!-- stick arms, drooping -->
      <path d="M35 80 L 19 94 M24 90 l -5 -1 M22 92 l -2 4" stroke="#6b4226" stroke-width="2.4" fill="none" stroke-linecap="round" />
      <path d="M65 80 L 81 96 M76 92 l 5 -1 M78 94 l 1 4" stroke="#6b4226" stroke-width="2.4" fill="none" stroke-linecap="round" />

      <!-- melted bottom: slumping into the puddle -->
      <path d="M16 121 Q 18 104 32 96 Q 50 88 68 96 Q 82 104 84 121 Q 50 126 16 121 Z" fill="#fbfdff" stroke="#c6d6e4" stroke-width="1.2" />
      <path d="M24 116 Q 50 109 76 116" stroke="#dbe7f1" stroke-width="3" fill="none" stroke-linecap="round" />
      <!-- middle, sagging -->
      <ellipse cx="50" cy="80" rx="17" ry="14.5" fill="#fbfdff" stroke="#c6d6e4" stroke-width="1.2" />
      <circle cx="50" cy="75" r="1.9" fill="#2b2b2b" /><circle cx="50" cy="83" r="1.9" fill="#2b2b2b" />
      <circle cx="49" cy="96" r="1.9" fill="#2b2b2b" opacity=".85" />

      <!-- head, tilted in sorrow -->
      <g transform="rotate(-9 50 52)">
        <ellipse cx="50" cy="53" rx="14" ry="13" fill="#fbfdff" stroke="#c6d6e4" stroke-width="1.2" />
        <!-- sad eyes and worried brows -->
        <circle cx="44.5" cy="50" r="1.9" fill="#2b2b2b" /><circle cx="55.5" cy="50" r="1.9" fill="#2b2b2b" />
        <path d="M41 45.5 L 46.5 44" stroke="#2b2b2b" stroke-width="1.3" stroke-linecap="round" />
        <path d="M59 45.5 L 53.5 44" stroke="#2b2b2b" stroke-width="1.3" stroke-linecap="round" />
        <!-- droopy carrot nose -->
        <path d="M50 53 L 56 61 L 49 56 Z" fill="#f28c28" stroke="#d26b10" stroke-width=".6" stroke-linejoin="round" />
        <!-- coal frown -->
        <g fill="#2b2b2b">
          <circle cx="44" cy="61.5" r="1" /><circle cx="46.8" cy="60.2" r="1" /><circle cx="50" cy="59.8" r="1" />
          <circle cx="53.2" cy="60.2" r="1" /><circle cx="56" cy="61.5" r="1" />
        </g>
        <!-- tear -->
        <path class="tear" d="M44 53.5 q -1.6 2.6 0 3.6 q 1.6 -1 0 -3.6 Z" fill="#6fb6ea" />
        <!-- top hat, slipping off -->
        <g transform="rotate(22 60 40)">
          <g class="hat">
            <rect x="44" y="37" width="28" height="4" rx="2" fill="#2b2b2b" />
            <rect x="49" y="22" width="18" height="16" rx="1.5" fill="#2b2b2b" />
            <rect x="49" y="33" width="18" height="3.5" fill="#c8102e" />
          </g>
        </g>
      </g>

      <!-- soggy scarf -->
      <path d="M36 64 Q 50 70 64 64 L 64 69 Q 50 75 36 69 Z" fill="#c8102e" />
      <path d="M58 68 L 61 84 L 55 85 L 54 70 Z" fill="#c8102e" />
      <path d="M55.5 85 l -.5 3 M58 84.8 l 0 3 M60.5 84.4 l .5 3" stroke="#c8102e" stroke-width="1.1" />
      <path d="M41 66.5 l 0 3.2 M47 68.2 l 0 3.4 M53 68.2 l 0 3.4" stroke="#fff" stroke-width="1.4" opacity=".8" />
    </g>

    <!-- drips -->
    <g fill="#6fb6ea">
      <path class="drip d1" d="M31 98 q -1.4 2.4 0 3.2 q 1.4 -.8 0 -3.2 Z" />
      <path class="drip d2" d="M69 97 q -1.4 2.4 0 3.2 q 1.4 -.8 0 -3.2 Z" />
      <path class="drip d3" d="M36 82 q -1.4 2.4 0 3.2 q 1.4 -.8 0 -3.2 Z" />
    </g>
  </svg>
</template>

<style scoped>
.snowman {
  overflow: visible;
}
.slump {
  transform-origin: 50px 121px;
  animation: slump 5s ease-in-out infinite;
}
.puddle {
  transform-origin: 50px 121px;
  animation: puddle 5s ease-in-out infinite;
}
.hat {
  transform-origin: 58px 39px;
  animation: slip 5s ease-in-out infinite;
}
.tear {
  animation: tear 2.6s ease-in infinite;
}
.drip {
  animation: drip 1.8s ease-in infinite;
}
.d2 { animation-delay: -0.6s; }
.d3 { animation-delay: -1.2s; animation-duration: 2.4s; }
@keyframes slump {
  0%, 100% { transform: scale(1, 1); }
  50% { transform: scale(1.025, 0.965); }
}
@keyframes puddle {
  0%, 100% { transform: scaleX(1); }
  50% { transform: scaleX(1.06); }
}
@keyframes slip {
  0%, 100% { transform: rotate(0deg) translate(0, 0); }
  50% { transform: rotate(5deg) translate(1.5px, 1px); }
}
@keyframes tear {
  0%, 20% { transform: translateY(0); opacity: 0; }
  30% { opacity: 1; }
  100% { transform: translateY(14px); opacity: 0; }
}
@keyframes drip {
  0% { transform: translateY(0); opacity: 0; }
  15% { opacity: 1; }
  100% { transform: translateY(20px); opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .slump, .puddle, .hat, .tear, .drip { animation: none; }
}
</style>
