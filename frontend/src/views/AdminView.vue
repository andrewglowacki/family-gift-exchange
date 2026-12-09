<script setup>
import { computed, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { adminUrl, api, copy, fmtDate, memberUrl, parseImport, toast, useTab } from "../lib.js";
import AppModal from "../components/AppModal.vue";
import EveryoneList from "../components/EveryoneList.vue";
import GiftItems from "../components/GiftItems.vue";

const props = defineProps({ accessKey: { type: String, required: true } });
const router = useRouter();
const MIN_IDEAS = 3;

// State comes from one `load` call; every change after that merges only what the server returns.
const ex = ref(null);
const people = ref([]);
const meId = ref(null);
const error = ref("");
const { tab } = useTab(["people", "pairs", "send", "lists", "settings"]); // in the URL: refresh and Back work
const busy = ref(false);
const editing = ref(null); // person form in the modal
const viewing = ref(null); // person whose wish list is shown in a modal
const importing = ref(null); // {text, family, participating}
const reveal = ref(false);
const settings = reactive({ name: "", mode: "paired", budget: "", eventDate: "", message: "", reminders: false });
const lastResult = ref(null);

function setEx(next) {
  ex.value = next;
  Object.assign(settings, {
    name: next.name, mode: next.mode, budget: next.budget || "", eventDate: next.eventDate || "",
    message: next.message || "", reminders: !!next.reminders,
  });
  document.title = `${next.name} · Organizer`;
}

function mergePeople(changed) {
  const list = [...people.value];
  for (const p of changed) {
    const i = list.findIndex((x) => x.id === p.id);
    if (i >= 0) list[i] = p;
    else list.push(p);
  }
  people.value = list;
}

/** Run an operation; `onOk(res)` applies the result locally. Handles the "you changed your own access" cases. */
async function call(op, args, onOk, okMsg) {
  busy.value = true;
  try {
    const res = await api(op, props.accessKey, args);
    if (res.removedSelf) {
      toast("You are no longer an organizer of this exchange.", "warning");
      router.push("/");
      return null;
    }
    if (res.newAdminKey) {
      toast("You have a new organizer link. The old one no longer works. Bookmark this page again!", "warning");
      linking.value = null;
      router.replace({ path: `/admin/${res.newAdminKey}`, query: router.currentRoute.value.query });
      return null;
    }
    onOk?.(res);
    (res.warnings || []).forEach((w) => toast(w, "warning"));
    if (okMsg) toast(typeof okMsg === "function" ? okMsg(res) : okMsg);
    return res;
  } catch (e) {
    if (!ex.value) error.value = e.message;
    else toast(e.message, "danger");
    return null;
  } finally {
    busy.value = false;
  }
}

watch(
  () => props.accessKey,
  () => {
    ex.value = null;
    error.value = "";
    call("load", {}, (res) => {
      setEx(res.ex);
      people.value = res.people;
      meId.value = res.meId;
    });
  },
  { immediate: true },
);

const byId = computed(() => Object.fromEntries(people.value.map((p) => [p.id, p])));
const me = computed(() => byId.value[meId.value]);
const participants = computed(() => people.value.filter((p) => p.participating));
const paired = computed(() => ex.value?.mode === "paired");
const needIdeas = computed(() => participants.value.filter((p) => (p.gifts || []).length < MIN_IDEAS));

/** Same rules as the server: are the drawn pairings still valid for the current people, families and pins? */
const pairingStatus = computed(() => {
  const pairs = ex.value?.pairings || {};
  const givers = Object.keys(pairs);
  if (!givers.length) return { state: "none" };
  const ids = new Set(participants.value.map((p) => p.id));
  const receivers = new Set(Object.values(pairs));
  if (givers.length !== ids.size || !givers.every((g) => ids.has(g)) || receivers.size !== ids.size || ![...receivers].every((r) => ids.has(r)))
    return { state: "stale", reason: "The list of participants changed since names were drawn." };
  for (const [g, r] of Object.entries(pairs)) {
    const giver = byId.value[g];
    const receiver = byId.value[r];
    if (giver.pinnedTo) {
      if (giver.pinnedTo !== r) return { state: "stale", reason: `${giver.name}'s pin changed since names were drawn.` };
      continue;
    }
    const fam = (giver.family || "").trim().toLowerCase();
    if (fam && fam === (receiver.family || "").trim().toLowerCase())
      return { state: "stale", reason: "Families changed since names were drawn." };
  }
  return { state: "ok" };
});
const pairs = computed(() =>
  Object.entries(ex.value?.pairings || {})
    .map(([g, r]) => ({ giver: byId.value[g], receiver: byId.value[r] }))
    .filter((x) => x.giver && x.receiver)
    .sort((a, b) => a.giver.name.localeCompare(b.giver.name)),
);
/** Wish-lists-only mode: who each member chose to buy for (one person each), who nobody has chosen, and clashes. */
const chosenPairs = computed(() =>
  [...participants.value]
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((p) => ({
      giver: p,
      receivers: (p.buyingFor || []).map((id) => byId.value[id]).filter((r) => r && r.participating && r.id !== p.id).slice(0, 1),
    })),
);
const clashes = computed(() => {
  const claimedBy = {};
  for (const x of chosenPairs.value) for (const r of x.receivers) (claimedBy[r.id] ||= []).push(x.giver);
  return Object.entries(claimedBy)
    .filter(([, givers]) => givers.length > 1)
    .map(([rid, givers]) => ({ receiver: byId.value[rid], givers }))
    .sort((a, b) => a.receiver.name.localeCompare(b.receiver.name));
});
const clashIds = computed(() => new Set(clashes.value.map((c) => c.receiver.id)));
const uncovered = computed(() => {
  const covered = new Set(chosenPairs.value.flatMap((x) => x.receivers.map((r) => r.id)));
  return participants.value.filter((p) => !covered.has(p.id)).sort((a, b) => a.name.localeCompare(b.name));
});
const everyonePeople = computed(() =>
  [...participants.value].sort((a, b) => a.name.localeCompare(b.name)),
);
const families = computed(() => [...new Set(people.value.map((p) => p.family).filter(Boolean))].sort());
const pinOptions = computed(() => {
  const e = editing.value;
  if (!e) return [];
  const taken = new Set(people.value.filter((p) => p.pinnedTo && p.id !== e.id).map((p) => p.pinnedTo));
  return participants.value.filter((p) => p.id !== e.id).map((p) => ({ ...p, taken: taken.has(p.id) }));
});

// ---------------------------------------------------------------- people

const blankPerson = (family = "") => ({
  id: null, name: "", email: "", family, participating: true, isAdmin: false, notifyOnChanges: false, pinnedTo: "",
  notifyOnClaims: true, claimsShowName: true,
});
const openAdd = () => (editing.value = blankPerson());
const openEdit = (p) => (editing.value = { ...p, pinnedTo: p.pinnedTo || "" });
// Organizers can demote others, never themselves (the server enforces this too).
const isSelfAdmin = computed(() => editing.value?.id === meId.value && byId.value[meId.value]?.isAdmin);

async function savePerson() {
  const p = editing.value;
  const body = {
    ...(p.id ? { id: p.id } : {}), name: p.name, email: p.email, family: p.family, participating: p.participating,
    isAdmin: p.isAdmin, notifyOnChanges: p.isAdmin && p.notifyOnChanges, pinnedTo: p.pinnedTo || null,
    notifyOnClaims: p.notifyOnClaims !== false, claimsShowName: p.claimsShowName !== false,
  };
  const res = await call("people", { people: [body] }, (r) => mergePeople(r.people),
    (r) => (r.people.length ? `${p.name} ${p.id ? "updated" : "added 🎄"}` : null));
  // After adding, keep the form open (same family pre-filled) for quickly adding the next person.
  if (res) editing.value = p.id ? null : blankPerson(p.family);
}

const importPreview = computed(() => (importing.value ? parseImport(importing.value.text) : { rows: [], errors: [] }));
async function runImport() {
  const { family, participating } = importing.value;
  const rows = importPreview.value.rows.map((r) => ({ ...r, family, participating }));
  const res = await call("people", { people: rows }, (r) => mergePeople(r.people),
    (r) => `Imported ${r.people.length} ${r.people.length === 1 ? "person" : "people"} 🎄`);
  if (res) importing.value = null;
}

function demote(p) {
  if (!confirm(`Remove ${p.name}'s organizer access? Their organizer link stops working immediately. `
    + "They keep their gift page and wish list.")) return;
  call("people", { people: [{ id: p.id, isAdmin: false }] }, (r) => mergePeople(r.people),
    `${p.name} is no longer an organizer`);
}

function removePerson(p) {
  if (!confirm(`Remove ${p.name} from the exchange? Their wish list and links will be deleted.`)) return;
  call("remove", { id: p.id }, () => {
    people.value = people.value.filter((x) => x.id !== p.id).map((x) => (x.pinnedTo === p.id ? { ...x, pinnedTo: null } : x));
  }, `${p.name} removed`);
}

// Emailing or replacing a link opens a dialog whose buttons say exactly what happens (no OK/Cancel popups,
// where OK is easy to click by reflex and sends an email).
const linking = ref(null); // {p, kind, action}
const linkWhat = (kind) => (kind === "admin" ? "organizer link" : "gift page link");
const link = (p, kind, action) => (linking.value = { p, kind, action });

async function doLink(send) {
  const { p, kind, action } = linking.value;
  const res = await call("link", { id: p.id, kind, action, send }, (r) => r.person && mergePeople([r.person]),
    send ? `Sent to ${p.email} ✉️` : "New link made. Nothing was emailed.");
  if (res !== null) linking.value = null;
}

function toggleClaims(p) {
  call("people", { people: [{ id: p.id, notifyOnClaims: !p.notifyOnClaims }] }, (r) => mergePeople(r.people),
    !p.notifyOnClaims ? "They'll be told when two people pick the same person" : "Double-pick alerts turned off");
}

function toggleNotify(p) {
  call("people", { people: [{ id: p.id, notifyOnChanges: !p.notifyOnChanges }] }, (r) => mergePeople(r.people),
    !p.notifyOnChanges ? "They'll get a morning summary of any wish-list changes" : "List-change summaries turned off");
}

// ---------------------------------------------------------------- pairings, launch, reminders, settings

function draw() {
  const again = pairingStatus.value.state !== "none";
  const launchedWarn = ex.value.status === "launched"
    ? "\n\nInvitations have already gone out: everyone will get a NEW person and you'll need to re-send invitations." : "";
  if (again && !confirm(`Re-draw all names?${launchedWarn}`)) return;
  call("draw", {}, (r) => Object.assign(ex.value, r), "Names drawn! 🎅");
}
function undraw() {
  if (confirm("Clear the drawn names?")) call("undraw", {}, (r) => Object.assign(ex.value, r), "Cleared");
}

async function launch() {
  const n = participants.value.length;
  const relaunch = ex.value.status === "launched";
  const st = pairingStatus.value.state;
  let msg = `${relaunch ? "Re-send invitation emails" : "Send invitation emails"} to ${n} ${n === 1 ? "person" : "people"}?`;
  if (paired.value && st === "none") msg += "\n\nNames will be drawn automatically first.";
  if (paired.value && st === "stale")
    msg += relaunch ? "\n\n⚠️ The drawn names are out of date and will be RE-DRAWN: everyone gets a new person."
      : "\n\nThe drawn names are out of date and will be re-drawn first.";
  msg += "\n\nOrganizers are CC'd on every invitation.";
  if (!confirm(msg)) return;
  const res = await call("launch", { message: settings.message }, (r) => {
    setEx(r.ex);
    people.value = people.value.map((p) => (r.invited[p.id] ? { ...p, invitedAt: r.invited[p.id] } : p));
  }, (r) => `Invitations sent to ${Object.keys(r.invited).length} 🎉`);
  if (res) {
    lastResult.value = res;
    if (res.failed.length) toast(`Couldn't email: ${res.failed.join(", ")}`, "danger");
  }
}

function remindNow() {
  const n = needIdeas.value.length;
  if (!confirm(`Email a reminder (with a festive joke) to the ${n} ${n === 1 ? "person" : "people"} with fewer than ${MIN_IDEAS} ideas?`)) return;
  call("remind", {}, (r) => {
    people.value = people.value.map((p) => (r.reminded[p.id] ? { ...p, lastRemindedAt: r.reminded[p.id] } : p));
  }, (r) => `Reminded ${Object.keys(r.reminded).length} ${Object.keys(r.reminded).length === 1 ? "person" : "people"} 🦌`);
}

const saveSettings = () => call("settings", { ...settings }, (r) => setEx(r.ex), "Settings saved");
const copyThisPage = () => copy(window.location.href, "Organizer link");
</script>

<template>
  <div class="container py-4">
    <div v-if="error" class="alert alert-danger mt-4"><i class="bi bi-exclamation-triangle"></i> {{ error }}</div>
    <div v-else-if="!ex" class="text-center py-5"><div class="spinner-border text-success"></div></div>
    <template v-else>
      <div class="d-flex flex-wrap align-items-center gap-3 mb-3">
        <div>
          <h1 class="mb-0" style="color: var(--xmas-red)">{{ ex.name }}</h1>
          <div class="small text-muted">
            Organizer page · Hi {{ me?.name }}! ·
            <span class="badge" :class="ex.status === 'launched' ? 'bg-success' : 'bg-secondary'">
              {{ ex.status === "launched" ? "Invitations sent" : "Draft" }}</span>
            <span class="badge bg-light text-dark border ms-1">{{ paired ? "Names drawn (Secret Santa)" : "Wish lists only, no drawing" }}</span>
            <span v-if="ex.reminders" class="badge bg-light text-dark border ms-1"><i class="bi bi-alarm"></i> weekly reminders</span>
          </div>
        </div>
        <div class="ms-auto d-flex gap-2">
          <a v-if="me" class="btn btn-outline-success" :href="memberUrl(me.pk)" target="_blank"><i class="bi bi-person-heart"></i> My gift page</a>
          <button class="btn btn-outline-secondary" title="Copy this organizer link" @click="copyThisPage"><i class="bi bi-bookmark-star"></i></button>
        </div>
      </div>
      <div class="alert alert-light border small">
        <i class="bi bi-shield-lock"></i> Keep this page's link private: it gives full organizer access. Bookmark it!
      </div>

      <ul class="nav nav-pills mb-4 gap-2 flex-wrap">
        <li class="nav-item"><button class="nav-link" :class="{ active: tab === 'people' }" @click="tab = 'people'">
          <i class="bi bi-people"></i> People <span class="badge bg-light text-dark">{{ people.length }}</span></button></li>
        <li class="nav-item"><button class="nav-link" :class="{ active: tab === 'pairs' }" @click="tab = 'pairs'">
          <template v-if="paired"><i class="bi bi-shuffle"></i> Drawn names
            <i v-if="pairingStatus.state === 'stale'" class="bi bi-exclamation-triangle-fill text-warning"></i></template>
          <template v-else><i class="bi bi-arrow-left-right"></i> Who's buying for whom
            <i v-if="clashes.length" class="bi bi-exclamation-triangle-fill text-warning" title="Two people picked the same person"></i></template></button></li>
        <li class="nav-item"><button class="nav-link" :class="{ active: tab === 'send' }" @click="tab = 'send'"><i class="bi bi-send"></i> Invitations &amp; reminders</button></li>
        <li class="nav-item"><button class="nav-link" :class="{ active: tab === 'lists' }" @click="tab = 'lists'"><i class="bi bi-list-stars"></i> Wish lists</button></li>
        <li class="nav-item"><button class="nav-link" :class="{ active: tab === 'settings' }" @click="tab = 'settings'"><i class="bi bi-gear"></i> Settings</button></li>
      </ul>

      <!-- PEOPLE -->
      <div v-if="tab === 'people'">
        <div class="d-flex flex-wrap gap-2 mb-3 align-items-center">
          <p class="text-muted small mb-0 me-auto" style="flex: 1 1 320px">
            Organizers get their own organizer link by email.
            <span v-if="paired">To keep relatives from drawing each other, give them the same <b>family</b> (optional) with Edit.</span>
          </p>
          <button class="btn btn-outline-success text-nowrap" @click="importing = { text: '', family: '', participating: true }">
            <i class="bi bi-card-list"></i> Import list</button>
          <button class="btn btn-xmas text-nowrap" @click="openAdd"><i class="bi bi-person-plus"></i> Add person</button>
        </div>
        <div class="list-group card-festive">
          <div v-if="!people.length" class="list-group-item text-muted">No one yet. Add people one at a time, or paste a whole list with <b>Import list</b>.</div>
          <div v-for="p in people" :key="p.id" class="list-group-item d-flex flex-wrap align-items-center gap-2 py-3">
            <div class="flex-grow-1" style="min-width: 220px">
              <div class="fw-bold">
                {{ p.name }}
                <span v-if="p.isAdmin" class="badge badge-admin ms-1"><i class="bi bi-star-fill"></i> organizer</span>
                <span v-if="!p.participating" class="badge bg-secondary ms-1">not participating</span>
                <span v-if="p.isAdmin && p.notifyOnChanges" class="badge bg-info text-dark ms-1" title="Gets a morning summary of wish-list changes"><i class="bi bi-bell"></i></span>
                <span v-if="p.isAdmin && !paired && p.notifyOnClaims" class="badge bg-warning text-dark ms-1"
                  :title="`Told when two people pick the same person${p.claimsShowName ? '' : ' (without saying who was picked)'}`"><i class="bi bi-people"></i></span>
              </div>
              <div class="small text-muted">
                {{ p.email }}
                <span v-if="paired && p.family" class="ms-2" title="Used only when drawing names"><i class="bi bi-house-heart"></i> {{ p.family }}</span>
                <span v-if="p.pinnedTo && byId[p.pinnedTo]" class="ms-2"><i class="bi bi-pin-angle"></i> always gives to {{ byId[p.pinnedTo].name }}</span>
              </div>
              <div class="small text-muted">
                <span class="me-3" :class="{ 'text-danger': p.participating && (p.gifts || []).length < MIN_IDEAS }">
                  <i class="bi bi-gift"></i> {{ (p.gifts || []).length }} idea{{ (p.gifts || []).length === 1 ? "" : "s" }}</span>
                <span v-if="p.invitedAt" class="me-3"><i class="bi bi-envelope-check"></i> invited {{ fmtDate(p.invitedAt) }}</span>
                <span v-else class="me-3"><i class="bi bi-envelope"></i> not invited yet</span>
                <span v-if="p.lastRemindedAt"><i class="bi bi-alarm"></i> reminded {{ fmtDate(p.lastRemindedAt) }}</span>
              </div>
            </div>
            <div class="btn-group">
              <button class="btn btn-sm btn-outline-success" @click="openEdit(p)"><i class="bi bi-pencil"></i> Edit</button>
              <button class="btn btn-sm btn-outline-success dropdown-toggle dropdown-toggle-split" data-bs-toggle="dropdown" aria-label="More actions"></button>
              <ul class="dropdown-menu dropdown-menu-end">
                <li><h6 class="dropdown-header">Gift page link</h6></li>
                <li><button class="dropdown-item" @click="viewing = p"><i class="bi bi-eye"></i> View wish list</button></li>
                <li v-if="!ex.emailsClosed"><button class="dropdown-item" @click="link(p, 'member', 'send')"><i class="bi bi-envelope"></i> Email link {{ p.invitedAt ? "again" : "now" }}…</button></li>
                <li><button class="dropdown-item" @click="copy(memberUrl(p.pk))"><i class="bi bi-clipboard"></i> Copy link</button></li>
                <li><button class="dropdown-item" @click="link(p, 'member', 'new')"><i class="bi bi-arrow-repeat"></i> Make new link…</button></li>
                <template v-if="p.isAdmin">
                  <li><hr class="dropdown-divider" /></li>
                  <li><h6 class="dropdown-header">Organizer link</h6></li>
                  <li v-if="!ex.emailsClosed"><button class="dropdown-item" @click="link(p, 'admin', 'send')"><i class="bi bi-envelope-paper"></i> Email organizer link…</button></li>
                  <li v-if="p.ak"><button class="dropdown-item" @click="copy(adminUrl(p.ak), 'Organizer link')"><i class="bi bi-clipboard"></i> Copy organizer link</button></li>
                  <li><button class="dropdown-item" @click="link(p, 'admin', 'new')"><i class="bi bi-arrow-repeat"></i> Make new organizer link…</button></li>
                  <li><button class="dropdown-item" @click="toggleNotify(p)"><i class="bi bi-bell"></i> {{ p.notifyOnChanges ? "Stop" : "Start" }} daily list-change summary</button></li>
                  <li v-if="!paired"><button class="dropdown-item" @click="toggleClaims(p)"><i class="bi bi-people"></i> {{ p.notifyOnClaims ? "Stop" : "Start" }} double-pick alerts</button></li>
                  <li v-if="p.id !== meId"><button class="dropdown-item text-danger" @click="demote(p)"><i class="bi bi-star"></i> Remove organizer access</button></li>
                </template>
                <template v-if="p.id !== meId">
                  <li><hr class="dropdown-divider" /></li>
                  <li><button class="dropdown-item text-danger" @click="removePerson(p)"><i class="bi bi-trash"></i> Remove</button></li>
                </template>
              </ul>
            </div>
          </div>
        </div>
      </div>

      <!-- DRAWN NAMES -->
      <div v-if="tab === 'pairs' && paired">
        <div v-if="pairingStatus.state === 'stale'" class="alert alert-warning">
          <i class="bi bi-exclamation-triangle"></i> <b>The drawn names are out of date.</b> {{ pairingStatus.reason }}
          Re-draw to fix them{{ ex.status === "launched" ? ", then re-send invitations so everyone sees their new person" : "" }}.
        </div>
        <div class="d-flex flex-wrap gap-2 mb-3 align-items-center">
          <button class="btn btn-xmas-red" :disabled="busy || participants.length < 2" @click="draw">
            <i class="bi bi-shuffle"></i> {{ pairingStatus.state === "none" ? "Draw names" : "Re-draw names" }}</button>
          <button v-if="pairingStatus.state !== 'none'" class="btn btn-outline-secondary" :disabled="busy" @click="undraw">Clear</button>
          <div class="form-check form-switch ms-auto">
            <input v-model="reveal" class="form-check-input" type="checkbox" id="reveal" />
            <label class="form-check-label" for="reveal">Show who has whom</label>
          </div>
        </div>
        <p class="small text-muted">
          Nobody draws themselves, or anyone given the same family. To force a pairing, edit a person and set
          <i>Always gives to</i>. Members only see their person after invitations are sent.
        </p>
        <div v-if="pairingStatus.state === 'none'" class="text-muted fst-italic">
          Names haven't been drawn yet. (They'll be drawn automatically when you send invitations.)
        </div>
        <template v-else>
          <p v-if="!reveal" class="text-muted small"><i class="bi bi-eye-slash"></i> Hidden so you don't spoil your own surprise.</p>
          <div class="card card-festive">
            <ul class="list-group list-group-flush" :class="{ 'reveal-blur': !reveal }">
              <li v-for="x in pairs" :key="x.giver.id" class="list-group-item d-flex align-items-center">
                <span class="fw-semibold">{{ x.giver.name }}</span>
                <i class="bi bi-arrow-right mx-3 text-danger"></i> 🎁
                <span class="fw-semibold ms-2">{{ x.receiver.name }}</span>
                <i v-if="x.giver.pinnedTo" class="bi bi-pin-angle ms-2 text-muted" title="Pinned"></i>
              </li>
            </ul>
          </div>
          <p class="small text-muted mt-2">Drawn {{ fmtDate(ex.pairingsDrawnAt) }}</p>
        </template>
      </div>

      <!-- WHO'S BUYING FOR WHOM (wish lists only: members choose for themselves) -->
      <div v-if="tab === 'pairs' && !paired">
        <div class="d-flex flex-wrap gap-2 mb-3 align-items-center">
          <p class="small text-muted mb-0 me-auto">
            Names aren't drawn in this exchange. Each member can check <i>"I'm buying for…"</i> on one person's wish list,
            and the next morning gets that person's list by email whenever it changes. Only organizers can see this page.
            If two people pick the same person, organizers are emailed about it at 7 am.
          </p>
          <div class="form-check form-switch">
            <input v-model="reveal" class="form-check-input" type="checkbox" id="reveal2" />
            <label class="form-check-label" for="reveal2">Show who has whom</label>
          </div>
        </div>
        <div v-if="clashes.length" class="alert alert-warning">
          <i class="bi bi-exclamation-triangle"></i>
          <b>{{ clashes.length === 1 ? "Someone has" : `${clashes.length} people have` }} been picked by more than one person.</b>
          Members can't see each other's choices, so they won't know. You may want to have a quiet word.
          <span v-if="!reveal">Turn on "Show who has whom" to see the details.</span>
        </div>
        <p v-if="!reveal" class="text-muted small"><i class="bi bi-eye-slash"></i> Hidden so you don't spoil your own surprise.</p>
        <div :class="{ 'reveal-blur': !reveal }">
          <div class="row g-3">
            <div v-if="clashes.length" class="col-12">
              <div class="card card-festive red">
                <div class="card-header"><i class="bi bi-people-fill"></i> Picked by more than one person</div>
                <ul class="list-group list-group-flush">
                  <li v-for="c in clashes" :key="c.receiver.id" class="list-group-item">
                    <span class="badge bg-danger me-2">🎁 {{ c.receiver.name }}</span>
                    is being bought for by <b>{{ c.givers.map((g) => g.name).join(" and ") }}</b>
                  </li>
                </ul>
              </div>
            </div>
            <div class="col-lg-7">
              <div class="card card-festive h-100">
                <div class="card-header"><i class="bi bi-gift"></i> Who's buying for whom</div>
                <ul class="list-group list-group-flush">
                  <li v-for="x in chosenPairs" :key="x.giver.id" class="list-group-item">
                    <span class="fw-semibold">{{ x.giver.name }}</span>
                    <i class="bi bi-arrow-right mx-2 text-danger"></i>
                    <span v-if="!x.receivers.length" class="text-muted fst-italic">hasn't picked anyone yet</span>
                    <span v-for="r in x.receivers" :key="r.id" class="badge me-1" :class="clashIds.has(r.id) ? 'bg-danger' : 'badge-family'"
                      :title="clashIds.has(r.id) ? 'Also picked by someone else' : ''">🎁 {{ r.name }}<i v-if="clashIds.has(r.id)" class="bi bi-exclamation-triangle-fill ms-1"></i></span>
                  </li>
                </ul>
              </div>
            </div>
            <div class="col-lg-5">
              <div class="card card-festive red h-100">
                <div class="card-header"><i class="bi bi-person-exclamation"></i> Nobody buying for them yet</div>
                <div class="card-body">
                  <p v-if="!uncovered.length" class="mb-0">🎉 Everyone has at least one person buying for them.</p>
                  <template v-else>
                    <span v-for="p in uncovered" :key="p.id" class="badge bg-secondary me-1 mb-1">{{ p.name }}</span>
                  </template>
                  <hr />
                  <div class="small text-muted">
                    {{ chosenPairs.filter((x) => x.receivers.length).length }} of {{ chosenPairs.length }} members have picked someone.
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- INVITATIONS & REMINDERS -->
      <div v-if="tab === 'send'">
        <div v-if="ex.emailsClosed" class="alert alert-secondary">
          <i class="bi bi-envelope-slash"></i> Christmas Eve has passed, so this exchange doesn't send emails any more.
          Links still work: copy them from the menu next to each name on the People tab.
        </div>
        <div class="card card-festive red mb-4">
          <div class="card-header"><i class="bi bi-send"></i> {{ ex.status === "launched" ? "Re-send invitations" : "Start the exchange" }}</div>
          <div class="card-body">
            <p>
              Each of the <b>{{ participants.length }}</b> members gets an email with their personal link and instructions.
              Organizers are CC'd on every email.
              <span v-if="paired">Names are drawn first if needed, and each person will see who they're buying for.</span>
              <span v-else>Names aren't drawn: people share wish lists, and can choose who they're buying for themselves.</span>
            </p>
            <label class="form-label fw-semibold">Message from the organizers (optional)</label>
            <textarea v-model="settings.message" class="form-control mb-3" rows="4" maxlength="2000"
              placeholder="e.g. We'll open presents at Grandma's on Christmas Eve. Please keep gifts around $50!"></textarea>
            <button class="btn btn-xmas-red btn-lg" :disabled="busy || ex.emailsClosed || !participants.length" @click="launch">
              <span v-if="busy" class="spinner-border spinner-border-sm"></span>
              <i v-else class="bi bi-envelope-paper-heart"></i> {{ ex.status === "launched" ? "Re-send to everyone" : "Send invitations" }}
            </button>
            <p v-if="ex.launchedAt" class="small text-muted mt-2 mb-0">
              First sent {{ fmtDate(ex.launchedAt) }}. To email one person, use the menu next to their name on the People tab.
            </p>
            <div v-if="lastResult" class="alert mt-3" :class="lastResult.failed.length ? 'alert-warning' : 'alert-success'">
              Sent to {{ Object.keys(lastResult.invited).length }}.
              <span v-if="lastResult.failed.length">Failed: {{ lastResult.failed.join(", ") }}</span>
            </div>
          </div>
        </div>

        <div class="card card-festive">
          <div class="card-header"><i class="bi bi-alarm"></i> Reminders</div>
          <div class="card-body">
            <p class="mb-2">
              <b>{{ needIdeas.length }}</b> {{ needIdeas.length === 1 ? "member has" : "members have" }} fewer than {{ MIN_IDEAS }} gift ideas<span
                v-if="needIdeas.length">: {{ needIdeas.map((p) => p.name).join(", ") }}</span>.
            </p>
            <div class="form-check form-switch mb-3">
              <input v-model="settings.reminders" class="form-check-input" type="checkbox" id="rem" :disabled="busy || ex.emailsClosed"
                @change="call('settings', { reminders: settings.reminders }, (r) => setEx(r.ex), settings.reminders ? 'Weekly reminders on 🦌' : 'Weekly reminders off')" />
              <label class="form-check-label" for="rem">
                Email them a reminder <b>every week</b> (with a silly Christmas joke) until they have {{ MIN_IDEAS }} ideas
              </label>
            </div>
            <button class="btn btn-outline-success" :disabled="busy || ex.emailsClosed || ex.status !== 'launched' || !needIdeas.length" @click="remindNow">
              <i class="bi bi-send"></i> Send reminders now</button>
            <span v-if="ex.status !== 'launched'" class="small text-muted ms-2">Available after invitations go out. Weekly reminders also only start then.</span>
          </div>
        </div>
      </div>

      <!-- LISTS -->
      <div v-if="tab === 'lists'">
        <p class="text-muted">This is what everyone sees on the main list.</p>
        <EveryoneList :people="everyonePeople" :me-id="meId" />
      </div>

      <!-- SETTINGS -->
      <div v-if="tab === 'settings'">
        <div class="card card-festive">
          <div class="card-header"><i class="bi bi-gear"></i> Exchange settings</div>
          <div class="card-body">
            <div class="mb-3"><label class="form-label">Exchange name</label><input v-model="settings.name" class="form-control" maxlength="80" /></div>
            <div class="mb-3">
              <label class="form-label d-block">Type of exchange</label>
              <div class="form-check">
                <input v-model="settings.mode" class="form-check-input" type="radio" value="paired" id="m1" />
                <label class="form-check-label" for="m1"><b>Draw names (Secret Santa)</b>: everyone is assigned one person to buy for</label>
              </div>
              <div class="form-check">
                <input v-model="settings.mode" class="form-check-input" type="radio" value="unpaired" id="m2" />
                <label class="form-check-label" for="m2"><b>Wish lists only</b>: no drawing. People can pick who they're buying for and get emails when those lists change.</label>
              </div>
            </div>
            <div class="row g-3 mb-3">
              <div class="col-sm-6"><label class="form-label">Budget (optional)</label>
                <input v-model="settings.budget" class="form-control" maxlength="60" placeholder="e.g. $50" /></div>
              <div class="col-sm-6"><label class="form-label">Exchange date (optional)</label>
                <input v-model="settings.eventDate" class="form-control" maxlength="60" placeholder="e.g. Dec 24, 6pm at Grandma's" /></div>
            </div>
            <div class="mb-3">
              <label class="form-label">Message from the organizers</label>
              <textarea v-model="settings.message" class="form-control" rows="3" maxlength="2000"></textarea>
              <div class="form-text">Included in invitation emails and shown on everyone's page.</div>
            </div>
            <button class="btn btn-xmas" :disabled="busy" @click="saveSettings"><i class="bi bi-check2"></i> Save settings</button>
          </div>
        </div>
      </div>

      <!-- PERSON MODAL -->
      <AppModal :show="!!editing" :title="editing?.id ? 'Edit ' + editing.name : 'Add a person'" @close="editing = null">
        <form v-if="editing" id="personForm" @submit.prevent="savePerson">
          <div class="mb-2"><label class="form-label">Name</label><input v-model="editing.name" class="form-control" required maxlength="80" /></div>
          <div class="mb-2"><label class="form-label">Email</label><input v-model="editing.email" type="email" class="form-control" required /></div>
          <div v-if="paired" class="mb-2">
            <label class="form-label">Family <span class="text-muted small">(optional)</span></label>
            <input v-model="editing.family" class="form-control" list="families" maxlength="60" placeholder="e.g. The Smiths" />
            <datalist id="families"><option v-for="f in families" :key="f" :value="f"></option></datalist>
            <div class="form-text">Only used when drawing names: people with the same family won't draw each other. Never shown to members.</div>
          </div>
          <div class="form-check">
            <input v-model="editing.participating" class="form-check-input" type="checkbox" id="fp" />
            <label class="form-check-label" for="fp">Taking part in the exchange</label>
          </div>
          <div class="form-check">
            <input v-model="editing.isAdmin" class="form-check-input" type="checkbox" id="fa" :disabled="isSelfAdmin" />
            <label class="form-check-label" for="fa">Organizer <span class="text-muted small">(gets an organizer link by email, CC'd on invitations)</span></label>
            <div v-if="isSelfAdmin" class="form-text">You can't remove your own organizer access. Another organizer can.</div>
          </div>
          <div v-if="editing.isAdmin" class="form-check ms-4">
            <input v-model="editing.notifyOnChanges" class="form-check-input" type="checkbox" id="fn" />
            <label class="form-check-label" for="fn">Email them a daily summary (7 am) of wish-list changes</label>
          </div>
          <template v-if="editing.isAdmin && !paired">
            <div class="form-check ms-4">
              <input v-model="editing.notifyOnClaims" class="form-check-input" type="checkbox" id="fc" />
              <label class="form-check-label" for="fc">Email them when two people pick the same person to buy for</label>
            </div>
            <div v-if="editing.notifyOnClaims" class="form-check ms-5">
              <input v-model="editing.claimsShowName" class="form-check-input" type="checkbox" id="fcn" />
              <label class="form-check-label" for="fcn">Say who was picked
                <span class="text-muted small">(off: "Dan and Eve are both buying for the same person")</span></label>
              <div class="form-text">Their own name is never shown, so their presents stay a surprise.</div>
            </div>
          </template>
          <div v-if="paired && editing.participating" class="mt-3">
            <label class="form-label">Always gives to (optional)</label>
            <select v-model="editing.pinnedTo" class="form-select">
              <option value="">Random draw</option>
              <option v-for="o in pinOptions" :key="o.id" :value="o.id" :disabled="o.taken">
                {{ o.name }}{{ o.taken ? ": already taken" : "" }}
              </option>
            </select>
            <div class="form-text">Overrides the random draw (and the family rule) for this person.</div>
          </div>
          <div v-if="!editing.id && ex.status === 'launched' && editing.participating" class="alert alert-info small mt-3 mb-0">
            Invitations have already gone out, so {{ editing.name || "they" }} will be emailed their link right away.
            <span v-if="paired">You'll need to re-draw names to include them.</span>
          </div>
        </form>
        <template #footer>
          <button class="btn btn-outline-secondary" @click="editing = null">Close</button>
          <button class="btn btn-xmas" form="personForm" :disabled="busy">
            <span v-if="busy" class="spinner-border spinner-border-sm"></span> {{ editing?.id ? "Save" : "Add" }}</button>
        </template>
      </AppModal>

      <!-- IMPORT MODAL -->
      <AppModal :show="!!importing" title="Import a list of people" @close="importing = null">
        <template v-if="importing">
          <p class="small text-muted mb-2">One person per line: their name followed by their email. Copying two columns from a spreadsheet works too.</p>
          <textarea v-model="importing.text" class="form-control font-monospace mb-2" rows="7"
            placeholder="Jane Smith jane@example.com&#10;John Smith, john@example.com&#10;Grandma Rose <rose@example.com>"></textarea>
          <div class="row g-2 mb-2">
            <div v-if="paired" class="col-sm-7">
              <label class="form-label small mb-0">Family for everyone in this list (optional, for drawing names)</label>
              <input v-model="importing.family" class="form-control form-control-sm" list="families" maxlength="60" placeholder="e.g. The Smiths" />
            </div>
            <div class="col-sm-5 d-flex align-items-end">
              <div class="form-check">
                <input v-model="importing.participating" class="form-check-input" type="checkbox" id="ip" />
                <label class="form-check-label small" for="ip">Taking part</label>
              </div>
            </div>
          </div>
          <div class="form-text mb-2">People already on the list are skipped.<span v-if="paired"> To keep relatives from drawing each other, import one family at a time with a family set, or set it later with Edit.</span></div>
          <div v-if="importPreview.rows.length" class="small">
            <b>{{ importPreview.rows.length }} {{ importPreview.rows.length === 1 ? "person" : "people" }}:</b>
            {{ importPreview.rows.map((r) => `${r.name} (${r.email})`).join(", ") }}
          </div>
          <div v-for="err in importPreview.errors" :key="err" class="small text-danger">{{ err }}</div>
          <div v-if="ex.status === 'launched'" class="alert alert-info small mt-2 mb-0">Invitations have already gone out, so new people will be emailed right away.</div>
        </template>
        <template #footer>
          <button class="btn btn-outline-secondary" @click="importing = null">Cancel</button>
          <button class="btn btn-xmas" :disabled="busy || !importPreview.rows.length || importPreview.errors.length > 0" @click="runImport">
            <span v-if="busy" class="spinner-border spinner-border-sm"></span> Import {{ importPreview.rows.length || "" }}</button>
        </template>
      </AppModal>

      <AppModal :show="!!linking" :title="linking?.action === 'new' ? `New ${linkWhat(linking.kind)} for ${linking.p.name}` : `Email ${linking?.p.name}`"
        @close="linking = null">
        <template v-if="linking">
          <template v-if="linking.action === 'send'">
            <p>This emails <b>{{ linking.p.name }}</b> ({{ linking.p.email }}) their {{ linkWhat(linking.kind) }}
              <span v-if="linking.kind === 'member'">with the exchange instructions, CC'ing the organizers</span>.</p>
            <p v-if="linking.kind === 'member' && linking.p.invitedAt" class="small text-muted mb-0">
              Last invited {{ fmtDate(linking.p.invitedAt) }}.</p>
            <p v-else-if="linking.kind === 'member' && ex.status !== 'launched'" class="small text-muted mb-0">
              Invitations haven't been sent to everyone yet. Only {{ linking.p.name }} will get this email.</p>
          </template>
          <template v-else>
            <p>{{ linking.p.name }}'s current {{ linkWhat(linking.kind) }} will <b>stop working immediately</b>.</p>
            <p v-if="ex.emailsClosed" class="mb-0">Emails have stopped since Christmas Eve, so copy the new link from the ⋯ menu and send it yourself.</p>
            <p v-else class="mb-0">You can email the new link to {{ linking.p.email }}, or just make it and copy it from the ⋯ menu yourself.</p>
          </template>
        </template>
        <template #footer>
          <button class="btn btn-outline-secondary" :disabled="busy" @click="linking = null">Cancel</button>
          <template v-if="linking?.action === 'new'">
            <button class="btn btn-outline-success" :disabled="busy" @click="doLink(false)"><i class="bi bi-link-45deg"></i> Make new link only</button>
            <button v-if="!ex.emailsClosed" class="btn btn-xmas-red" :disabled="busy" @click="doLink(true)"><i class="bi bi-envelope"></i> Make new link and email it</button>
          </template>
          <button v-else class="btn btn-xmas-red" :disabled="busy || ex.emailsClosed" @click="doLink(true)"><i class="bi bi-envelope"></i> Send email to {{ linking?.p.name }}</button>
        </template>
      </AppModal>

      <AppModal :show="!!viewing" :title="'Wish list: ' + (viewing?.name || '')" @close="viewing = null">
        <GiftItems v-if="viewing" :gifts="viewing.gifts || []" />
        <template #footer><button class="btn btn-outline-secondary" @click="viewing = null">Close</button></template>
      </AppModal>
    </template>
  </div>
</template>
