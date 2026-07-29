<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { api, uploadToS3 } from "../api";

const router = useRouter();
const title = ref("");
const price = ref("0.00");
const file = ref<File | null>(null);
const progress = ref(0);
const uploading = ref(false);
const status = ref("");
const statusKind = ref("");

function onFile(e: Event) {
  file.value = (e.target as HTMLInputElement).files?.[0] ?? null;
}

async function submit() {
  if (!file.value || !title.value.trim()) {
    status.value = "Please enter a title and choose a file.";
    statusKind.value = "err";
    return;
  }
  uploading.value = true;
  progress.value = 0;
  statusKind.value = "";
  try {
    const priceCents = Math.round(parseFloat(price.value || "0") * 100);
    status.value = "Requesting upload URL…";
    const created = await api.createVideo({
      title: title.value.trim(),
      filename: file.value.name,
      content_type: file.value.type || "video/mp4",
      size: file.value.size,
      price_cents: isNaN(priceCents) ? 0 : priceCents,
    });

    status.value = "Uploading to S3…";
    await uploadToS3(created.upload_url, file.value, (p) => (progress.value = p));

    status.value = "Finalizing…";
    await api.completeUpload(created.video_id);

    status.value = "Done! Redirecting to your library…";
    statusKind.value = "ok";
    setTimeout(() => router.push("/library"), 700);
  } catch (e: any) {
    status.value = e.message;
    statusKind.value = "err";
  } finally {
    uploading.value = false;
  }
}
</script>

<template>
  <div class="container" style="max-width:520px">
    <h1>Upload a video</h1>
    <div class="panel">
      <label class="field">
        <span>Title</span>
        <input v-model="title" type="text" placeholder="My clip" />
      </label>
      <label class="field">
        <span>Price (USD) — 0 for free</span>
        <input v-model="price" type="number" min="0" step="0.01" />
      </label>
      <label class="field">
        <span>Video file</span>
        <input type="file" accept="video/*" @change="onFile" />
      </label>
      <button :disabled="uploading" @click="submit">
        {{ uploading ? "Uploading…" : "Upload" }}
      </button>
      <div class="progress-wrap" v-if="uploading || progress > 0">
        <div class="progress-bar" :style="{ width: progress + '%' }"></div>
      </div>
      <p class="status" :class="statusKind">{{ status }}</p>
    </div>
  </div>
</template>
