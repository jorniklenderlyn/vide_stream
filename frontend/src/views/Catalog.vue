<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, type VideoItem } from "../api";

const router = useRouter();
const videos = ref<VideoItem[]>([]);
const loading = ref(true);
const busyId = ref<string | null>(null);
const error = ref("");

function money(cents: number) {
  return cents > 0 ? `$${(cents / 100).toFixed(2)}` : "Free";
}
function humanSize(bytes: number) {
  if (!bytes) return "";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0, n = bytes;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(1)} ${u[i]}`;
}

async function load() {
  loading.value = true;
  try {
    videos.value = await api.listVideos();
  } catch (e: any) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
}

async function buy(v: VideoItem) {
  busyId.value = v.id;
  try {
    await api.purchase(v.id);
    await load();
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busyId.value = null;
  }
}

onMounted(load);
</script>

<template>
  <div class="container">
    <h1>Catalog</h1>
    <p class="status err" v-if="error">{{ error }}</p>
    <p class="empty" v-if="loading">Loading…</p>
    <p class="empty" v-else-if="!videos.length">No videos yet. Head to Upload to add one.</p>

    <div class="grid" v-else>
      <div class="card" v-for="v in videos" :key="v.id">
        <div class="thumb">🎬</div>
        <div class="title">{{ v.title }}</div>
        <div class="meta">
          {{ humanSize(v.size) }} ·
          <span v-if="v.owned" class="badge owned">Yours</span>
          <span v-else class="badge">{{ money(v.price_cents) }}</span>
        </div>
        <button v-if="v.can_watch" @click="router.push(`/watch/${v.id}`)">Watch</button>
        <button v-else :disabled="busyId === v.id" @click="buy(v)">
          {{ busyId === v.id ? "Processing…" : `Buy ${money(v.price_cents)} (mock)` }}
        </button>
      </div>
    </div>
  </div>
</template>
