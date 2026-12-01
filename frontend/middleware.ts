import { NextRequest, NextResponse } from "next/server";

export async function middleware(request: NextRequest) {
  if (request.nextUrl.pathname === "/login") return NextResponse.next();
  const token = request.cookies.get("export_session")?.value;
  if (token) {
    try {
      const response = await fetch((process.env.INTERNAL_API_URL || "http://api:8000") + "/api/auth/me", {
        headers: {cookie: "export_session=" + encodeURIComponent(token)}, cache: "no-store"
      });
      if (response.ok) {
        const next = NextResponse.next();
        next.headers.set("Cache-Control","private, no-store");
        return next;
      }
    } catch {}
  }
  return new NextResponse(null,{status:307,headers:{Location:"/login","Cache-Control":"no-store"}});
}
export const config = { matcher: ["/((?!api/|_next/static/|_next/image/|favicon.ico).*)"] };
