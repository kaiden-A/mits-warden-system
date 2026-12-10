import { NextResponse, type NextRequest } from "next/server";

import { SESSION_COOKIE } from "@/lib/session-cookie";

// UX only. The real authorization is always the FastAPI session check.
const PROTECTED = [
  "/",
  "/overview",
  "/analytics",
  "/wardens",
  "/cycles",
  "/schedule",
  "/reports",
  "/dashboard",
  "/today",
  "/history",
];

export function proxy(req: NextRequest) {
  const { pathname } = req.nextUrl;
  const session = req.cookies.get(SESSION_COOKIE)?.value;

  const guarded = PROTECTED.some(
    (path) =>
      pathname === path || (path !== "/" && pathname.startsWith(`${path}/`)),
  );
  if (!guarded) return NextResponse.next();
  if (session) return NextResponse.next();

  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = "";
  url.searchParams.set("next", pathname);
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!api|_next|assets|favicon|icon|.*\\..*).*)"],
};
