"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect,useState } from "react";

const pages = [["/data", "Upload"], ["/research", "Research"], ["/market", "Pricing"], ["/orders","Orders"], ["/reports", "Reports"], ["/settings", "Settings"]];
export default function Navigation() {
  const path = usePathname();
  const [username,setUsername]=useState("");
  useEffect(()=>{if(path!=="/login") fetch("/api/auth/me",{cache:"no-store"}).then(r=>r.json()).then(data=>setUsername(data.username || "")).catch(()=>{});},[path]);
  if(path==="/login") return null;
  return <header className="workspace"><Link className="brand" href="/">Tyre Export</Link>
    <nav aria-label="Workspace">{pages.map(([href, label]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{label}</Link>)}</nav>
    <Link className="signin" href="/settings">{username}</Link><button onClick={async()=>{await fetch("/api/auth/logout",{method:"POST"});window.location.replace("/login");}}>Sign out</button></header>;
}
