"use client";

import { FormEvent, useState } from "react";


export default function LoginPage() {
  const [error, setError] = useState("");
  const [show,setShow] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    const form = new FormData(event.currentTarget);
    try {
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || "/api"}/auth/login`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: form.get("username"), password: form.get("password") }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Sign in failed");
      window.location.replace("/data");
    } catch (e) { setError(e instanceof Error ? e.message : "Sign in failed"); }
    finally { setBusy(false); }
  }
  return <main className="flex min-h-screen items-center justify-center p-6"><form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-8 shadow-sm"><p className="text-xs font-bold uppercase tracking-[.2em] text-blue-700">Export Intelligence</p><h1 className="mt-4 text-2xl font-semibold">Director sign in</h1><label className="mt-6 block text-sm font-medium">Username<input name="username" autoComplete="username" required className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2.5" /></label><label className="mt-4 block text-sm font-medium">Password<input name="password" type={show?"text":"password"} autoComplete="current-password" required className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2.5" /></label><button type="button" aria-label={show?"Hide password":"Show password"} aria-pressed={show} onClick={()=>setShow(!show)} className="mt-2 flex items-center gap-2 text-sm"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>{show?"Hide":"Show"} password</button>{error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}<button disabled={busy} className="mt-6 w-full rounded-lg bg-blue-700 px-4 py-3 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Signing in…" : "Sign in"}</button></form></main>;
}
