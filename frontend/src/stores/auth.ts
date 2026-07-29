import { defineStore } from "pinia";
import { ref } from "vue";
import { api, AuthError, type Me } from "../api";

export const useAuth = defineStore("auth", () => {
  const user = ref<Me | null>(null);
  const loaded = ref(false);

  async function fetchMe() {
    try {
      user.value = await api.me();
    } catch (e) {
      if (e instanceof AuthError) user.value = null;
      else throw e;
    } finally {
      loaded.value = true;
    }
  }

  function login() {
    // Full-page redirect into the Casdoor OIDC flow.
    window.location.href = "/api/auth/login";
  }

  function logout() {
    window.location.href = "/api/auth/logout";
  }

  return { user, loaded, fetchMe, login, logout };
});
