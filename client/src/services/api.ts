// Django API client. Auth lives in httpOnly cookies set by /api/auth/login (never readable by JS),
// so every request sends credentials and unsafe methods carry Django's CSRF token.
export const API_BASE = import.meta.env.VITE_API_URL
  ? (import.meta.env.VITE_API_URL.endsWith('/api') ? import.meta.env.VITE_API_URL : `${import.meta.env.VITE_API_URL.replace(/\/$/, '')}/api`)
  : '/api';

// The CSRF token is not a credential (it is useless without the httpOnly session cookie). It is kept in
// sessionStorage so the same-origin Paper Studio iframe (public/paper-studio/js/bridge.js) can reuse it.
const CSRF_STORAGE_KEY = 'demo_erp_csrf';
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS', 'TRACE']);
let csrfToken: string | null = null;
let csrfPromise: Promise<string | null> | null = null;
let refreshPromise: Promise<boolean> | null = null;

function readCookie(name: string): string | null {
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : null;
}

export function setCsrfToken(token: string | null | undefined) {
  if (!token) return;
  csrfToken = token;
  try { sessionStorage.setItem(CSRF_STORAGE_KEY, token); } catch { /* storage blocked */ }
}

/** Django changes the CSRF token whenever someone logs in or out, so drop the one we kept and fetch a fresh one next time. */
export function forgetCsrfToken() {
  csrfToken = null;
  try { sessionStorage.removeItem(CSRF_STORAGE_KEY); } catch { /* storage blocked */ }
}

function currentCsrfToken(): string | null {
  if (csrfToken) return csrfToken;
  try { csrfToken = sessionStorage.getItem(CSRF_STORAGE_KEY); } catch { /* storage blocked */ }
  return csrfToken || readCookie('csrftoken');
}

/** Fetch a fresh CSRF token from Django (also sets the csrftoken cookie for the API origin). */
export async function ensureCsrfToken(force = false): Promise<string | null> {
  if (!force && currentCsrfToken()) return currentCsrfToken();
  csrfPromise ??= fetch(`${API_BASE}/auth/csrf`, { credentials: 'include' })
    .then((r) => (r.ok ? r.json() : null))
    .then((data) => { setCsrfToken(data?.csrfToken); return currentCsrfToken(); })
    .catch(() => null)
    .finally(() => { csrfPromise = null; });
  return csrfPromise;
}

/** Rotate the access cookie using the httpOnly refresh cookie; resolves false if the session is gone. */
async function refreshSession(): Promise<boolean> {
  refreshPromise ??= (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'X-CSRFToken': (await ensureCsrfToken()) || '' }
      });
      if (!res.ok) return false;
      setCsrfToken((await res.json().catch(() => null))?.csrfToken);
      return true;
    } catch {
      return false;
    }
  })().finally(() => { refreshPromise = null; });
  return refreshPromise;
}

const NO_REFRESH = ['/auth/login', '/auth/refresh', '/auth/logout', '/auth/csrf'];

// Short-lived cache for reads. Several screens ask for the same list at once (classes, versions, plans),
// so one request serves them all. Any write clears it, so a save is never hidden behind a stale read.
const GET_CACHE_MS = 15_000;
const getCache = new Map<string, { at: number; value: Promise<unknown> }>();
export function clearApiCache() { getCache.clear(); }

export async function apiFetch<T>(endpoint: string, options: RequestInit = {}, _retried = false): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  if (!SAFE_METHODS.has(method)) {
    clearApiCache();
    const result = await rawFetch<T>(endpoint, options, _retried);
    clearApiCache();
    return result;
  }
  const cacheable = !_retried && !options.body && !endpoint.startsWith('/auth/');
  if (!cacheable) return rawFetch<T>(endpoint, options, _retried);
  const hit = getCache.get(endpoint);
  if (hit && Date.now() - hit.at < GET_CACHE_MS) return structuredClone(await (hit.value as Promise<T>));
  const value = rawFetch<T>(endpoint, options, _retried).catch((err) => { getCache.delete(endpoint); throw err; });
  getCache.set(endpoint, { at: Date.now(), value });
  return structuredClone(await value);
}

async function rawFetch<T>(endpoint: string, options: RequestInit = {}, _retried = false): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> || {})
  };

  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (!SAFE_METHODS.has(method)) {
    const token = await ensureCsrfToken();
    if (token) headers['X-CSRFToken'] = token;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
    credentials: 'include'
  });

  if (!response.ok && !_retried) {
    // A stale CSRF token is fixed by fetching a new one and trying once more. This includes login and logout,
    // which is where the token changes, so the page must recover there too.
    if (response.status === 403 && !SAFE_METHODS.has(method)) {
      const body = await response.clone().json().catch(() => null);
      if (/^CSRF (Failed|check failed)/i.test(String(body?.error || body?.detail || ''))) {
        await ensureCsrfToken(true);
        return apiFetch<T>(endpoint, options, true);
      }
    }
    if (response.status === 401 && !NO_REFRESH.some((p) => endpoint.startsWith(p)) && (await refreshSession())) {
      return apiFetch<T>(endpoint, options, true);
    }
  }

  if (!response.ok) {
    let errorMessage = `HTTP Error ${response.status}`;
    try {
      const errorData = await response.json();
      errorMessage = errorData.error || errorData.message || errorData.detail || errorMessage;
    } catch { /* non-JSON error body */ }
    // status lets callers tell a final answer (403/409) from a failure worth retrying (5xx, timeouts).
    throw Object.assign(new Error(errorMessage), { status: response.status });
  }

  if (endpoint.startsWith('/auth/login') || endpoint.startsWith('/auth/logout')) forgetCsrfToken();
  return response.json();
}
