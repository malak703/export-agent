"use client";

import ObservedPrices from "./ObservedPrices";
import { useEffect, useState } from "react";

type Row = { id:number;input_currency:string;input_reference:number|null;input_fob:number|null;input_cost:number|null; current_margin:number|null;landed:number|null; landed_basis:string; margin_pct:number|null;price_per_kg:number|null;target_gap:number|null;below_margin:boolean; fitted_reference: string | null; current_fob: number | null; code: string; size: string | null; currency: string; reference: number | null; price: number | null; margin: number | null; cost: number | null; source: string };
export default function MarketPage() {
  const [revision,setRevision]=useState(0);
  const [market,setMarket] = useState("");
  const [markets,setMarkets] = useState<{code:string;name:string}[]>([]);
  useEffect(()=>{
    fetch("/api/research/observations").then(r=>r.ok?r.json():[]).then(async offers=>{
      const latest=offers.find((offer:{brand:string})=>offer.brand==="Hankook");
      if (!latest) return;
      const response=await fetch("/api/research/options");
      if (!response.ok) return;
      const {countries}=await response.json();
      const available=countries.find((c:{name:string})=>c.name===latest.market);
      if (available) setMarket(current=>current || available.code);
    }).catch(()=>{});
  },[]);
  useEffect(()=>{fetch("/api/research/options").then(r=>r.ok?r.json():{countries:[]}).then(x=>setMarkets(x.countries || [])).catch(()=>{});},[]);
  const [rows, setRows] = useState<Row[]>([]);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("All");
  const [status, setStatus] = useState("Loading prices…");
  useEffect(() => {
    const abort = new AbortController();
    setRows([]);
    setStatus("Loading prices?");
    fetch("/api/data/pricing?market="+encodeURIComponent(market), {signal:abort.signal}).then(async response => {
      if (!response.ok) throw new Error(response.status === 401 ? "Sign in to view prices." : "Could not load prices.");
      const data: Row[] = await response.json();
      setRows(data);
      setStatus(!data.length ? "Upload products to start pricing." :
        data.every(row => row.reference == null) ? `Missing Hankook references are researched automatically after import. Select a market to see comparable quotes. Fitted offers appear separately.` : "");
    }).catch(error => { if (!abort.signal.aborted) setStatus(error.message); });
    return () => abort.abort();
  }, [market,revision]);
  const matching = rows.filter(row => [row.code, row.size].join(" ").toLowerCase().includes(query.toLowerCase()));
  const groups = ["All", "Positive margin", "Below cost", "Break-even", "Missing inputs"];
  function category(row: Row) {
    if (row.margin == null) return "Missing inputs";
    if (row.margin === 0) return "Break-even";
    return row.margin > 0 ? "Positive margin" : "Below cost";
  }
  const totals = matching.reduce<Record<string, number>>((sum, row) => {
    const key = category(row);
    sum[key] = (sum[key] || 0) + 1;
    return sum;
  }, {});
  const [selectedCode, setSelectedCode] = useState("");

  const visible = group === "All" ? matching : matching.filter(row => category(row) === group);
  const selected = visible.find(row => row.code === selectedCode) || visible[0];
  const measures = selected ? [["Hankook", selected.reference], ["Proposed", selected.price], ["Unit cost", selected.cost]] as const : [];
  const peak = Math.max(1, ...measures.map(([,value]) => value ?? 0));
  return <main className="mx-auto max-w-6xl p-8"><h1 className="my-4 text-3xl font-semibold">Pricing dashboard</h1><ObservedPrices/><a className="inline-block my-3 rounded bg-teal-700 px-4 py-2 text-white" href="/api/reports/prices.xlsx">Download complete Excel study</a>
    <p>Select a destination to calculate landed cost. Manage the Hankook discount, cost per kg and destination charges in Settings.</p>
    <label className="mt-5 block">Benchmark market <select className="rounded border p-2" value={market} onChange={e=>setMarket(e.target.value)}><option value="">Uploaded references</option>{markets.map(m=><option key={m.code} value={m.code}>{m.name}</option>)}</select></label>
    <label className="my-5 block">Filter by code or size <input className="rounded border p-2" value={query} onChange={e => setQuery(e.target.value)} /></label>
    <div className="my-5 grid gap-2 sm:grid-cols-5" aria-label="Filter products by margin">{groups.map(label => {
      const count = label === "All" ? matching.length : totals[label] || 0;
      return <button key={label} type="button" aria-pressed={group === label} onClick={() => setGroup(label)}
        className={"rounded border p-3 text-left " + (group === label ? "border-blue-700 bg-blue-50" : "bg-white")}>
        <span className="block text-sm">{label}</span><strong className="text-xl">{count}</strong>
        <span className="mt-2 block h-1 bg-gray-100"><span className="block h-1 bg-blue-600" style={{width: (matching.length ? count / matching.length * 100 : 0) + "%"}} /></span>
      </button>;
    })}</div>
    {selected && <section className="my-5 rounded-xl border bg-white p-5"><h2 className="text-lg font-semibold">Compare prices per tyre</h2>
      <label className="my-3 block">Product <select className="rounded border p-2" value={selected.code} onChange={e => setSelectedCode(e.target.value)}>{visible.map(row => <option key={row.code}>{row.code}</option>)}</select></label>
      <form key={selected.id+"-"+revision} className="mt-4" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);const values:Record<string,number|null>={};for(const [k,old] of [["hankook_price",selected.input_reference],["fob_price",selected.input_fob],["product_cost",selected.input_cost]] as const){const n=f.get(k)?Number(f.get(k)):null;if(n!==old)values[k]=n;}try{const r=await fetch("/api/data/products/"+selected.id+"/prices",{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(values)});if(!r.ok)throw Error();setRevision(v=>v+1);}catch{setStatus("Could not save pricing inputs.");}}}><div className="fields">{([["Hankook benchmark","hankook_price",selected.input_reference],["Current FOB","fob_price",selected.input_fob],["Unit cost override","product_cost",selected.input_cost]] as const).map(([label,name,value])=><label key={name}>{label} ({selected.input_currency})<input type="number" name={name} min="0.0001" step="any" defaultValue={value??""}/></label>)}</div><button className="action">Save and recalculate</button></form>{measures.map(([label,value]) => <div key={label} className="my-2 grid grid-cols-[6rem_1fr_7rem] items-center gap-2 text-sm"><span>{label}</span><span className="h-3 overflow-hidden rounded bg-slate-100"><span className="block h-full rounded bg-teal-700" style={{width: (100*(value ?? 0)/peak)+"%"}} /></span><span>{value == null ? "Unavailable" : value.toFixed(2)+" "+selected.currency}</span></div>)}</section>}
    {!visible.length && rows.length > 0 && <p>No products match these filters. <button className="underline" onClick={() => {setGroup("All");setQuery("");}}>Reset filters</button></p>}
    {status && <p role="status">{status}</p>}
    <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr>{["Code","Size","Currency","Hankook reference","Hankook fitted","Our current FOB","Our proposed price","Cost","Current FOB profit","Proposed profit","Margin %","Price / kg","Gap to USD target","Landed before VAT","Landed basis","Reference source"].map(x => <th className="p-2" key={x}>{x}</th>)}</tr></thead><tbody>
    {visible.map(row => <tr key={row.code} className={row.below_margin || (row.margin != null && row.margin < 0) ? "bg-red-50" : "border-t"}>{[row.code,row.size,row.currency,row.reference,row.fitted_reference,row.current_fob,row.price,row.cost,row.current_margin,row.margin,row.margin_pct,row.price_per_kg,row.target_gap,row.landed,row.landed_basis,row.source].map((x,i) => <td key={i} className="p-2">{x ?? "—"}</td>)}</tr>)}</tbody></table></div>
    <a className="mt-5 block text-blue-700" href="/orders">Continue to order mix</a></main>;
}
