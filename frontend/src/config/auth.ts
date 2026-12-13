// Sign-in session in the browser. The token from /auth/login is kept in
// sessionStorage (cleared when the browser is closed) and sent with every request.

const TOKEN_KEY = "ehospital-session";
export const SIGNED_OUT_EVENT = "ehospital-signed-out";

export function getToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage unavailable: the user will need to sign in again after a reload.
  }
}

// fetch() with the sign-in token. A 401 answer means the session ended,
// so the page is told to show the sign-in screen again.
export async function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(url, { ...init, headers });
  if (res.status === 401) {
    setToken(null);
    if (typeof window !== "undefined") window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  }
  return res;
}
