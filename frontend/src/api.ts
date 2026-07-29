// Small fetch wrapper. `credentials: include` sends the httpOnly session cookie
// set by the backend after Casdoor login.

export interface Me {
  id: string;
  name: string;
  email: string;
  role: string;
}

export interface VideoItem {
  id: string;
  title: string;
  size: number;
  content_type: string;
  price_cents: number;
  owner_id: string;
  owned: boolean;
  can_watch: boolean;
  created_at: number;
}

async function req<T>(url: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(url, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers || {}) },
    ...init,
  });
  if (res.status === 401) throw new AuthError();
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {}
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export class AuthError extends Error {}

export const api = {
  me: () => req<Me>("/api/auth/me"),
  listVideos: () => req<VideoItem[]>("/api/videos"),
  createVideo: (body: {
    title: string;
    filename: string;
    content_type: string;
    size: number;
    price_cents: number;
  }) => req<{ video_id: string; upload_url: string; key: string }>("/api/videos", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  completeUpload: (id: string) =>
    req(`/api/videos/${id}/complete`, { method: "POST" }),
  purchase: (id: string) =>
    req<{ status: string }>(`/api/videos/${id}/purchase`, { method: "POST" }),
  playUrl: (id: string) => req<{ url: string }>(`/api/videos/${id}/play-url`),
};

// Direct-to-S3 upload via presigned PUT, with progress callback.
export function uploadToS3(url: string, file: File, onProgress: (pct: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", file.type || "video/mp4");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress((e.loaded / e.total) * 100);
    };
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error("S3 upload failed: " + xhr.status));
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(file);
  });
}
