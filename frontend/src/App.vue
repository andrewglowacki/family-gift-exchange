<script setup>
import { ref, watch } from "vue";
import { API_URL, toasts } from "./lib.js";
import FestiveScene from "./components/FestiveScene.vue";
import NewsTicker from "./components/NewsTicker.vue";

// Animations can be switched off (remembered on this device); reduced-motion users get a still scene anyway.
const animate = ref(localStorage.getItem("festive-animations") !== "off");
watch(animate, (on) => localStorage.setItem("festive-animations", on ? "on" : "off"));
</script>

<template>
  <FestiveScene v-if="animate" />
  <div class="page">
    <nav class="navbar navbar-festive">
      <div class="container">
        <span class="navbar-brand">🎄 Gift Exchange</span>
        <button class="btn btn-sm btn-link text-white-50 text-decoration-none" :title="animate ? 'Turn animations off' : 'Turn animations on'"
          @click="animate = !animate">
          <i class="bi" :class="animate ? 'bi-snow2' : 'bi-snow'"></i> {{ animate ? "Animations on" : "Animations off" }}
        </button>
      </div>
    </nav>
    <div class="candy-stripe"></div>
    <NewsTicker />
    <div v-if="!API_URL" class="container mt-3">
      <div class="alert alert-danger">No API URL configured: build with VITE_API_URL set.</div>
    </div>
    <router-view />
    <footer class="text-center text-muted small py-4">Made with ❤️ and a sprinkle of snow</footer>
  </div>
  <div class="toast-stack">
    <div v-for="t in toasts" :key="t.id" class="alert shadow mb-2" :class="'alert-' + t.kind">{{ t.text }}</div>
  </div>
</template>

<style scoped>
.page {
  position: relative;
  z-index: 1;
}
</style>
