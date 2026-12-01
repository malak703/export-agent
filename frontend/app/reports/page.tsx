"use client";
import {useEffect,useState} from "react";
type Row={id:number;market:string;brand:string;amount:number;currency:string;size:string;source:string};
export default function Reports(){
 const [rows,R]=useState<Row[]>([]),[market,M]=useState(""),[brand,B]=useState(""),[msg,S]=useState("Loading results…");
 useEffect(()=>{fetch("/api/research/observations?include_listings=true").then(async r=>{if(!r.ok)throw Error("Could not load results.");R(await r.json());S("");}).catch(e=>S(e.message));},[]);
 const selected=rows.filter(r=>(!market||market===r.market)&&(!brand||brand===r.brand));
 const counts=new Map<string,number>();selected.forEach(r=>counts.set(r.brand,(counts.get(r.brand)||0)+1));
 return <main className="desk"><h1>Reports</h1><div className="downloads">{[["PowerPoint dashboard","prices.pptx"],["Complete Excel study","prices.xlsx"],["Download found prices","found.xlsx"]].map(([label,file])=><a className="action" key={file} href={"/api/reports/"+file}>{label} ↓</a>)}</div>
 <section className="panel"><h2>Market research results</h2><div className="fields">{([["Market",market,M,"market"],["Brand",brand,B,"brand"]] as const).map(([label,value,change,key])=><label key={key}>{label}<select value={value} onChange={e=>change(e.target.value)}><option value="">All</option>{Array.from(new Set(rows.map(r=>r[key]))).sort().map(v=><option key={v}>{v}</option>)}</select></label>)}</div><p role="status">{msg}</p>
 <div className="metrics">{[[selected.filter(r=>r.id>0).length,"Recorded offers"],[selected.filter(r=>r.id<0).length,"Indexed listings"],[new Set(selected.map(r=>r.market)).size,"Markets"]].map(([v,l])=><div key={l}><strong>{v}</strong>{l}</div>)}</div>
 <h2>Results by brand</h2>{Array.from(counts).sort((a,b)=>b[1]-a[1]).map(([name,n])=><div key={name} className="barrow"><span>{name}</span><progress value={n} max={Math.max(...counts.values())}/><b>{n}</b></div>)}
 {!msg&&!selected.length&&<p>No results for these filters.</p>}</section></main>
}
