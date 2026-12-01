<script setup>
defineProps({ title: String, show: Boolean });
defineEmits(["close"]);
</script>

<template>
  <template v-if="show">
    <div class="modal-backdrop-vue" @click="$emit('close')"></div>
    <div class="modal d-block" tabindex="-1" @click.self="$emit('close')">
      <div class="modal-dialog modal-dialog-scrollable">
        <div class="modal-content card-festive">
          <div class="modal-header">
            <h5 class="modal-title">{{ title }}</h5>
            <button type="button" class="btn-close" @click="$emit('close')"></button>
          </div>
          <div class="modal-body"><slot></slot></div>
          <div class="modal-footer"><slot name="footer"></slot></div>
        </div>
      </div>
    </div>
  </template>
</template>
