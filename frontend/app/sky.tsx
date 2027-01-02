"use client";

import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

function landscape(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const scale = Math.max(840, w);
  const dpr = Math.min(devicePixelRatio, 1.5);
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  ctx.scale(dpr, dpr);
  ctx.globalCompositeOperation = "lighter";

  // seed the field once per resize so particles keep their identity between frames.
  let seed = 183;
  function rand() {
    seed = seed * 16807 % 2147483647;
    return seed / 2147483647;
  }
  const sky = Array.from({length: w}, () => ({
    x: rand()*w, y: rand()*h, size: rand()**5*1.4+.45,
  }));
  const bands = Array.from({length: 68}, (_, i) => ({
    z: i / 67,
    particles: Array.from({length: Math.min(w/6,300)}, () => ({
      x: rand()*w, offset: (rand()-.5)*h*.062, size: .6+rand()**6*1.7,
    })),
  }));
  const stars = Array.from({length: Math.max(18, Math.floor(w/32))}, () => ({
    x: rand()*w, y: 0, z: rand(), radius: rand()**3*3.8+1.3,
  }));

  return (time: number, dx: number, dy: number) => {
    const {sin, cos, PI} = Math;
    function ridge(x: number, z: number) {
      const u = (x-w/2)/scale + time*.012 + dx*.024;
      return h*(.15+z*.69 + dy*.045
        + .068*sin(u*12 + z*7 + time*.31)
        + .09*cos(6*u-z*4 - time*.35)
        + .047*cos(22*u+z*6 + time*.21)
        + .019*sin(41*u+z*8));
    }
    ctx.clearRect(0,0,w,h);
    ctx.fillStyle = "rgba(173,222,255,.43)";
    for (const p of sky) ctx.fillRect(p.x+dx*6,p.y+dy*6,p.size,p.size);

    ctx.lineWidth = .55;
    for (const band of bands) {
      const z = band.z;
      ctx.globalAlpha = .74 + .24*sin(time*1.5+z*28);
      ctx.strokeStyle = "rgba(97,211,241,.15)";
      ctx.beginPath();
      for (let x=-4; x<=w+8; x+=8) ctx.lineTo(x,ridge(x,z));
      ctx.stroke();
      ctx.fillStyle = z>.68 ? "rgba(255,203,160,.77)" : "rgba(95,212,246,.66)";
      for (const p of band.particles) {
        const x = (p.x + time*(5+z*12) + dx*18 + w) % w;
        ctx.fillRect(x,ridge(x,z)+p.offset,p.size,p.size);
      }
    }
    ctx.globalAlpha = 1;
    for (const p of stars) p.y = ridge(p.x,p.z);
    for (const p of stars) {
      for (const q of stars) {
        if (q.x <= p.x) continue;
        const opacity = 1 - Math.hypot(q.x-p.x,q.y-p.y)/(scale*.17);
        if (opacity <= 0) continue;
        ctx.globalAlpha = opacity;
        ctx.beginPath();
        ctx.moveTo(p.x,p.y);
        ctx.lineTo(q.x,q.y);
        ctx.strokeStyle = "#88e1ff";
        ctx.stroke();
      }
      ctx.globalAlpha = .8 + .2*sin(time*2+p.x);
      const r = p.radius*7;
      const glow = ctx.createRadialGradient(p.x,p.y,0,p.x,p.y,r);
      glow.addColorStop(0,"#279dce90");
      glow.addColorStop(1,"transparent");
      ctx.fillStyle = glow;
      ctx.fillRect(p.x-r,p.y-r,r*2,r*2);
      ctx.fillStyle = "#b5f7ff";
      ctx.beginPath();
      ctx.arc(p.x,p.y,p.radius,0,PI*2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  };
}

export default function Sky() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [paused,setPaused] = useState(false);
  const elapsed = useRef(0);
  const offset = useRef({x:0,y:0});

  useEffect(()=>{
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setPaused(motion.matches);
    sync();
    motion.addEventListener("change",sync);
    return () => motion.removeEventListener("change",sync);
  },[]);

  useEffect(()=>{
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let frame = 0, last = 0, visible = false;
    let dx = offset.current.x, dy = offset.current.y, targetX = 0, targetY = 0;
    let paint = landscape(canvas,ctx);

    function tick(now: number) {
      if (now-last >= 32) {
        elapsed.current += Math.min(64,now-last)/1000;
        last = now;
        dx += (targetX-dx)*.09;
        dy += (targetY-dy)*.09;
        paint(elapsed.current,dx,dy);
      }
      frame = requestAnimationFrame(tick);
    }
    function update() {
      cancelAnimationFrame(frame);
      if (visible && !paused && !document.hidden) {
        last = performance.now();
        frame = requestAnimationFrame(tick);
      }
    }
    function move(event: PointerEvent) {
      if (!visible || paused) return;
      targetX = event.clientX/innerWidth*2-1;
      targetY = event.clientY/innerHeight*2-1;
    }
    const resize = new ResizeObserver(()=>{
      paint = landscape(canvas,ctx);
      paint(elapsed.current,dx,dy);
    });
    const viewport = new IntersectionObserver(([entry])=>{
      visible = entry.isIntersecting;
      update();
    });
    resize.observe(canvas);
    viewport.observe(canvas);
    window.addEventListener("pointermove",move);
    document.addEventListener("visibilitychange",update);
    return ()=>{
      offset.current = {x:dx,y:dy};
      cancelAnimationFrame(frame);
      resize.disconnect();
      viewport.disconnect();
      window.removeEventListener("pointermove",move);
      document.removeEventListener("visibilitychange",update);
    };
  },[paused]);

  return <>
    <canvas ref={ref} className="sky" aria-hidden="true"/>
    <button className="sky-control" aria-label={paused?"Play background":"Pause background"}
      onClick={()=>setPaused(!paused)}>{paused?<Play/>:<Pause/>}</button>
  </>;
}
