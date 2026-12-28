export function getToken(): string {
  return localStorage.getItem("craft_token") || "default";
}

export function setStoredToken(token: string): void {
  localStorage.setItem("craft_token", token.trim() || "default");
}

export interface ApiRequestOptions {
  taskId?: string;
  signal?: AbortSignal;
}

export async function apiGet<T = any>(path: string, reqOpts: ApiRequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { "X-User-Token": getToken() };
  if (reqOpts.taskId) headers["X-Task-Id"] = reqOpts.taskId;
  const res = await fetch(path, { method: "GET", headers, signal: reqOpts.signal });
  const txt = await res.text();
  let data: any;
  try {
    data = JSON.parse(txt);
  } catch {
    throw new Error(txt || `HTTP ${res.status}`);
  }
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data as T;
}

export async function apiPost<T = any>(path: string, body: unknown = {}, reqOpts: ApiRequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-User-Token": getToken(),
  };
  if (reqOpts.taskId) headers["X-Task-Id"] = reqOpts.taskId;
  const res = await fetch(path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    signal: reqOpts.signal,
  });
  const txt = await res.text();
  let data: any;
  try {
    data = JSON.parse(txt);
  } catch {
    throw new Error(txt || `HTTP ${res.status}`);
  }
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data as T;
}

export async function apiPatch<T = any>(path: string, body: unknown = {}): Promise<T> {
  const res = await fetch(path, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      "X-User-Token": getToken(),
    },
    body: JSON.stringify(body),
  });
  const txt = await res.text();
  let data: any;
  try {
    data = JSON.parse(txt);
  } catch {
    throw new Error(txt || `HTTP ${res.status}`);
  }
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data as T;
}

export async function apiDelete<T = any>(path: string): Promise<T> {
  const res = await fetch(path, {
    method: "DELETE",
    headers: { "X-User-Token": getToken() },
  });
  const txt = await res.text();
  let data: any = {};
  try {
    data = txt ? JSON.parse(txt) : {};
  } catch {
    data = { ok: res.ok };
  }
  if (!res.ok) throw new Error(data.detail || `Delete failed (${res.status})`);
  return data as T;
}

export async function apiUpload<T = any>(path: string, formData: FormData, reqOpts: ApiRequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { "X-User-Token": getToken() };
  if (reqOpts.taskId) headers["X-Task-Id"] = reqOpts.taskId;
  const res = await fetch(path, {
    method: "POST",
    headers,
    body: formData,
    signal: reqOpts.signal,
  });
  const txt = await res.text();
  let data: any;
  try {
    data = JSON.parse(txt);
  } catch {
    throw new Error(txt || `HTTP ${res.status}`);
  }
  if (!res.ok) throw new Error(data.detail || `Upload failed (${res.status})`);
  return data as T;
}

export function isCancelError(err: unknown): boolean {
  if (!err) return false;
  const anyErr = err as { name?: string; message?: string };
  const msg = String(anyErr.message || err || "").toLowerCase();
  return (
    anyErr.name === "AbortError" ||
    msg.includes("abort") ||
    msg.includes("stopped by user") ||
    msg.includes("cancelled")
  );
}
