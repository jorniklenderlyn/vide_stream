import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";
import { useAuth } from "./stores/auth";

const routes: RouteRecordRaw[] = [
  { path: "/login", name: "login", component: () => import("./views/Login.vue"), meta: { public: true } },
  { path: "/", name: "catalog", component: () => import("./views/Catalog.vue") },
  { path: "/upload", name: "upload", component: () => import("./views/Upload.vue") },
  { path: "/library", name: "library", component: () => import("./views/MyLibrary.vue") },
  { path: "/watch/:id", name: "watch", component: () => import("./views/Watch.vue") },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
});

// Guard: ensure we know the auth state, then redirect unauthenticated users
// (except on public routes) to the login page.
router.beforeEach(async (to) => {
  const auth = useAuth();
  if (!auth.loaded) await auth.fetchMe();
  if (!to.meta.public && !auth.user) return { name: "login" };
  if (to.name === "login" && auth.user) return { name: "catalog" };
  return true;
});
