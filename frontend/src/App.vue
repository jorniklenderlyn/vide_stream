<script setup lang="ts">
import { RouterLink, RouterView, useRoute } from "vue-router";
import { computed } from "vue";
import { useAuth } from "./stores/auth";

const auth = useAuth();
const route = useRoute();
const showNav = computed(() => route.name !== "login");
</script>

<template>
  <nav class="nav" v-if="showNav">
    <RouterLink class="brand" to="/">
      <span class="logo">▶</span> StreamS3
    </RouterLink>
    <div class="links">
      <RouterLink to="/">Catalog</RouterLink>
      <RouterLink to="/library">My Library</RouterLink>
      <RouterLink to="/upload">Upload</RouterLink>
      <a v-if="auth.user?.role === 'admin'" href="/admin">Admin</a>
    </div>
    <div class="spacer"></div>
    <span class="user" v-if="auth.user">{{ auth.user.name }} · {{ auth.user.role }}</span>
    <button
      v-if="auth.user"
      class="secondary"
      style="width:auto;padding:8px 14px"
      @click="auth.logout()"
    >
      Log out
    </button>
  </nav>
  <RouterView />
</template>
