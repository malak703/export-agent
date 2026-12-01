"use client";
import {useEffect,useState} from "react";
type Offer={id:number;market:string;brand:string;size:string;rating:string;amount:number;currency:string;basis:string;date:string|null;model?:string;source:string};
export default function ObservedPrices(){
  const [rows,setRows]=useState<Offer[]>([]);
  const [message,setMessage]=useState("Loading observed prices…");
  const [filter,setFilter]=useState("");
  useEffect(()=>{
    fetch("/api/research/observations?include_listings=true",{cache:"no-store"}).then(async r=>{
      if(!r.ok) throw new Error(r.status===401?"Sign in to view observed prices.":"Could not load observed prices.");
      const data:Offer[]=await r.json();setRows(data);
      setMessage(data.length?"":"No verified offers yet. Run a market study to collect prices.");
    }).catch(e=>setMessage(e.message));
  },[]);
  const visible=rows.filter(r=>[r.market,r.brand,r.size,r.rating,r.currency,r.model,r.basis,r.source].join(" ").toLowerCase().includes(filter.toLowerCase()));
  return <details className="my-5 rounded-xl border bg-white p-5"><summary className="cursor-pointer text-xl font-semibold">Observed competitor prices <span className="text-sm font-normal">({rows.length})</span></summary>
    {message && <p role="status">{message}</p>}
    {rows.length>0 && <><label className="my-3 block">Find a market, brand, size or supplier <input type="search" className="rounded border p-2" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
    <p>{visible.length} results shown · {rows.filter(r=>r.id>0).length} recorded offers · {rows.filter(r=>r.id<0).length} indexed listings (availability unconfirmed)</p>
    <div className="overflow-auto"><table className="w-full text-left"><thead><tr>{["Market","Brand","Tyre","Price per tyre","Basis","Collected","Evidence"].map(h=><th key={h} className="p-2">{h}</th>)}</tr></thead><tbody>{visible.map(r=><tr key={r.id} className="border-t"><td className="p-2">{r.market}</td><td>{r.brand}</td><td>{r.size} {r.rating} {r.model}</td><td>{r.amount.toLocaleString(undefined,{maximumFractionDigits:3})} {r.currency}</td><td>{r.basis}</td><td>{r.date ?? "—"}</td><td><a className="text-blue-700 underline" href={r.source} target="_blank" rel="noreferrer">Source</a></td></tr>)}</tbody></table></div></>}
    </details>;
}
