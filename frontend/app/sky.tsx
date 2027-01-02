"use client";

import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

type Point = {x:number; y:number};
type Fiber = {a:Point; b:Point; c:Point; d:Point};

function along({a,b,c,d}:Fiber, t:number) {
  const s=1-t;
  return {
    x:s**3*a.x+3*s*s*t*b.x+3*s*t*t*c.x+t**3*d.x,
    y:s**3*a.y+3*s*s*t*b.y+3*s*t*t*c.y+t**3*d.y,
  };
}

function landscape(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const dpr = Math.min(devicePixelRatio, 2);
  const still = document.createElement("canvas");
  still.width = canvas.width = w*dpr;
  still.height = canvas.height = h*dpr;
  const ink = still.getContext("2d")!;
  const width = w<600 ? w*1.02 : w*.92;
  const sx=width/1400, sy=h/900;
  const top=h*.075, heightScale=sy*.91;

  // draw the branching filaments once. only the traveling signals need a frame loop.
  ink.scale(dpr,dpr);
  ink.translate(w/2,top);
  ink.scale(sx,heightScale);
  let seed = 195;
  function rand() {
    seed = seed*16807 % 2147483647;
    return seed/2147483647;
  }
  const jitter=(r:number)=>(rand()-.5)*r*2;
  const {sin,cos,PI}=Math;
  const signals: {path:Fiber; speed:number; offset:number; size:number}[] = [];
  const tips: Point[] = [];
  const joints: Point[] = [];

  function stroke(path:Fiber) {
    const {a,b,c,d}=path;
    ink.beginPath();
    ink.moveTo(a.x,a.y);
    ink.bezierCurveTo(b.x,b.y,c.x,c.y,d.x,d.y);
    ink.stroke();
  }

  function branch(a:Point,d:Point,thickness:number,lean:number,root=false) {
    const dx=d.x-a.x,dy=d.y-a.y;
    const path={a,b:{x:a.x+dx*.16+lean,y:a.y+dy*.52},
      c:{x:d.x-dx*.32-lean,y:d.y-dy*.13},d};
    const spread=thickness*(root?1.95:2.25);
    const fibers=Math.ceil(thickness*3.5)+(root?2:6);
    for(let i=0;i<fibers;i++){
      const side=jitter(thickness);
      const strand={
        a:{x:a.x+side,y:a.y+jitter(thickness*.3)},
        b:{x:path.b.x+side+jitter(spread),y:path.b.y+jitter(spread)+(root?jitter(18):0)},
        c:{x:path.c.x+side*.6+jitter(spread),y:path.c.y+jitter(spread)+(root?jitter(22):0)},
        d:{x:d.x+side*.43,y:d.y+jitter(thickness*.2)},
      };
      ink.strokeStyle=rand()<.24?"#5ae2e9":"#e2f8ff";
      ink.lineWidth=.38+rand()*.6;
      ink.globalAlpha=(.12+rand()*.34)*(root ? .56 : .93);
      stroke(strand);
      if(i===0 || (i%9===1&&thickness>6)) {
        signals.push({path:strand,speed:(.12+rand()*.32)*(root?-1:1),offset:rand(),size:rand()*1.5+.7});
      }
    }
    if(thickness>3) joints.push(d);
  }

  function fork(start:Point,angle:number,length:number,depth:number) {
    const end={x:start.x+cos(angle)*length,y:start.y+sin(angle)*length*.78};
    branch(start,end,1.15**depth*depth*.55+.35,jitter(length*.18));
    if(!depth) {
      tips.push(end);
      return;
    }
    const tilt=jitter(.18);
    for(const side of [-1,1]) {
      fork(end,angle+side*(.35+rand()*.43)+tilt,length*(.59+rand()*.22),depth-1);
    }
  }

  const base={x:0,y:781};
  const heart={x:-12,y:548};
  const crown={x:15,y:362};
  branch(base,heart,38,-35);
  branch(heart,crown,21,24);
  branch(crown,{x:-9,y:210},11,-22);
  for(const side of [-1,1]){
    for(let j=0;j<11;j++){
      const x=side*(85+rand()*555);
      const foot={x:x*.37,y:792+jitter(32)};
      const end={x,y:806+rand()*105};
      branch({x:jitter(19),y:696+rand()*64},foot,3+rand()*5,side*jitter(30),true);
      branch(foot,end,2+rand()*2,jitter(59),true);
      for(let k=0;k<4;k++) {
        branch(end,{x:x+side*rand()*160,y:end.y+jitter(58)},.65,jitter(24),true);
      }
    }

    const limb={x:side*315,y:543+jitter(24)};
    branch({x:0,y:637},limb,10,side*16);
    fork(limb,side===1?-.23:PI+.23,130,4);
    fork(limb,side===1 ? .7 : PI-.7,85,3);

    // each bough has its own silhouette, with fine subdivisions at the perimeter.
    const routes=[
      [heart, 202,448, 420,409, -.16,100],
      [heart, 158,387, 400,300, -.42,114],
      [crown, 159,295, 304,196, -.62,92],
      [crown, 74,225, 140,131, -1.18,64],
      [{x:-9,y:210}, 30,168, 42,129, -1.42,46],
    ] as const;
    routes.forEach(([origin,x,y,u,v,angle,length],i)=>{
      const elbow={x:side*x+jitter(17),y:y+jitter(16)};
      const tip={x:side*u+jitter(16),y:v+jitter(23)};
      branch(origin,elbow,13-i*1.9,-side*20);
      branch(elbow,tip,8-i,jitter(32));
      fork(tip,side===1?angle:PI-angle,length,4);
      fork(elbow,side===1?angle-.83:PI-angle+.83,length*.87,3);
      fork(tip,side===1?angle+.9:PI-angle-.9,length*.81,3);
    });
  }

  for (const side of [-1,1]) {
    const shoulder={x:side*290,y:258+jitter(20)};
    branch({x:side*115,y:402},shoulder,5,side*55);
    fork(shoulder,side===1 ? -1.21 : PI+1.21,92,4);
    fork(shoulder,side===1 ? -.55 : PI+.55,72,4);
  }
  for(const p of tips){
    for(let j=0;j<22;j++){
      const q=tips[Math.floor(rand()*tips.length)];
      if(Math.hypot(p.x-q.x,p.y-q.y)>166) continue;
      ink.lineWidth=.6;
      ink.globalAlpha=.24;
      ink.strokeStyle="#bbdbe9";
      stroke({a:p,b:{x:p.x+jitter(45),y:p.y+jitter(35)},c:q,d:q});
    }
    ink.globalAlpha=.35+rand()*.56;
    ink.fillStyle=rand()>.33?"#70f7f1":"#e5f9ff";
    const size=1+rand()**3*4;
    ink.fillRect(p.x-size/2,p.y-size/2,size,size);
  }
  for(const p of joints) {
    const r=2+rand()*5;
    ink.globalAlpha=.95;
    ink.fillStyle="#081820";
    ink.strokeStyle="#87eded";
    ink.lineWidth=1;
    ink.beginPath();
    ink.arc(p.x,p.y,r,0,PI*2);
    ink.fill();
    ink.stroke();
  }

  const pulse=document.createElement("canvas");
  pulse.width=pulse.height=48;
  const light=pulse.getContext("2d")!;
  const halo=light.createRadialGradient(24,24,0,24,24,24);
  halo.addColorStop(0,"#ffffff");
  halo.addColorStop(.1,"#bfffff");
  halo.addColorStop(.25,"#50ecff83");
  halo.addColorStop(1,"#00bcff00");
  light.fillStyle=halo;
  light.fillRect(0,0,48,48);
  ctx.scale(dpr,dpr);
  return (time:number,dx:number,dy:number)=>{
    ctx.clearRect(0,0,w,h);
    ctx.save();
    ctx.translate(dx*9,dy*5);
    ctx.drawImage(still,0,0,w,h);
    ctx.translate(w/2,0);
    ctx.globalCompositeOperation="lighter";
    for (const {path,speed,offset,size} of signals) {
      const t=(time*speed+offset)%1;
      const progress=t<0?t+1:t;
      const p=along(path,progress);
      const r=size*(w<600?2.7:5);
      ctx.globalAlpha=sin(PI*progress)**2;
      ctx.drawImage(pulse,p.x*sx-r,top+p.y*heightScale-r,r*2,r*2);
    }
    ctx.restore();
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
