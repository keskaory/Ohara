"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronRight, ExternalLink, RefreshCw, Search, X } from "lucide-react";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import { count, start, title, type Entry, type Finding, type Research } from "./api";
import Diagram from "./diagram";

const KnowledgeMap = dynamic(()=>import("./knowledge-map"), {ssr:false, loading:()=> <p role="status">Opening map…</p>});
const tabs = ["Overview","Knowledge map","Reading path","Papers","Research gaps"];
const colors = ["#006658","#b88905","#527ce0","#eb645b","#8066c9","#739858"];

function author(row:Entry) {
  const paper=row.selection.paper;
  return [paper.authors[0] && (paper.authors[0].split(" ").at(-1)+(paper.authors.length>1?" et al.":"")),paper.published.slice(0,4)].filter(Boolean).join(" · ");
}

export default function Reader({data,query}:{data:Research;query:string}) {
  const router=useRouter();
  const [tab,setTab]=useState("Overview");
  const [selected,setSelected]=useState<Entry>();
  const [evidence,setEvidence]=useState("");
  const [filter,setFilter]=useState("");
  const [group,setGroup]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const drawer=useRef<HTMLDialogElement>(null);
  const map=data.landscape;
  const groups=map?.clusters??[];
  const steps=data.reading_path?.steps??[];
  const paper=(id:string)=>data.records.find(r=>r.selection.paper.arxiv_id===id)!;
  const rag=data.topic.toLowerCase()==="retrieval-augmented generation";
  const visible=data.records.filter(row=>{
    const p=row.selection.paper;
    return (!group||groups.find(c=>c.name===group)?.paper_ids.includes(p.arxiv_id)) &&
      [p.title,...p.authors,p.arxiv_id].join(" ").toLowerCase().includes(filter.toLowerCase().trim());
  });

  useEffect(()=>{
    function readTab(){
      setTab(tabs.find(t=>t.toLowerCase().replace(" ","-")===location.hash.slice(1))??"Overview");
    }
    readTab();
    window.addEventListener("hashchange",readTab);
    return ()=>window.removeEventListener("hashchange",readTab);
  },[]);
  function go(name:string,cluster=""){
    setGroup(cluster);
    setFilter("");
    setTab(name);
    location.hash=name.toLowerCase().replace(" ","-");
    window.scrollTo(0,0);
  }
  function open(row:Entry,key=""){
    setSelected(row);
    setEvidence(key);
    drawer.current?.showModal();
  }
  useEffect(()=>{
    if(!selected) return;
    const el=drawer.current;
    if(el) el.scrollTop=0;
    if(evidence) document.getElementById(evidence)?.scrollIntoView({block:"center"});
  },[selected,evidence]);

  function finding(item:Finding) {
    return <p className="finding">{item.text} {item.evidence.map(k=>{
      const row=data.records.find(r=>r.evidence_ids.includes(k))!;
      return <button key={k} className="cite" title={row.selection.paper.title}
        aria-label={"Show evidence from "+row.selection.paper.title} onClick={()=>open(row,k)}>[{data.records.indexOf(row)+1}]</button>;
    })}</p>;
  }
  async function refresh() {
    setBusy(true);
    setError("");
    try {
      const job=await start(query,true);
      router.push("/research/"+job.id);
    } catch(e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  const directions=<section className="directions">
    <h2>Research directions</h2>
    {groups.map((c,i)=><button className="direction" key={c.name} onClick={()=>go("Papers",c.name)}>
      <i style={{background:colors[i%colors.length]}}/><strong>{c.name}</strong>
      <span>{count(c.paper_ids.length)}</span><ChevronRight/>
    </button>)}
  </section>;
  const path=(short:boolean)=><ol className="path">
    {steps.slice(0,short?3:undefined).map((step,i)=>{
      const row=paper(step.paper_id);
      return <li key={step.paper_id}><span>{i+1}.</span><div>
        <button onClick={()=>open(row)}>{row.selection.paper.title}</button>
        <p className="muted">{author(row)}</p>
        {(!short||!i)&&<p className="objective">{step.objective}</p>}
        {!short&&<><p>{step.why_next}</p>
          {step.requires.map(id=><button key={id} className="link" onClick={()=>open(paper(id))}>Read first · {paper(id).selection.paper.title}</button>)}</>}
      </div></li>;
    })}
  </ol>;

  return <main className="workspace reader">
    <div className="reader-head">
      <div><h1>{title(data.topic)}</h1>
        <p className="muted">{count(data.records.length)} {map&&<> · {count(groups.length,"cluster")}</>} · Abstracts only{data.records.length<10?" · Limited coverage":""}</p>
      </div>
      <button className="outline-btn" disabled={busy} onClick={refresh}><RefreshCw/>{busy?"Refreshing…":"Refresh"}</button>
    </div>
    {error&&<p role="alert" className="error">{error}</p>}
    {data.status==="partial"&&<p className="notice">Partial results. {data.failed_queries>0&&"Some arXiv searches failed. "}
      {[...new Set(data.issues.map(i=>title(i.stage)+" · "+i.reason))].join(", ")} Any saved map is unchanged.</p>}
    <nav className="tabs" aria-label="Research views">
      {tabs.map(t=><button key={t} aria-current={tab===t?"page":undefined} onClick={()=>go(t)}>{t}</button>)}
    </nav>
    {tab==="Overview"&&<div className="columns">
      <article>
        <h2>{rag&&map?"How RAG works":"Research overview"}</h2>
        {map ? <>{map.overview.map((f,i)=><div key={i}>{finding(f)}</div>)}
          {rag&&<Diagram/>}{directions}</> : <p className="empty">No map is available for this search. <button className="link" onClick={()=>go("Papers")}>Read the paper summaries</button></p>}
      </article>
      <aside>
        <h2>{steps.length?"Start here":"Selected papers"}</h2>
        {steps.length?<>{path(true)}<button className="primary w-full" onClick={()=>go("Reading path")}>View reading path</button></>:
          data.records.slice(0,3).map(row=><button key={row.selection.paper.arxiv_id} className="paper" onClick={()=>open(row)}>{row.selection.paper.title}</button>)}
      </aside>
    </div>}
    {tab==="Reading path"&&<section className="narrow"><h2>Reading path</h2>
      {steps.length?path(false):<p className="empty">No reading path was generated. <button className="link" onClick={()=>go("Papers")}>Browse the papers</button></p>}</section>}
    {tab==="Papers"&&<>
      <div className="section-head"><h2>{count(visible.length)}</h2>
        <label className="filter"><Search/><input aria-label="Search papers" placeholder="Title, author or arXiv ID" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
        {groups.length>0&&<select aria-label="Filter by research direction" className="filter" value={group} onChange={e=>setGroup(e.target.value)}>
          <option value="">All directions</option>{groups.map(c=><option key={c.name}>{c.name}</option>)}
        </select>}
      </div>
      {visible.map(row=><button className="paper" key={row.selection.paper.arxiv_id} onClick={()=>open(row)}>
        <span>{row.selection.paper.title}<small>{author(row)}</small></span><ChevronRight/></button>)}
      {!visible.length&&<button className="link" onClick={()=>go("Papers")}>Clear filters</button>}
    </>}
    {tab==="Research gaps"&&<article className="narrow">
      <h2>Open problems</h2>
      {map?.open_problems.length?map.open_problems.map((f,i)=><section key={i}><strong>{title(f.basis)}</strong>{finding(f)}</section>):
        <p className="empty">No open problems were identified in the available evidence. Other papers may report limitations.</p>}
      <h2>Where results disagree</h2>
      {map?.tensions.length?map.tensions.map((f,i)=><div key={i}>{finding(f)}</div>):<p className="empty">No conflicting results were identified in this sample.</p>}
    </article>}
    {tab==="Knowledge map"&&<section className="map-tab">
      {map&&<KnowledgeMap data={data} open={open} finding={finding}/>}
      {!map&&<p>No map was generated for this search.</p>}
      {map&&<details className="map-list"><summary>Browse map as a list</summary>
      {groups.map((c,i)=><article key={c.name} className="cluster">
        <h2><i style={{background:colors[i%colors.length]}}/>{c.name}</h2>
        <h3>{c.central_question}</h3>{finding(c.description)}
        {c.paper_ids.map(id=><button className="paper" key={id} onClick={()=>open(paper(id))}>{paper(id).selection.paper.title}<ChevronRight/></button>)}
      </article>)}
      {map?.inferred_links.map((link,i)=><section className="cluster" key={i}>
        <h3>Inferred connection · {link.relation.replaceAll("_"," ")}</h3>{finding(link.explanation)}</section>)}
      </details>}
    </section>}
    <dialog className="drawer" ref={drawer} aria-label="Paper and evidence" onClose={()=>{setEvidence("");setSelected(undefined);}}>
      <div className="drawer-bar"><strong>Paper &amp; evidence</strong>
        <button className="close" aria-label="Close paper" onClick={()=>drawer.current?.close()}><X/></button>
      </div>
      {selected&&<PaperDetails row={selected} evidence={evidence}/>}
    </dialog>
  </main>;
}

function PaperDetails({row,evidence}:{row:Entry;evidence:string}) {
  const p=row.selection.paper;
  const notes=row.analysis.interpretation;
  return <article>
    <h2>{p.title}</h2>
    <p className="muted">{p.authors.join(", ")} · {p.published.slice(0,4)}</p>
    <div className="flex gap-5 my-4">{[["arXiv",p.url],["PDF",p.pdf_url]].map(([name,url])=>
      <a key={name} className="link flex items-center gap-2" href={url} target="_blank" rel="noreferrer">{name}<ExternalLink/></a>)}</div>
    <h3>Why read it?</h3><p>{notes.why_read}</p>
    {notes.prerequisites.length>0&&<p className="muted mt-2">Prerequisites · {notes.prerequisites.join(", ")}</p>}
    {["problem","method","result","contribution","limitation","dataset","metric"].map(kind=>{
      const items=row.analysis.claims.map((claim,i)=>({...claim,id:row.evidence_ids[i]})).filter(c=>c.kind===kind);
      if(!items.length&&["limitation","dataset","metric"].includes(kind))return null;
      return <section key={kind}><h3>{title(kind)}</h3>
        {!items.length&&<p className="muted">Not reported in the extracted notes.</p>}
        {items.map(c=><div key={c.id} id={c.id} className={c.id===evidence?"highlight":""}><p>{c.summary}</p>
          <blockquote>“{c.quote}”</blockquote></div>)}
      </section>;
    })}
    <details><summary>Full abstract</summary><p>{p.abstract}</p></details>
  </article>;
}
