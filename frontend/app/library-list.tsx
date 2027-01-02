"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ChevronRight, Search } from "lucide-react";
import { count, request, title, type Job, type Saved } from "./api";
import { MiniMap } from "./terrain";

function date(value: string) {
  const then = new Date(value.replace(" ", "T")+"Z");
  const now = new Date();
  if (then.toDateString() === now.toDateString()) return "Today";
  now.setDate(now.getDate()-1);
  if (then.toDateString() === now.toDateString()) return "Yesterday";
  return then.toLocaleDateString("en-US", {month:"short",day:"numeric",year:then.getFullYear() === new Date().getFullYear()?undefined:"numeric"});
}

export default function Library({recent = false}: {recent?: boolean}) {
  const [maps,setMaps] = useState<Saved[]>([]);
  const [jobs,setJobs] = useState<Job[]>([]);
  const [filter,setFilter] = useState("");
  const [state,setState] = useState("loading");
  useEffect(()=>{
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const [saved,runs] = await Promise.all([request<Saved[]>("/landscapes"),request<Job[]>("/jobs")]);
        if (!active) return;
        setMaps(saved);
        setJobs(runs.filter(j=>!saved.some(m=>m.job_id===j.id)));
        setState("ready");
        if (runs.some(j=>["queued","running"].includes(j.status))) timer=setTimeout(load,3000);
      } catch {
        if (active) setState("offline");
      }
    }
    load();
    return ()=>{active=false;clearTimeout(timer);};
  },[]);
  const match = (s:string)=>s.toLowerCase().includes(filter.trim().toLowerCase());
  const rows=maps.filter(m=>match(m.topic)||match(m.query)).slice(0,recent?3:undefined);
  const history=jobs.filter(j=>match(j.query)&&(!recent||["queued","running"].includes(j.status)));
  const examples = ["Diffusion policy learning","Graph neural networks","Causal inference"];
  return <section className="library">
    <div className="section-head">
      {recent ? <><h2>{state==="ready"&&!maps.length?"Explore a topic":"Recent landscapes"}</h2>
        <Link href="/library">View library</Link></> : <><h1>Library</h1>
        <label className="filter"><Search/><input placeholder="Search library" aria-label="Search library" value={filter} onChange={e=>setFilter(e.target.value)}/></label></>}
    </div>
    {state==="loading" && <p role="status">Loading landscapes…</p>}
    {state==="offline" && <p role="alert">Library unavailable. Check the API and <button className="link" onClick={()=>location.reload()}>try again</button>.</p>}
    {state==="ready" && !rows.length && (recent ? examples.map((topic,i)=>
      <Link key={topic} className="map-row" href={"/?topic="+encodeURIComponent(topic)+"#search"}>
        <MiniMap index={i}/><strong>{topic}</strong><span className="example">Try topic</span><ChevronRight/>
      </Link>) : <p className="empty">{filter?"No matching landscapes.":"Your first completed map will appear here."} <Link className="link" href="/#search">New search</Link></p>)}
    {rows.map(m=><Link key={m.id} className="map-row" href={"/landscape/"+m.id}>
      <MiniMap index={parseInt(m.id.slice(-4),16)||0}/><strong>{title(m.topic)}</strong><span>{count(m.paper_count)}</span><time>{date(m.searched_at)}</time><ChevronRight/>
    </Link>)}
    {history.length>0 && <><h2 className="mt-10">{recent?"In progress":"Search history"}</h2>
      {history.map(j=><Link className="job-row" key={j.id} href={"/research/"+j.id}>
        <strong>{title(j.query)}</strong><span>{title(j.status)}</span><time>{date(j.created_at)}</time><ChevronRight/>
      </Link>)}</>}
  </section>;
}
