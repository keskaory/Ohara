"use client";

import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { guidedSearch, start, startingTopic } from "./api";

export default function SearchBox({initial = ""}: {initial?: string}) {
  const [query, setQuery] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const router = useRouter();
  const [compact,setCompact] = useState(false);
  useEffect(()=>{
    const screen = matchMedia("(max-width: 560px)");
    const resize = () => setCompact(screen.matches);
    resize();
    screen.addEventListener("change",resize);
    return ()=>screen.removeEventListener("change",resize);
  },[]);

  async function submit(topic: string) {
    if (!topic.trim() || busy) return;
    setQuery(topic);
    setBusy(true);
    setError("");
    try {
      const subject = startingTopic(topic);
      if(subject === "") throw new Error("Include the topic you want to learn, like “Where do I start with RAG?”");
      router.push(subject ? await guidedSearch(subject) : "/research/" + (await start(topic.trim())).id);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return <>
    <form className="searchbox" onSubmit={e=>{e.preventDefault(); submit(query);}}>
      <Search aria-hidden="true"/>
      <input id="search" required maxLength={240} aria-label="Research topic" disabled={busy}
        placeholder={compact?"Try RAG":"Show me where to start with RAG"} value={query} onChange={e=>setQuery(e.target.value)}
        onInvalid={e=>e.currentTarget.setCustomValidity("Enter a research topic.")}
        onInput={e=>e.currentTarget.setCustomValidity("")} pattern=".*\S.*"/>
      <button className="primary" disabled={busy}>{busy ? "Starting…" : "Explore"}</button>
    </form>
    <div className="suggest">{error && <p className="error" role="alert">{error}</p>}
    <span>Try</span>{["Diffusion policy","Graph neural networks","AI agents"].map(t=>
      <button key={t} disabled={busy} onClick={()=>submit(t)}>{t}</button>)}</div>
  </>;
}
