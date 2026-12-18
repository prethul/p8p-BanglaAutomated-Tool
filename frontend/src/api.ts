import { createClient, SupabaseClient } from "@supabase/supabase-js";
export let auth: SupabaseClient | undefined;
export const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export function setup(url: string, key: string) {
  if (url && !auth) auth = createClient(url, key);
}
export async function token() {
  return auth
    ? (await auth.auth.getSession()).data.session?.access_token
    : sessionStorage.token;
}
export async function api<T = Record<string, string>>(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
): Promise<T> {
  const t = await token();
  const res = await fetch(base + "/api/v1/" + path, {
    method,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(t ? { Authorization: "Bearer " + t } : {}),
      "X-Workspace": localStorage.workspace || "",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const x = await res.json().catch(() => ({ detail: "Service unavailable" }));
  if (!res.ok)
    throw Error(
      typeof x.detail === "string"
        ? x.detail
        : "Check your input and try again.",
    );
  return x;
}
export function go(path: string) {
  location.assign(path);
}
export type Item = Record<string, string>;
