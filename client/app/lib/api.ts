interface ApiOptions {
  redirectOn401?: boolean;
}

function loginUrl(): string {
  const next = window.location.pathname + window.location.search;
  // reauth=1 forces a fresh MITS Account login instead of reusing the local
  // session when only the IAM access token has expired.
  return `/login?next=${encodeURIComponent(next)}&reauth=1`;
}

async function handleResponse(res: Response, options: ApiOptions = {}) {
  if (res.status === 401 && options.redirectOn401 !== false) {
    window.location.href = loginUrl();
    throw new Error('Sesi tamat. Sila log masuk semula.');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(err.detail || err.error || `HTTP ${res.status}`);
  }
  if (res.status === 204) return null;
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export async function apiGet(
  path: string,
  searchParams?: Record<string, string>,
  options?: ApiOptions,
) {
  const url = new URL(path, window.location.origin);
  if (searchParams) {
    Object.entries(searchParams).forEach(([k, v]) => {
      if (v) url.searchParams.set(k, v);
    });
  }
  const res = await fetch(url.toString());
  return handleResponse(res, options);
}

export async function apiPost(
  path: string,
  body?: unknown,
  options?: ApiOptions,
) {
  const opts: RequestInit = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  };
  const res = await fetch(path, opts);
  return handleResponse(res, options);
}

export async function apiPatch(
  path: string,
  body?: unknown,
  options?: ApiOptions,
) {
  const opts: RequestInit = {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  };
  const res = await fetch(path, opts);
  return handleResponse(res, options);
}

export async function apiDelete(path: string, options?: ApiOptions) {
  const res = await fetch(path, { method: 'DELETE' });
  return handleResponse(res, options);
}

export async function apiPut(
  path: string,
  body?: unknown,
  options?: ApiOptions,
) {
  const opts: RequestInit = {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  };
  const res = await fetch(path, opts);
  return handleResponse(res, options);
}
