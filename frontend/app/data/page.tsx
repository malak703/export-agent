"use client";

import { useEffect, useState } from "react";

type Product = { code: string; description: string; size?: string | null; fob_price?: number | null; currency?: string | null; product_cost?: number | null; weight_kg?: number | null; stock_quantity?: number | null };
const api = process.env.NEXT_PUBLIC_API_URL || "/api";

export default function DataPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<FormData | null>(null);
  const [busy, setBusy] = useState(false);
  async function refresh() {
    try {
      const response = await fetch(`${api}/data/products`);
      if (response.status === 401) { setMessage("Sign in to view or upload product data."); return; }
      if (response.ok) setProducts(await response.json());
    } catch { setMessage("API is not reachable yet. Start the Docker services and retry."); }
  }
  useEffect(() => { void refresh(); }, []);
  async function upload(form: FormData, confirm = false) {
    const file = form.get("file");
    if (!(file instanceof File) || !file.size) { setMessage("Choose an Excel or CSV file first."); return; }
    setBusy(true); setMessage(""); setPending(null);
    try {
      const response = await fetch(`${api}/data/upload?${confirm ? "skip_blocked=true" : "preview=true"}`, { method: "POST", body: form });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Upload failed");
      if (!confirm) {
        if (result.valid) setPending(form);
        setMessage(`Mapped ${result.mapped_columns.join(", ")}. ${result.valid} ready, ${result.issues.length} blocked. ${result.issues.map((x: {reason: string}) => x.reason).join(" / ")}`);
        return;
      }
      setMessage(`Imported ${result.row_count} products. Mapped columns: ${Object.keys(result.mapped_columns).join(", ") || "none"}.`);
      await refresh();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Upload failed"); }
    finally { setBusy(false); }
  }
  const columns = ["Code", "Description", "Size", "FOB", "Cost", "Weight kg", "Stock"];
  return <main className="min-h-screen p-8 md:p-12">
    <a className="text-sm text-blue-700" href="/">Back to Home</a>
    <h1 className="mt-6 text-3xl font-semibold">Product data</h1>
    <p className="mt-2 text-slate-600">Upload your workbook to create or update the product master.</p>
    <form action={upload} className="mt-8 max-w-3xl rounded-xl border border-slate-200 bg-white p-6">
      <h2 className="font-semibold">Upload workbook</h2>
      <p className="mt-2 text-sm text-slate-600">Accepted columns include code or SKU, description, size, FOB price, currency, weight, cost and stock. Missing fields stay blank for review.</p>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <input name="file" onChange={() => { setPending(null); setMessage(""); }} type="file" accept=".xlsx,.xlsm,.csv" className="max-w-full text-sm" />
        <button disabled={busy} className="rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Uploading..." : "Upload and review"}</button>
      </div>
      {pending && <button type="button" className="mt-3 rounded bg-blue-700 p-3 text-white" onClick={() => void upload(pending, true)}>Confirm and import valid rows</button>}
      {message && <p role="status" className="mt-4 text-sm text-slate-700">{message} {message.startsWith("Sign in") && <a className="font-semibold text-blue-700 underline" href="/login">Sign in</a>}</p>}
    </form><a className="action" href="/research">Continue to market research →</a>
    <section className="mt-8 overflow-hidden rounded-xl border border-slate-200 bg-white">
      <div className="border-b border-slate-200 p-5 font-semibold">Product master <span className="ml-2 text-sm font-normal text-slate-500">{products.length} products</span></div>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr>{columns.map(x => <th key={x} className="px-4 py-3">{x}</th>)}</tr></thead>
        <tbody>{products.map(p => <tr key={p.code} className="border-t border-slate-100">
          <td className="px-4 py-3 font-medium">{p.code}</td><td className="px-4 py-3">{p.description}</td>
          <td className="px-4 py-3">{p.size || "-"}</td><td className="px-4 py-3">{p.fob_price == null ? "-" : `${p.fob_price} ${p.currency || ""}`}</td>
          <td className="px-4 py-3">{p.product_cost ?? "-"}</td><td className="px-4 py-3">{p.weight_kg ?? "-"}</td><td className="px-4 py-3">{p.stock_quantity ?? "-"}</td>
        </tr>)}</tbody>
      </table>{!products.length && <p className="p-6 text-sm text-slate-500">No products loaded yet.</p>}</div>
    </section>
  </main>;
}
