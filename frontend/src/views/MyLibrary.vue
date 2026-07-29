<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, type VideoItem } from "../api";
import { useAuth } from "../stores/auth";

const router = useRouter();
const auth = useAuth();
const all = ref<VideoItem[]>([]);
const loading = ref(true);

// "My library" = videos I own (uploaded) or have purchased (can watch, not owner is fine too).
const mine = computed(() => all.value.filter((v) => v.owned || v.can_watch));

function humanSize(bytes: number) {
  if (!bytes) return "";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0, n = bytes;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(1)} ${u[i]}`;
}

onMounted(async () => {
  try {
    all.value = await api.listVideos();
  } finally {
    loading.value = false;
  }
});
</script>

<template>
  <div class="container">
    <h1>My Library</h1>
    <p class="empty" v-if="loading">Loading…</p>
    <p class="empty" v-else-if="!mine.length">
      Nothing here yet — upload a video or buy one from the Catalog.
    </p>
    <div class="grid" v-else>
      <div class="card" v-for="v in mine" :key="v.id">
        <div class="thumb">🎬</div>
        <div class="title">{{ v.title }}</div>
        <div class="meta">
          {{ humanSize(v.size) }} ·
          <span class="badge owned">{{ v.owner_id === auth.user?.id ? "Owner" : "Purchased" }}</span>
        </div>
        <button @click="router.push(`/watch/${v.id}`)">Watch</button>
      </div>
    </div>
  </div>
</template>
