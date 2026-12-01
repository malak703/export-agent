"use client";
import {useEffect,useState} from "react";
type Study={status:string;total?:number;checked?:number;offers?:number;failures?:string[]};
export default function ResearchPage(){
  const [study,setStudy]=useState<Study>({status:"idle"});
  const [error,setError]=useState("");
  const [starting,setStarting]=useState(false);
  const active=["queued","running"].includes(study.status);
  async function update(method="GET"){
    try {
      const r=await fetch("/api/research/study",{method,cache:"no-store"});
      if(!r.ok) throw new Error(r.status===401?"Sign in to access market research.":"Could not load the market study.");
      setStudy(await r.json());setError("");
    } catch(e){setError(e instanceof Error?e.message:"Request failed.");}
  }
  useEffect(()=>{void update();},[]);
  useEffect(()=>{if(active){const timer=setInterval(()=>void update(),7000);return ()=>clearInterval(timer);}},[active]);
  return <main className="mx-auto max-w-4xl p-8"><h1 className="text-3xl font-semibold">Market study</h1>
    <p className="my-4">Collect competitor prices across the configured markets. You can close this page and return to check progress.</p>
    <button disabled={active||starting} onClick={async()=>{setStarting(true);await update("POST");setStarting(false);}} className="rounded bg-blue-700 px-4 py-2 text-white">Collect prices for all markets</button>
    <p className="my-4" role="status">{error || (study.status!=="idle" && `${study.status} · ${study.checked} of ${study.total} combinations · ${study.offers} matching offers`)}</p>
    {!!study.failures?.length && <p>Needs retry: {study.failures.join(", ")}</p>}
    <a className="text-blue-700 underline" href="/market">Review pricing →</a></main>;
}
