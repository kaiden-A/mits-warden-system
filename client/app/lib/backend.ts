import { cookies, headers } from 'next/headers';
import { NextResponse } from 'next/server';

const BACKEND =
  process.env.BACKEND_URL ??
  process.env.API_ORIGIN ??
  'http://localhost:8000';

export async function proxy(method: string, path: string, body?: unknown) {
  const incoming = await headers();
  const cookieStore = await cookies();
  const sessionCookieName =
    process.env.NEXT_PUBLIC_SESSION_COOKIE ?? 'logtugas_session';
  const session = cookieStore.get(sessionCookieName)?.value;

  const requestHeaders: Record<string, string> = {};
  if (session) {
    requestHeaders['Cookie'] = `${sessionCookieName}=${session}`;
  }
  const origin = incoming.get('origin');
  if (origin) {
    requestHeaders['Origin'] = origin;
  }
  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${BACKEND}${path}`, {
    method,
    headers: requestHeaders,
    body:
      body instanceof FormData
        ? (body as BodyInit)
        : body !== undefined
          ? JSON.stringify(body)
          : undefined,
  });

  if (res.status === 204) return new NextResponse(null, { status: 204 });
  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

export function urlFromReq(base: string, req: Request): string {
  const url = new URL(req.url);
  return base + url.search;
}
