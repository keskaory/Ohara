"use client";

import { Search } from "lucide-react";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { start } from "./api";

export default function SearchBox({initial = ""}: {initial?: string}) {
  const [query, setQuery] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const router = useRouter();

  async function submit(topic: string) {
    if (!topic.trim() || busy) return;
    setQuery(topic);
    setBusy(true);
    setError("");
    try {
      const job = await start(topic.trim());
      router.push("/research/" + job.id);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return <>
    <form className="searchbox" onSubmit={e=>{e.preventDefault(); submit(query);}}>
      <Search aria-hidden="true"/>
      <input id="search" required maxLength={240} aria-label="Research topic" disabled={busy}
        placeholder="Retrieval-Augmented Generation" value={query} onChange={e=>setQuery(e.target.value)}
        onInvalid={e=>e.currentTarget.setCustomValidity("Enter a research topic.")}
        onInput={e=>e.currentTarget.setCustomValidity("")} pattern=".*\S.*"/>
      <button className="primary" disabled={busy}>{busy ? "Starting…" : "Explore"}</button>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="suggest"><span>Try</span>{["Diffusion policy","Graph neural networks","AI agents"].map(t=>
      <button key={t} disabled={busy} onClick={()=>submit(t)}>{t}</button>)}</div>
  </>;
}
