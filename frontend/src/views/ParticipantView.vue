<script setup>
import { computed, ref, watch } from "vue";
import { api, toast, useTab } from "../lib.js";
import EveryoneList from "../components/EveryoneList.vue";
import GiftEditor from "../components/GiftEditor.vue";
import GiftItems from "../components/GiftItems.vue";

const props = defineProps({ accessKey: { type: String, required: true } });

const data = ref(null); // {ex, me, people, giveTo}: the whole page in one request
const error = ref("");
const { tab, redirect: redirectTab } = useTab(["mine", "giving", "all"]); // in the URL: refresh and Back work
const saving = ref(false);

async function load() {
  data.value = null;
  error.value = "";
  try {
    data.value = await api("load", props.accessKey);
    document.title = `${data.value.ex.name} · ${data.value.me.name}`;
  } catch (e) {
    error.value = e.message;
  }
}
watch(() => props.accessKey, load, { immediate: true });

const ex = computed(() => data.value?.ex);
const me = computed(() => data.value?.me);
const paired = computed(() => ex.value?.mode === "paired");
const launched = computed(() => ex.value?.status === "launched");
const byId = computed(() => Object.fromEntries((data.value?.people || []).map((p) => [p.id, p])));
const sortedPeople = computed(() =>
  [...(data.value?.people || [])].sort((a, b) => a.name.localeCompare(b.name)),
);
const giveTo = computed(() => byId.value[data.value?.giveTo]);
const chosen = computed(() => (me.value?.buyingFor || []).map((id) => byId.value[id]).filter(Boolean));
// The "buying for" tab appears when names are drawn, or (no drawing) once the member has picked someone.
const showGivingTab = computed(() => me.value?.participating && (paired.value || chosen.value.length > 0));
watch(showGivingTab, (show) => { if (!show && tab.value === "giving") redirectTab("all"); });

async function save(gifts) {
  saving.value = true;
  try {
    const res = await api("gifts", props.accessKey, { gifts });
    data.value.me.gifts = res.gifts;
    const mine = byId.value[me.value.id];
    if (mine) Object.assign(mine, res);
    toast("Your list is saved 🎁");
  } catch (e) {
    toast(e.message, "danger");
  } finally {
    saving.value = false;
  }
}

const choosing = ref(false);
/** One person at a time: checking someone new replaces the previous choice; checking them again clears it. */
async function toggleBuyingFor(id) {
  const previous = (me.value.buyingFor || [])[0];
  const ids = previous === id ? [] : [id];
  choosing.value = true;
  try {
    me.value.buyingFor = (await api("buyingFor", props.accessKey, { ids })).buyingFor;
    const name = byId.value[id].name;
    if (!ids.length) toast(`You're no longer marked as buying for ${name}`);
    else if (previous && byId.value[previous]) toast(`Switched: you're now buying for ${name} instead of ${byId.value[previous].name} 📬`);
    else toast(`If ${name} changes their list, we'll email it to you the next morning 📬`);
  } catch (e) {
    toast(e.message, "danger");
  } finally {
    choosing.value = false;
  }
}
</script>

<template>
  <div class="container py-4">
    <div v-if="error" class="alert alert-danger mt-4">
      <i class="bi bi-exclamation-triangle"></i> {{ error }}
      <div class="small mt-1">If you were sent a new link, use that one instead.</div>
    </div>
    <div v-else-if="!data" class="text-center py-5"><div class="spinner-border text-success"></div></div>
    <template v-else>
      <div class="hero pt-2 pb-3">
        <h1>{{ ex.name }}</h1>
        <p class="lead mb-1">Merry Christmas, <b>{{ me.name }}</b>! 🎅</p>
        <p class="small text-muted mb-0">
          <span v-if="ex.budget" class="me-3"><i class="bi bi-cash-coin"></i> Budget: {{ ex.budget }}</span>
          <span v-if="ex.eventDate"><i class="bi bi-calendar-heart"></i> {{ ex.eventDate }}</span>
        </p>
      </div>
      <div v-if="ex.message && launched" class="alert alert-warning border-2" style="white-space: pre-wrap">
        <b><i class="bi bi-megaphone"></i> From the organizers:</b><br />{{ ex.message }}
      </div>

      <ul class="nav nav-pills justify-content-center mb-4 gap-2">
        <li class="nav-item">
          <button class="nav-link" :class="{ active: tab === 'mine' }" @click="tab = 'mine'"><i class="bi bi-list-stars"></i> My wish list</button>
        </li>
        <li v-if="showGivingTab" class="nav-item">
          <button class="nav-link" :class="{ active: tab === 'giving' }" @click="tab = 'giving'"><i class="bi bi-gift"></i> Who I'm buying for</button>
        </li>
        <li class="nav-item">
          <button class="nav-link" :class="{ active: tab === 'all' }" @click="tab = 'all'"><i class="bi bi-people"></i> Everyone's lists</button>
        </li>
      </ul>

      <div v-show="tab === 'mine'">
        <div v-if="!me.participating" class="alert alert-info">
          You're not taking part in this exchange, so your list isn't shown to anyone.
        </div>
        <div class="card card-festive">
          <div class="card-header"><i class="bi bi-pencil-square"></i> My gift ideas</div>
          <div class="card-body">
            <p class="text-muted small">Everyone in the exchange can see this list. Add at least 3 ideas, most wanted first.</p>
            <GiftEditor :gifts="me.gifts" :saving="saving" @save="save" />
          </div>
        </div>
      </div>

      <div v-if="tab === 'giving' && showGivingTab">
        <template v-if="paired">
          <div v-if="!launched" class="alert alert-info text-center">
            <i class="bi bi-hourglass-split"></i> Names haven't been drawn yet. Check back after the organizers send out the invitations!
          </div>
          <div v-else-if="!giveTo" class="alert alert-warning text-center">
            You haven't been paired with anyone yet. The organizers may still be finishing the draw.
          </div>
          <div v-else class="assignment-card p-4">
            <div class="text-center mb-3">
              <div class="text-muted">🤫 Shh, it's a secret! You're buying for</div>
              <div class="assignment-name">{{ giveTo.name }}</div>
            </div>
            <h5 class="festive-title">Their wish list</h5>
            <GiftItems :gifts="giveTo.gifts" empty="They haven't added any ideas yet. Check back soon!" />
          </div>
        </template>
        <template v-else>
          <p class="text-muted text-center">You'll get an email whenever they update their list.
            To change who you're buying for, use the buttons on <a href="#" @click.prevent="tab = 'all'">Everyone's lists</a>.</p>
          <div v-for="p in chosen" :key="p.id" class="assignment-card p-4 mb-3">
            <div class="text-center mb-3">
              <div class="text-muted">You're buying for</div>
              <div class="assignment-name">{{ p.name }}</div>
            </div>
            <GiftItems :gifts="p.gifts" empty="They haven't added any ideas yet. Check back soon!" />
          </div>
        </template>
      </div>

      <div v-if="tab === 'all'">
        <p class="text-muted text-center">
          Everyone's wish lists. Nobody can see who's buying for whom.
          <span v-if="!paired && me.participating"><br />Buying for someone? Check them below and, whenever their list changes, we'll email it to you the next morning. You can pick one person.</span>
        </p>
        <EveryoneList :people="sortedPeople" :me-id="me.id" :can-choose="!paired && me.participating"
          :chosen="me.buyingFor || []" :busy="choosing" @toggle="toggleBuyingFor" />
      </div>
    </template>
  </div>
</template>
