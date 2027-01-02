"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  Background, BaseEdge, Handle, Position, ReactFlow, useNodesState,
  type Node, type NodeProps, type EdgeProps, type ReactFlowInstance,
} from "@xyflow/react";
import { ChevronRight, Maximize, Minus, Plus, Search, SlidersHorizontal, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { count, guidedSearch, startingTopic, title, topicKey, type Entry, type Finding, type Research } from "./api";
import { graph, neighbors, type Point } from "./graph";
import "@xyflow/react/dist/style.css";
import "./knowledge-map.css";

type Props = {
  data: Research;
  open: (row: Entry, evidence?: string) => void;
  finding: (item: Finding) => ReactNode;
};
type Dot = Node<{point: Point; chosen?: boolean; show?: boolean; activate?: () => void}>;
const shortNames: Record<string,string> = {
  "retrieval-augmented generation":"RAG", "graph neural networks":"GNN", "large language models":"LLMs",
};

function Orbit() {
  return <svg className="orbit" viewBox="-100 -100 200 200" aria-hidden="true" fill="none" stroke="currentColor">
    <circle r="95" opacity=".42" strokeDasharray="1 4" strokeWidth="3"/>
    <circle r="89" strokeDasharray="88 15 10 18 35 32 64 20" strokeWidth="1.5"/>
    <circle r="83" strokeDasharray="98 17 48 14 16 65" opacity=".5" strokeWidth="5"/>
    <circle r="77" opacity=".85" strokeDasharray=".8 3"/>
    <circle r="71" opacity=".8"/>
    <path d="M0 -100v11M0 100V89M100 0H89M-100 0H-89" strokeWidth="2"/>
  </svg>;
}

function DotView({data}: NodeProps<Dot>) {
  const {point,chosen,show,activate} = data;
  const topic = point.kind === "topic";
  const name = title(point.label);
  const text = topic ? shortNames[point.label.toLowerCase()] || name : point.label;
  const caption = point.kind === "paper" ? text.split(": ")[0] : text;
  const above = point.kind==="paper" && point.x>0 && Math.abs(point.y)<95;
  return <>
    <Handle type="target" position={Position.Left}/>
    <button type="button" className={"dot " + point.kind + (chosen ? " chosen" : "") + (point.x>0 ? " east":"")}
      style={{color:point.color}} aria-label={name} aria-pressed={chosen}
      onClick={activate} title={name}>
      {topic && <Orbit/>}
      <span className="orb">{topic && <b className={text.length>6?"long":""}>{text}</b>}</span>
      {!topic && (point.kind==="cluster" || show) && <span className={above?"dot-caption above":"dot-caption"}>{caption}</span>}
    </button>
    <Handle type="source" position={Position.Right}/>
  </>;
}

function Thread({sourceX:x,sourceY:y,targetX:u,targetY:v,style}: EdgeProps) {
  const bend = (u-x)*.5;
  return <BaseEdge path={`M${x},${y} C${x+bend},${y} ${u-bend},${v} ${u},${v}`} style={style}/>;
}
const nodeTypes = {dot:DotView};
const edgeTypes = {thread:Thread};
const fit = {padding:0.61,maxZoom:1.18};
const duration = () => matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 260;

export default function KnowledgeMap({data,open,finding}:Props) {
  const router = useRouter();
  const steps = data.reading_path?.steps ?? [];
  const [guiding,setGuiding] = useState(false);
  const [notice,setNotice] = useState("");
  useEffect(()=>setGuiding(new URLSearchParams(location.search).has("guide")),[]);
  const map = data.landscape!;
  const {points,links} = useMemo(()=>graph(data),[data]);
  const [portrait,setPortrait] = useState(false);
  const initial = useMemo(()=>points.map(point=>({
    id:point.id, type:"dot", data:{point}, position:portrait?{x:-point.y,y:point.x}:{x:point.x,y:point.y},
    draggable:point.kind!=="topic",
  })),[points,portrait]);
  const [nodes,setNodes,onNodesChange] = useNodesState<Dot>(initial);
  const [flow,setFlow] = useState<ReactFlowInstance<Dot>>();
  const [selected,select] = useState<string | null>(
    data.reading_path?.steps[0]?.paper_id ?? map.clusters[0].representative
  );
  const [hover,setHover] = useState("");
  const [query,setQuery] = useState("");
  const [group,setGroup] = useState("");
  const [inferred,setInferred] = useState(true);
  const [filters,setFilters] = useState(false);
  const [focused,setFocused] = useState(false);
  const canvas = useRef<HTMLDivElement>(null);
  const drag = useRef<{x:number;y:number} | null>(null);
  const search = useRef<HTMLInputElement>(null);
  const row = (id:string)=>data.records.find(r=>r.selection.paper.arxiv_id===id)!;
  const visible = points.filter(p=>!group || p.kind==="topic" || p.groups.includes(Number(group)));
  const ids = new Set(visible.map(p=>p.id));
  const current = visible.find(p=>p.id===selected);
  const entry = current?.kind==="paper" ? row(current.id) : null;
  const step = steps.findIndex(s=>s.paper_id===selected);
  const cluster = current?.kind==="cluster" ? map.clusters[current.groups[0]] : null;
  const edges = links.filter(l=>ids.has(l.source)&&ids.has(l.target)&&(!l.inferred||inferred));
  const near = neighbors(hover,edges);
  const term = query.trim().toLowerCase();
  const results = visible.filter(p=>p.kind!=="topic" &&
    [p.label,p.id,...(p.kind==="paper"?row(p.id).selection.paper.authors:[])].join(" ").toLowerCase().includes(term));
  const matches = new Set(results.map(p=>p.id));
  const activeSearch = term && focused;
  const command = startingTopic(query);
  const instruction = term.replace(/^(jarvis|ohara)[,:]?\s+/, "").replace(/[?!.]+$/, "");
  const actions = [
    {label:"Next paper", pattern:/^(?:show me (?:the )?)?next(?: paper)?$/, enabled:step>=0 && step<steps.length-1, run:()=>guide(step+1)},
    {label:"Previous paper", pattern:/^(previous paper|go back|previous)$/, enabled:step>0, run:()=>guide(step-1)},
    {label:"View paper", pattern:/^(open paper|view paper|show (me )?(the )?evidence)$/, enabled:!!entry, run:()=>open(entry!)},
    {label:"Reset map", pattern:/^(reset|reset map|zoom out to fit)$/, enabled:true, run:reset},
  ];
  const action = actions.find(a=>a.pattern.test(instruction));

  async function submit() {
    setNotice("");
    if(action) {
      if(!action.enabled) {
        setNotice("That action isn’t available for this selection.");
        return;
      }
      setFocused(false);
      setQuery("");
      search.current?.blur();
      action.run();
      return;
    }
    if(command!==null) {
      if(command && topicKey(command)!==topicKey(data.topic)) {
        try { router.push(await guidedSearch(command)); }
        catch(e) { setNotice((e as Error).message); }
      } else guide(0);
    } else if(results.length) choose(results[0].id,true);
  }

  function guide(index:number) {
    if(!steps[index]) {
      setNotice("This search has no reading path. Choose a paper on the map.");
      return;
    }
    setGroup("");
    choose(steps[index].paper_id,true);
    setGuiding(true);
  }

  useEffect(()=>{
    if (!flow || !canvas.current) return;
    const observer = new ResizeObserver(([entry])=>{
      setPortrait(entry.contentRect.width < 560);
      flow.fitView(fit);
    });
    observer.observe(canvas.current);
    return ()=>observer.disconnect();
  },[flow]);

  useEffect(()=>{
    setNodes(initial);
    if(flow) requestAnimationFrame(()=>flow.fitView(fit));
  },[initial,flow,setNodes]);

  useEffect(()=>{
    function focusSearch(e:KeyboardEvent) {
      if(e.key!=="/" || e.ctrlKey || e.altKey || e.metaKey || document.querySelector("dialog[open]")) return;
      if(e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
      e.preventDefault();
      search.current?.focus();
    }
    window.addEventListener("keydown",focusSearch);
    return ()=>window.removeEventListener("keydown",focusSearch);
  },[]);

  function choose(id:string, center=false) {
    search.current?.blur();
    setGuiding(false);
    setNotice("");
    select(id);
    setQuery("");
    setFocused(false);
    setFilters(false);
    const target = nodes.find(n=>n.id===id);
    if(center && target && flow) {
      flow.setCenter(target.position.x,target.position.y,{zoom:Math.max(flow.getZoom(),1),duration:duration()});
    }
  }
  function reset() {
    setNodes(initial);
    setQuery("");
    setGroup("");
    setInferred(true);
    setFilters(false);
    requestAnimationFrame(()=>flow?.fitView({...fit,duration:duration()}));
  }
  function followCluster(node:Dot) {
    if(node.data.point.kind!=="cluster" || !drag.current) return;
    const dx=node.position.x-drag.current.x;
    const dy=node.position.y-drag.current.y;
    drag.current=node.position;
    const members=map.clusters[node.data.point.groups[0]].paper_ids;
    setNodes(previous=>previous.map(n=>members.includes(n.id)?{
      ...n,position:{x:n.position.x+dx,y:n.position.y+dy},
    }:n));
  }
  function related(id:string, relation:string) {
    return <button key={id+relation} className="related" onClick={()=>choose(id,true)}>
      <span>{row(id).selection.paper.title}<small>{relation}</small></span><ChevronRight/>
    </button>;
  }
  const connections = map.inferred_links.filter(l=>inferred && ids.has(l.source) && ids.has(l.target) &&
    (l.source===selected || l.target===selected));
  const peers = current && entry ? visible.filter(p=>p.kind==="paper" && p.id!==selected &&
    p.groups.some(i=>current.groups.includes(i)) && !connections.some(l=>l.target===p.id||l.source===p.id)) : [];

  return <section className={"knowledge"+(current?" inspecting":"")} aria-label="Knowledge map"
    onKeyDown={e=>{if(e.key==="Escape"){setFilters(false);setQuery("");search.current?.blur();}}}>
    <div className="graph-area" ref={canvas}>
      <ReactFlow<Dot>
        nodes={nodes.map(n=>{
          const point=n.data.point;
          const chosen=point.id===selected;
          const dim=hover?!near.has(n.id):term&&!matches.has(n.id);
          return {...n, hidden:!ids.has(n.id),zIndex:hover===n.id?5:chosen?3:1,
            style:{opacity:dim?.22:1},
            data:{point,chosen,show:chosen||hover===n.id||visible.length<10||!!term&&matches.has(n.id),activate:()=>choose(n.id)}};
        })}
        edges={edges.map((l,i)=>{
          const lit = [l.source,l.target].includes(hover||selected||"");
          return {...l,id:"edge-"+i,type:"thread",style:{
            stroke:lit?"var(--beam)":"var(--wire)",strokeWidth:lit?2:1.35,
            strokeDasharray:l.inferred?"6 6":undefined,opacity:hover&&!lit?.18:1,
          }};
        })}
        onNodesChange={onNodesChange} onInit={setFlow}
        onNodeDragStart={(_,node)=>{drag.current=node.position;}}
        onNodeDrag={(_,node)=>followCluster(node)}
        onNodeDragStop={()=>{drag.current=null;setHover("");}}
        onNodeMouseEnter={(_,node)=>{if(matchMedia("(hover:hover)").matches)setHover(node.id);}} onNodeMouseLeave={()=>setHover("")}
        onPaneClick={()=>{setFilters(false);setQuery("");}}
        nodeTypes={nodeTypes} edgeTypes={edgeTypes} nodeOrigin={[.5,.5]} fitView fitViewOptions={fit}
        minZoom={.18} maxZoom={2.8} nodesConnectable={false} nodesFocusable={false}
        edgesFocusable={false} elementsSelectable={false} deleteKeyCode={null} zoomOnDoubleClick={false}>
        <Background gap={20} size={1} color="var(--grid)"/>
      </ReactFlow>
      <div className="graph-tools">
        <div className="map-search" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setFocused(false);}}>
          <label><Search/><input ref={search} aria-label="Search map" placeholder="Search or ask Ohara" value={query}
            onFocus={()=>{setFocused(true);setFilters(false);setNotice("");}}
            onChange={e=>{setFocused(true);setQuery(e.target.value);setNotice("");}}
            onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();submit();}}}/></label>
          {focused&&<div className="map-popup">
            {notice&&<p role="alert">{notice}</p>}
            {(!term||command!==null)&&<button onClick={()=>term?submit():guide(0)}>Show me where to start{command?" with "+command:""}</button>}
            {action&&<button onClick={submit}>{action.label}</button>}
            {activeSearch&&!action&&command===null&&!results.length&&<p role="status">No matches in this view.</p>}
            {!action&&command===null&&results.map(p=><button key={p.id} onClick={()=>choose(p.id,true)}><i style={{background:p.color}}/>{p.label}</button>)}
          </div>}
        </div>
        <button className="filter-toggle" aria-expanded={filters} onClick={()=>setFilters(!filters)}>
          <SlidersHorizontal/>Filters{(group||!inferred)?" •":""}
        </button>
        {filters&&<div className="map-popup">
          <label>Research direction
            <select aria-label="Research direction" value={group} onChange={e=>{
              const next=e.target.value;
              setGroup(next);
              if(next) select("group-"+next);
              requestAnimationFrame(()=>flow?.fitView({...fit,duration:duration()}));
            }}>
              <option value="">All clusters</option>
              {map.clusters.map((c,i)=><option key={c.name} value={i}>{c.name}</option>)}
            </select>
          </label>
          <label><input type="checkbox" checked={inferred} onChange={e=>setInferred(e.target.checked)}/> Inferred links</label>
          <button className="link" onClick={reset}>Reset map</button>
        </div>}
      </div>
      <div className="graph-bottom">
        <button aria-label="Zoom in" onClick={()=>flow?.zoomIn({duration:duration()})}><Plus/></button>
        <button aria-label="Zoom out" onClick={()=>flow?.zoomOut({duration:duration()})}><Minus/></button>
        <button aria-label="Fit map" onClick={()=>flow?.fitView({...fit,duration:duration()})}><Maximize/></button>
        <div className="legend"><span>Cluster</span><span>Paper</span>{inferred&&<span>Inferred link</span>}</div>
      </div>
    </div>
    {current&&<aside key={current.id} className="inspector" aria-label="Map details" aria-live="polite">
      <div className="inspector-head">
        <i style={{background:current.color}}/>
        <span>{current.kind==="paper"?current.groups.map(i=>map.clusters[i].name).join(" · "):current.kind==="cluster"?count(cluster!.paper_ids.length):"Research topic"}</span>
        <button aria-label="Close map details" onClick={()=>select(null)}><X/></button>
      </div>
      <h2>{title(current.label)}</h2>
      {entry&&<>
        <p className="muted">{entry.selection.paper.authors[0]}{entry.selection.paper.authors.length>1?" et al.":""} · {entry.selection.paper.published.slice(0,4)}</p>
        <h3>{guiding && step>=0 ? step===0?"Start here":"What to learn":"Why read it?"}</h3>
        <p>{guiding && step>=0 ? steps[step].objective : entry.analysis.interpretation.why_read}</p>
        {guiding && step>=0 && <p className="reason">{steps[step].why_next}</p>}
        {steps.length>0 && <div className="guide">
          {guiding && step>=0 ? <>
            <button disabled={step===0} onClick={()=>guide(step-1)}>Back</button>
            <span>{step+1} of {steps.length}</span>
            <button onClick={()=>step+1<steps.length?guide(step+1):setGuiding(false)}>{step+1<steps.length?"Next paper":"Finish"}</button>
          </> : <button onClick={()=>guide(0)}>Show me where to start</button>}
        </div>}
        <h3>Connections</h3>
        {connections.map((l,i)=><div key={i}>
          {related(l.source===selected?l.target:l.source,"Inferred · "+(l.source===selected?"Outgoing":"Incoming")+" · "+l.relation.replaceAll("_"," "))}
          {finding(l.explanation)}
        </div>)}
        {peers.map(p=>related(p.id,"Same cluster"))}
        {!connections.length&&!peers.length&&<p>No connections in this view.</p>}
        <div className="view-paper"><button className="primary w-full" onClick={()=>open(entry)}>View paper</button></div>
      </>}
      {cluster&&<>
        <h3>{cluster.central_question}</h3>{finding(cluster.description)}
        <h3>Papers</h3>{cluster.paper_ids.map(id=>related(id,id===cluster.representative?"Representative paper":row(id).selection.paper.published.slice(0,4)))}
      </>}
      {current.kind==="topic"&&<>
        {map.overview.map((f,i)=><div key={i}>{finding(f)}</div>)}
        <h3>Research directions</h3>
        {visible.filter(p=>p.kind==="cluster").map(p=><button className="related" key={p.id} onClick={()=>choose(p.id,true)}>{p.label}<ChevronRight/></button>)}
      </>}
    </aside>}
  </section>;
}
