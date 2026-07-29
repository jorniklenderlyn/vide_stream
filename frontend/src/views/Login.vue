<script setup lang="ts">
import { useAuth } from "../stores/auth";
const auth = useAuth();
</script>

<template>
  <div class="login-wrap">
    <div class="panel login-card">
      <div class="logo-lg">▶</div>
      <h1>StreamS3</h1>
      <p>Upload, buy and stream videos backed by S3.</p>
      <br />
      <button @click="auth.login()">Sign in with Casdoor</button>
      <p class="hint">
        Demo users (password <code>password</code>): <b>admin</b>, <b>alice</b>, <b>bob</b>.
      </p>
    </div>
  </div>
</template>
