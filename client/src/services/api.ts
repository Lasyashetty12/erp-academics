// The only place the app talks to the Django API.
// Session and CSRF cookies are httpOnly for the session and readable for csrftoken, so unsafe
// requests can echo the CSRF token in the X-CSRFToken header.

const API_BASE = import.meta.env.VITE_API_URL ?? '';

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

export async function ensureCsrf(): Promise<void> {
  if (csrfToken()) return;
  await fetch(`${API_BASE}/api/auth/csrf`, { credentials: 'include' });
}

export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = options.method ?? 'GET';
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') {
    await ensureCsrf();
    headers['X-CSRFToken'] = csrfToken();
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: 'include',
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined
  });

  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data);
    throw new ApiError(response.status, message);
  }
  return data as T;
}

/** Fetch every page of a paginated list. The backend caps a page at 50 rows. */
export async function fetchAll<T>(path: string): Promise<T[]> {
  const rows: T[] = [];
  for (let page = 1; ; page++) {
    const separator = path.includes('?') ? '&' : '?';
    const result = await api<Page<T>>(`${path}${separator}page=${page}&page_size=50`);
    rows.push(...result.results);
    if (!result.next) return rows;
  }
}
