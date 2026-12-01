"use client";
import { useEffect, useState } from "react";

type Options = {countries: {code: string; name: string}[]; tiers: Record<string, number>};
type Lead = {url: string; title: string};

export default function Research({products}: {products: string[]}) {
  const [options, setOptions] = useState<Options>({countries: [], tiers: {}});
  const [leads, setLeads] = useState<Lead[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    fetch("/api/research/options").then(async r => {
      if (r.ok) setOptions(await r.json());
    }).catch(() => setMessage("Could not load markets."));
  }, []);
  async function search(form: FormData) {
    setBusy(true); setMessage(""); setLeads([]);
    try {
      const response = await fetch("/api/research/find", {method:"POST",
        headers: {"Content-Type":"application/json"}, body: JSON.stringify(Object.fromEntries(form))});
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Search failed.");
      setLeads(data.leads);
      setMessage(data.query + " · " + data.leads.length + " sources found" + (data.cached ? " (cached)" : ""));
    } catch (error) { setMessage(error instanceof Error ? error.message : "Search failed."); }
    finally { setBusy(false); }
  }
  return <section className="mt-8 rounded border bg-white p-5"><h2 className="text-xl font-semibold">Find market sources</h2>
    <form action={search} className="my-4 flex flex-wrap items-end gap-4">
    <label>Product<select required className="block border p-2" name="product">{products.map(x => <option key={x}>{x}</option>)}</select></label>
    <label>Market<select required className="block border p-2" name="country">{options.countries.map(x => <option key={x.code} value={x.code}>{x.name}</option>)}</select></label>
    <label>Brand<select required className="block border p-2" name="brand">{Object.entries(options.tiers).map(([name,tier]) => <option key={name} value={name}>{name} · Tier {tier}</option>)}</select></label>
    <button disabled={busy || !products.length} className="rounded bg-blue-700 p-2 text-white">{busy ? "Searching…" : "Search"}</button></form>
    <p role="status">{message}</p>{leads.map(x => <a className="block text-blue-700 underline" key={x.url} href={x.url} target="_blank" rel="noreferrer">{x.title || x.url}</a>)}</section>;
}
