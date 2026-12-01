"use client";
import {useEffect,useState} from "react";
type Row={code:string;currency:string;price:number|null;current_fob:number|null;cost:number|null};
export default function Orders(){
 const [rows,R]=useState<Row[]>([]),[units,Q]=useState<Record<string,number>>({}),[target,T]=useState(80),[message,M]=useState("");
 useEffect(()=>{Promise.all(["/api/data/pricing","/api/settings/pricing"].map(async path=>{const r=await fetch(path);if(!r.ok)throw Error("Could not load order inputs.");return r.json()})).then(([data,rules])=>{R(data);T(rules.target_usd);}).catch(e=>M(e.message));},[]);
 const totals=new Map<string,{q:number;sales:number;profit:number|null}>();
 for(const r of rows){const q=units[r.code]||0,p=r.price??r.current_fob;if(!q||p==null)continue;const t=totals.get(r.currency)??{q:0,sales:0,profit:0};t.q+=q;t.sales+=p*q;t.profit=t.profit===null||r.cost===null?null:t.profit+(p-r.cost)*q;totals.set(r.currency,t);}
 return <main className="desk"><h1>Order mix</h1><p>Enter quantities to calculate sales, gross profit and weighted average selling price.</p><p role="status">{message}</p>
 {Array.from(totals,([ccy,t])=><div className="panel" key={ccy}><h2>{ccy} order totals</h2><p>{t.q} tyres · Sales {t.sales.toFixed(2)} · Gross profit {t.profit?.toFixed(2)??"Cost required"} · Average {(t.sales/t.q).toFixed(2)} {ccy}{ccy==="USD"?" · Gap to target "+(t.sales/t.q-target).toFixed(2):""}</p></div>)}
 <div className="panel overflow-auto"><table><thead><tr>{["Code","Currency","Price basis","Unit price","Cost","Quantity"].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.code}><td>{r.code}</td><td>{r.currency}</td><td>{r.price!=null?"Proposed":"Current FOB"}</td><td>{r.price??r.current_fob??"Price required"}</td><td>{r.cost??"Cost required"}</td><td><input className="border w-24" aria-label={"Quantity for "+r.code} disabled={r.price==null&&r.current_fob==null} type="number" min="0" step="1" value={units[r.code]||""} onChange={e=>Q({...units,[r.code]:Math.max(0,Math.floor(Number(e.target.value)))})}/></td></tr>)}</tbody></table></div><a className="action" href="/reports">Open reports →</a></main>;
}
