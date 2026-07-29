<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, type VideoItem } from "../api";

const route = useRoute();
const router = useRouter();
const id = route.params.id as string;
const video = ref<VideoItem | null>(null);
const error = ref("");
// Cookie-authenticated, Range-based streaming endpoint.
const streamSrc = `/api/videos/${id}/stream`;

onMounted(async () => {
  try {
    const all = await api.listVideos();
    video.value = all.find((v) => v.id === id) ?? null;
    if (!video.value) error.value = "Video not found.";
    else if (!video.value.can_watch) {
      error.value = "You have not purchased this video.";
    }
  } catch (e: any) {
    error.value = e.message;
  }
});
</script>

<template>
  <div class="container">
    <button class="secondary" style="width:auto;padding:8px 14px" @click="router.push('/')">← Back</button>
    <h1 style="margin-top:16px">{{ video?.title || "Watch" }}</h1>
    <p class="status err" v-if="error">{{ error }}</p>
    <div class="panel" v-if="video && video.can_watch">
      <video :src="streamSrc" controls autoplay playsinline preload="metadata"></video>
    </div>
  </div>
</template>
