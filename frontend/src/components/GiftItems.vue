<script setup>
defineProps({
  gifts: { type: Array, default: () => [] },
  empty: { type: String, default: "No gift ideas yet." },
});
</script>

<template>
  <ul v-if="gifts.length" class="gift-list">
    <li v-for="g in gifts" :key="g.id">
      <span class="fw-semibold">{{ g.text }}</span>
      <a v-if="g.link" :href="g.link" target="_blank" rel="noopener noreferrer" class="ms-2 small">
        <i class="bi bi-box-arrow-up-right"></i> link
      </a>
      <div v-if="g.notes" class="small text-muted ms-4">{{ g.notes }}</div>
    </li>
  </ul>
  <p v-else class="text-muted fst-italic mb-0">{{ empty }}</p>
</template>
