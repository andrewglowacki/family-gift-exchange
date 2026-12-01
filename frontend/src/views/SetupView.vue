<script setup>
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { adminUrl, api, copy, toast } from "../lib.js";

const router = useRouter();
const form = reactive({
  password: "",
  exchangeName: `Family Christmas ${new Date().getFullYear()}`,
  name: "",
  email: "",
  participating: true,
});
const busy = ref(false);
const created = ref(null);

async function submit() {
  busy.value = true;
  try {
    created.value = await api("init", null, form);
    form.password = "";
  } catch (e) {
    toast(e.message, "danger");
  } finally {
    busy.value = false;
  }
}
const createdUrl = () => adminUrl(created.value.adminKey);
const go = () => router.push(`/admin/${created.value.adminKey}`);
</script>

<template>
  <div class="container pb-5">
    <div class="hero">
      <h1>🧝 Elf Workshop</h1>
      <p class="lead">Set up a new gift exchange. You'll get an organizer link to add everyone.</p>
    </div>
    <div class="row g-4 justify-content-center">
      <div class="col-lg-6">
        <div class="card card-festive red">
          <div class="card-header"><i class="bi bi-stars"></i> Start a new exchange</div>
          <div class="card-body">
            <div v-if="created">
              <p class="fw-bold text-success"><i class="bi bi-check-circle"></i> Your exchange is ready!</p>
              <p>
                This is your <b>organizer link</b>. Bookmark it{{ created.emailed ? " (we also emailed it to you)" : "" }}:
              </p>
              <div class="link-box border rounded p-2 mb-3 bg-light">{{ createdUrl() }}</div>
              <div class="d-flex gap-2">
                <button class="btn btn-outline-secondary" @click="copy(createdUrl())"><i class="bi bi-clipboard"></i> Copy</button>
                <button class="btn btn-xmas" @click="go">Open organizer page <i class="bi bi-arrow-right"></i></button>
              </div>
            </div>
            <form v-else @submit.prevent="submit">
              <div class="mb-2">
                <label class="form-label">Setup password</label>
                <input v-model="form.password" type="password" class="form-control" required autocomplete="off" />
              </div>
              <div class="mb-2">
                <label class="form-label">Exchange name</label>
                <input v-model="form.exchangeName" class="form-control" required maxlength="80" />
              </div>
              <div class="mb-2">
                <label class="form-label">Your name</label>
                <input v-model="form.name" class="form-control" required maxlength="80" />
              </div>
              <div class="mb-2">
                <label class="form-label">Your email</label>
                <input v-model="form.email" type="email" class="form-control" required />
              </div>
              <div class="form-check mb-3">
                <input v-model="form.participating" id="part" type="checkbox" class="form-check-input" />
                <label for="part" class="form-check-label">I'm taking part in the exchange too</label>
              </div>
              <button class="btn btn-xmas-red w-100" :disabled="busy">
                <span v-if="busy" class="spinner-border spinner-border-sm"></span> Create exchange
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
