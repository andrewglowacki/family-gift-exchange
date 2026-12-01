import { reactive } from "vue";

export const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

/**
 * Every call is POST / with {k: key, op, ...args}. The body is sent as text/plain, so the browser treats
 * it as a "simple" CORS request and sends no preflight: one action = one request = one Lambda invocation.
 */
export async function api(op, key, args = {}) {
  let res;
  try {
    res = await fetch(API_URL + "/", {
      method: "POST",
      headers: { "content-type": "text/plain" },
      body: JSON.stringify({ op, k: key, ...args }),
    });
  } catch {
    throw new Error("Couldn't reach the server. Check your connection and try again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

/** Links are built in the browser from the keys, so the API never has to send whole URLs. */
const BASE = () => window.location.origin + window.location.pathname;
export const memberUrl = (key) => `${BASE()}#/p/${key}`;
export const adminUrl = (key) => `${BASE()}#/admin/${key}`;

/**
 * Parse pasted "Name email" lines. Accepts "Jane Doe jane@x.com", "Jane Doe, jane@x.com",
 * "Jane Doe <jane@x.com>" and tab-separated rows pasted from a spreadsheet.
 */
export function parseImport(text) {
  const rows = [];
  const errors = [];
  text.split(/\r?\n/).forEach((line, i) => {
    const raw = line.trim();
    if (!raw) return;
    const m = raw.match(/<?([^\s<>,;]+@[^\s<>,;]+\.[^\s<>,;]+)>?/);
    if (!m) return errors.push(`Line ${i + 1}: no email address in "${raw}"`);
    const name = raw.replace(m[0], "").replace(/[,;\t]+/g, " ").replace(/\s+/g, " ").trim();
    if (!name) return errors.push(`Line ${i + 1}: no name before ${m[1]}`);
    rows.push({ name, email: m[1] });
  });
  return { rows, errors };
}

export const toasts = reactive([]);

export function toast(text, kind = "success") {
  const t = { id: Math.random(), text, kind };
  toasts.push(t);
  setTimeout(() => {
    const i = toasts.indexOf(t);
    if (i >= 0) toasts.splice(i, 1);
  }, kind === "danger" ? 8000 : 4500);
}

export function fmtDate(iso) {
  return iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
}

export async function copy(text, what = "Link") {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${what} copied to clipboard`);
  } catch {
    window.prompt("Copy this:", text);
  }
}

/** Deterministic pseudo-random numbers from a string (e.g. a person's id): same seed, same sequence. */
export function seededRandom(seed) {
  let h = 2166136261; // FNV-1a hash of the seed
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619);
  let a = h >>> 0;
  const next = () => {
    // mulberry32
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return {
    next,
    pick: (arr) => arr[Math.floor(next() * arr.length)],
    /** pick, avoiding the given values when possible (keeps outfits from clashing into one colour) */
    pickNot: (arr, ...avoid) => {
      const ok = arr.filter((x) => !avoid.includes(x));
      return (ok.length ? ok : arr)[Math.floor(next() * (ok.length ? ok.length : arr.length))];
    },
    chance: (p) => next() < p,
    range: (a, b) => a + next() * (b - a),
  };
}
