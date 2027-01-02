"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Check, LoaderCircle } from "lucide-react";
import { api, count, request, title, type Progress, type Research, type Saved, type Job } from "./api";
import SearchBox from "./search";
import Reader from "./reader";

const stages = [["retrieval","Search arXiv"],["ranking","Rank papers"],["extraction","Read abstracts"],["synthesis","Build the landscape"]];

export default function Run({id,saved=false}: {id:string; saved?:boolean}) {
  const [query,setQuery]=useState("");
  const [result,setResult]=useState<Research>();
  const [events,setEvents]=useState<Progress[]>([]);
  const [offline,setOffline]=useState(false);
  const [error,setError]=useState("");
  useEffect(()=>{
    const path="/jobs/"+encodeURIComponent(id);
    let active=true;
    let stream: EventSource | undefined;
    function fail(e: Error) {
      if(active) setError(e.message);
    }
    async function finish() {
      const data=await request<Research>(path+"/result");
      if(active) setResult(data);
    }
    async function load() {
      if(saved) {
        const [data, library]=await Promise.all([
          request<Research>("/landscapes/"+encodeURIComponent(id)),request<Saved[]>("/landscapes"),
        ]);
        if(active) {
          setQuery(library.find(m=>m.id===id)?.query ?? data.topic);
          setResult(data);
        }
        return;
      }
      const job=await request<Job>(path);
      if(!active) return;
      setQuery(job.query);
      if(job.error) throw new Error(job.error);
      if(job.status==="finished") return finish();
      stream=new EventSource(api+path+"/events");
      stream.onopen=()=>setOffline(false);
      stream.onerror=()=>{
        if(stream?.readyState===EventSource.CLOSED) {
          fail(new Error("The live connection closed. Reopen the search from your library."));
        } else setOffline(true);
      };
      stream.onmessage=({data})=>{
        if(!active) return;
        const event: Progress=JSON.parse(data);
        setEvents(old=>[...old,event]);
        if(event.stage==="job" && event.status==="finished"){
          stream?.close();
          finish().catch(fail);
        }
        if(event.status==="failed"){
          stream?.close();
          request<Job>(path).then(j=>fail(new Error(j.error || "Search failed."))).catch(fail);
        }
      };
    }
    load().catch(fail);
    return ()=>{active=false;stream?.close();};
  },[id,saved]);

  if(result?.records.length) return <Reader data={result} query={query}/>;
  if(error||result) return <main className="message">
    <h1>{error?"Couldn’t open this search":result?.clarification?"Which topic did you mean?":"No matching papers"}</h1>
    <p role="alert">{error||result?.clarification||"Try a broader topic or spell out the acronym."}</p>
    {query && <SearchBox initial={query}/>}
    <Link className="link" href="/library">Back to library</Link>
  </main>;
  if(saved || !query) return <main className="message" role="status">Opening research…</main>;
  return <main className="message">
    <h1>{title(query)}</h1>
    <p role="status">{offline?"Connection lost. Reconnecting…":events.at(-1)?.status==="queued"?"Waiting for the previous search…":"You can leave this page and return from your library."}</p>
    <ol aria-live="polite">
      {stages.map(([key,label])=>{
        const event=events.filter(e=>e.stage===key).at(-1);
        return <li key={key} className="stage">
          {event?.status==="running"?<LoaderCircle className="motion-safe:animate-spin"/>:event?.status==="completed"?<Check/>:<i/>}
          <span>{label}</span><span>{event?.status==="skipped"?"Skipped":event?.status==="partial"?"Partial":event?.papers!=null?count(event.papers):event?"Working…":"Waiting"}</span>
        </li>;
      })}
    </ol>
    <Link className="link" href="/library">View library</Link>
  </main>;
}
