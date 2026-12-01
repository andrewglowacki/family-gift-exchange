<script setup>
import { computed, ref, watch } from "vue";

const props = defineProps({ gifts: { type: Array, required: true }, saving: Boolean });
const emit = defineEmits(["save"]);

const rows = ref([]);
const blank = () => ({ id: null, text: "", link: "", notes: "" });
function reset() {
  rows.value = props.gifts.map((g) => ({ ...g }));
  if (!rows.value.length) rows.value.push(blank());
}
watch(() => props.gifts, reset, { immediate: true });

const add = () => rows.value.push(blank());
const remove = (i) => rows.value.splice(i, 1);
function move(i, d) {
  const j = i + d;
  const r = rows.value;
  if (j >= 0 && j < r.length) [r[i], r[j]] = [r[j], r[i]];
}

const clean = (list) =>
  list.filter((g) => g.text.trim()).map((g) => [g.text.trim(), (g.link || "").trim(), (g.notes || "").trim()]);
const dirty = computed(() => JSON.stringify(clean(rows.value)) !== JSON.stringify(clean(props.gifts)));
const save = () => emit("save", rows.value.filter((g) => g.text.trim()));
</script>

<template>
  <div>
    <div v-for="(g, i) in rows" :key="i" class="border rounded-3 p-2 mb-2 bg-light">
      <div class="row g-2 align-items-center">
        <div class="col-md-5">
          <input v-model="g.text" class="form-control" maxlength="200" placeholder="Gift idea, e.g. Cozy wool socks" />
        </div>
        <div class="col-md-3">
          <input v-model="g.link" class="form-control" maxlength="1000" placeholder="Link (optional)" />
        </div>
        <div class="col-md-3">
          <input v-model="g.notes" class="form-control" maxlength="300" placeholder="Size, colour… (optional)" />
        </div>
        <div class="col-md-1 text-end text-nowrap">
          <button class="btn btn-sm btn-link p-0 me-1" title="Move up" @click="move(i, -1)"><i class="bi bi-arrow-up"></i></button>
          <button class="btn btn-sm btn-link p-0 me-1" title="Move down" @click="move(i, 1)"><i class="bi bi-arrow-down"></i></button>
          <button class="btn btn-sm btn-link text-danger p-0" title="Remove" @click="remove(i)"><i class="bi bi-trash"></i></button>
        </div>
      </div>
    </div>
    <div class="d-flex gap-2 flex-wrap mt-3">
      <button class="btn btn-outline-success" @click="add"><i class="bi bi-plus-lg"></i> Add an idea</button>
      <button class="btn btn-xmas ms-auto" :disabled="!dirty || saving" @click="save">
        <span v-if="saving" class="spinner-border spinner-border-sm"></span>
        <i v-else class="bi bi-check2-circle"></i> Save my list
      </button>
      <button v-if="dirty" class="btn btn-outline-secondary" @click="reset">Undo changes</button>
    </div>
    <p v-if="dirty" class="small text-danger mt-2 mb-0">
      <i class="bi bi-exclamation-circle"></i> You have unsaved changes.
    </p>
  </div>
</template>
