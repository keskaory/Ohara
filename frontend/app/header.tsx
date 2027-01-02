"use client";

import { BookOpen, Moon, Plus, Settings, Sun, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

export default function Header() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [large, setLarge] = useState(false);
  const [night,setNight] = useState(true);
  function theme(dark:boolean) {
    setNight(dark);
    document.documentElement.dataset.theme = dark?"night":"light";
  }
  function size(enabled: boolean) {
    setLarge(enabled);
    document.documentElement.classList.toggle("large", enabled);
  }
  useEffect(() => {
    size(localStorage.getItem("ohara-large") === "yes");
    theme(localStorage.getItem("ohara-theme")!=="light");
  }, []);

  return <header className="mast">
    <Link className="logo" href="/" aria-label="Ohara home">
      <svg viewBox="0 0 58 50" aria-hidden="true" fill="currentColor">
        <path d="M29 46V18M29 37 14 20M29 36 45 17M29 32 6 31M29 31 53 29M29 20 22 7M29 20 36 5" stroke="currentColor" strokeWidth="2" fill="none"/>
        {[[29,46],[14,20],[45,17],[6,31],[53,29],[22,7],[36,5],[29,19]].map(([x,y])=><circle key={x+":"+y} cx={x} cy={y} r="3.6"/>)}
      </svg><span>Ohara</span>
    </Link>
    <nav aria-label="Main">
      <Link href="/#search" aria-label="New search" onClick={() => document.getElementById("search")?.focus()}><Plus/><span>New search</span></Link>
      <Link href="/library" aria-label="Library"><BookOpen/><span>Library</span></Link>
      <button className="theme" aria-label={night?"Use light theme":"Use night theme"} onClick={()=>{
        theme(!night);
        localStorage.setItem("ohara-theme",night?"light":"night");
      }}>{night?<Sun/>:<Moon/>}<span>{night?"Light mode":"Night mode"}</span></button>
      <button aria-label="Settings" onClick={() => dialog.current?.showModal()}><Settings/><span>Settings</span></button>
    </nav>
    <dialog ref={dialog} aria-label="Settings" className="settings">
      <div className="flex justify-between items-center"><h2>Settings</h2><button aria-label="Close settings" onClick={()=>dialog.current?.close()}><X/></button></div>
      <label className="flex gap-3 mt-6"><input type="checkbox" checked={large} onChange={e=>{
        size(e.target.checked);
        localStorage.setItem("ohara-large", e.target.checked ? "yes" : "no");
      }}/>Larger reading text</label>
    </dialog>
  </header>;
}
