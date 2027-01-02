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

type Touch = Point & {power:number; wave:Point & {start:number}};

function landscape(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const dpr = Math.min(devicePixelRatio, 2);
  canvas.width = w*dpr;
  canvas.height = h*dpr;
  ctx.scale(dpr,dpr);
  const sx=w/1460, sy=h/900;
  const scale=Math.min(1.25,Math.sqrt(sx*sy));
  let seed = 195;
  function rand() {
    seed = seed*16807 % 2147483647;
    return seed/2147483647;
  }
  const jitter=(r:number)=>(rand()-.5)*r*2;
  const {sin,cos,PI}=Math;
  const strands: Fiber[][] = [[],[],[]];
  const leaves: (Point & {size:number; phase:number})[] = [];
  const signals: {path:Fiber; speed:number; offset:number}[] = [];

  // keep a common spine for each bundle so the light follows the wood as it bends.
  function limb(a:Point,bx:number,by:number,cx:number,cy:number,x:number,y:number,r:number,twig=false) {
    const path={a,b:{x:bx,y:by},c:{x:cx,y:cy},d:{x,y}};
    const count=Math.ceil(r*2.2);
    for(let i=0;i<count;i++) {
      const drift=jitter(r);
      const spread=i%5===0 ? r*3.8 : r*1.4;
      strands[i%7===0 ? 2 : i%3===0 ? 1 : 0].push({
        a:{x:a.x+drift,y:a.y+jitter(r*.4)},
        b:{x:bx+drift+jitter(spread),y:by+jitter(spread)},
        c:{x:cx+drift*.6+jitter(spread),y:cy+jitter(spread)},
        d:{x:x+drift*.48,y:y+jitter(r*.28)},
      });
    }
    if(r>2 || rand()<.12) signals.push({path,speed:.16+rand()*.34,offset:rand()});
    if(!twig && r>=6 && a.y<690) {
      const side=x>a.x ? 1 : -1;
      for(let i=0;i<4;i++) {
        const t=.28+i*.18+jitter(.07);
        const angle=(i===1 ? .55 : -.91)+jitter(.55);
        spray(along(path,t),side===1 ? angle : PI-angle,44+rand()*48,3);
      }
    }
    return path.d;
  }

  function spray(a:Point,angle:number,len:number,depth:number) {
    const bend=jitter(.52);
    const end=limb(a,a.x+cos(angle)*len*.48,a.y+sin(angle)*len*.42,
      a.x+cos(angle+bend)*len*.72,a.y+sin(angle+bend)*len*.63,
      a.x+cos(angle+bend*.65)*len,a.y+sin(angle+bend*.65)*len*.88,
      .4+depth**2*.28,true);
    if(depth) {
      spray(end,angle+bend*.6-.12,len*(.62+rand()*.3),depth-1);
      spray(end,angle+(rand()<.5 ? -1 : 1)*(.44+rand()*.82),len*(.42+rand()*.36),depth-1);
    } else {
      leaves.push({...end,size:1+rand()**3*2.4,phase:rand()*PI*2});
      for(let i=0;i<6;i++) {
        const span=rand()**1.5*62;
        leaves.push({x:end.x+jitter(span),y:end.y+jitter(span*.65),size:.45+rand(),phase:rand()*PI*2});
      }
    }
  }

  // draw the long gestures by hand, then grow smaller forks from their tips.
  const base={x:-48,y:767};
  const split=limb(base,-88,683,77,658,9,531,39);
  const high=limb(split,-22,438,-128,426,-109,305,20);
  const peak=limb(high,-88,218,-167,206,-221,175,9);
  spray(peak,-2.81,88,4);
  spray(peak,-1.96,45,3);
  spray(limb(high,-77,218,23,220,32,146,6),-1.1,43,3);
  const left=limb(split,-89,496,-257,530,-355,402,18);
  const elbow=limb(left,-403,334,-394,268,-493,245,9);
  spray(elbow,-2.77,83,4);
  spray(elbow,-1.47,57,3);
  spray(limb(left,-457,387,-492,438,-593,370,7),-2.67,53,4);
  spray(limb(left,-416,365,-290,348,-337,253,5),-1.93,62,4);
  spray(limb({x:-6,y:650},-160,555,-397,681,-523,520,11),-2.94,74,4);
  const right=limb(split,143,429,324,503,427,325,17);
  spray(limb(right,472,254,518,286,572,225,8),-.84,74,4);
  spray(right,-1.42,87,4);
  const arch=limb(high,8,277,91,149,235,186,11);
  spray(arch,-.47,85,4);
  spray(arch,.57,60,3);
  const low=limb({x:24,y:601},144,540,354,654,497,501,13);
  spray(low,-.22,87,4);
  spray(limb(low,541,451,506,405,562,365,5),-.63,53,3);
  spray(limb(low,542,482,545,563,601,548,4),.24,49,3);

  for(const side of [-1,1]) {
    for(let i=0;i<8;i++) {
      const x=side*(100+rand()*386);
      const y=766+rand()*85;
      const foot=limb({x:-30+jitter(13),y:694+rand()*47},-88,816,x*.45,735+jitter(48),x,y,3+rand()*7);
      for(let j=0;j<3;j++) {
        const end=limb(foot,x+side*36,y+jitter(42),x+side*81,y+jitter(50),
          x+side*(60+rand()*94),y+jitter(35)+16,1+rand()*2);
        spray(end,side===1 ? .28 : PI-.28,44+rand()*45,2);
      }
    }
  }

  const pulse=document.createElement("canvas");
  pulse.width=pulse.height=48;
  const light=pulse.getContext("2d")!;
  const halo=light.createRadialGradient(24,24,0,24,24,24);
  halo.addColorStop(0,"#ffffff");
  halo.addColorStop(.12,"#bfffff");
  halo.addColorStop(.25,"#50ecff83");
  halo.addColorStop(1,"#00bcff00");
  light.fillStyle=halo;
  light.fillRect(0,0,48,48);

  const reach=Math.min(185,w*.28);
  return (time:number,touch:Touch)=>{
    const age=time-touch.wave.start;
    function bend(p:Point) {
      const x=w/2+p.x*sx, y=p.y*sy;
      const sway=Math.max(0,1-p.y/730);
      const wind=sin(time*1.15+p.x*.008+p.y*.01)+.5*sin(time*1.87+p.x*.017);
      const dx=touch.x-x, dy=touch.y-y;
      const pull=touch.power*Math.max(0,1-(dx*dx+dy*dy)/(reach*reach))**2;
      const rx=x-touch.wave.x, ry=y-touch.wave.y;
      const dist=age<1.55 ? Math.sqrt(rx*rx+ry*ry) : 0;
      const wave=Math.max(0,1-age/1.55)*Math.max(0,1-Math.abs(dist-age*Math.max(600,w*.58))/120)**2;
      const push=wave*40/(dist+40);
      return {
        x:x+scale*sway*wind*13+dx*pull*.62+rx*push,
        y:y+scale*sway*6*cos(time+p.x*.013)+dy*pull*.62+ry*push,
        glow:pull*.65+wave,
      };
    }
    ctx.clearRect(0,0,w,h);
    const colors=["#b6ecf932","#71dae660","#efffff86"];
    ctx.lineWidth=Math.max(.5,.77*scale);
    strands.forEach((group,i)=>{
      ctx.beginPath();
      for(const path of group) {
        const a=bend(path.a), b=bend(path.b), c=bend(path.c), d=bend(path.d);
        ctx.moveTo(a.x,a.y);
        ctx.bezierCurveTo(b.x,b.y,c.x,c.y,d.x,d.y);
      }
      ctx.strokeStyle=colors[i];
      ctx.stroke();
    });
    ctx.fillStyle="#a5f6ff";
    for(const leaf of leaves) {
      const {x,y,glow}=bend(leaf);
      const r=leaf.size*scale;
      ctx.globalAlpha=Math.min(1,.57+.27*sin(time*1.4+leaf.phase)+glow);
      ctx.fillRect(x-r/2,y-r/2,r,r);
      if(leaf.size>2 || glow>.12 && leaf.size>1) {
        const s=r*(3.6+glow*4);
        ctx.drawImage(pulse,x-s,y-s,s*2,s*2);
      }
    }
    for(const {path,speed,offset} of signals) {
      const t=(time*speed+offset)%1;
      const {x,y,glow}=bend(along(path,t));
      const r=(10+glow*16)*scale;
      ctx.globalAlpha=sin(PI*t)**2;
      ctx.drawImage(pulse,x-r,y-r,r*2,r*2);
    }
    ctx.globalAlpha=1;
  };
}

export default function Sky() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [paused,setPaused] = useState(false);
  const elapsed = useRef(0);
  const pointer = useRef({x:0,y:0,power:0,wave:{x:0,y:0,start:-2}});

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
    const touch = pointer.current;
    const intro = canvas.parentElement!;
    let target:Point | null = null;
    let paint = landscape(canvas,ctx);

    function tick(now: number) {
      if (now-last >= 32) {
        elapsed.current += Math.min(64,now-last)/1000;
        last = now;
        touch.power += ((target ? 1 : 0)-touch.power)*.16;
        if (target) {
          touch.x += (target.x-touch.x)*.28;
          touch.y += (target.y-touch.y)*.28;
        }
        paint(elapsed.current,touch);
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
      const rect = canvas.getBoundingClientRect();
      target = {x:event.clientX-rect.left,y:event.clientY-rect.top};
      if (touch.power<.01) Object.assign(touch,target);
      if (event.type === "pointerdown" && !(event.target as Element).closest("a,button,input,label")) {
        touch.wave = {...target,start:elapsed.current};
      }
    }
    function leave() {
      target = null;
    }
    const resize = new ResizeObserver(()=>{
      paint = landscape(canvas,ctx);
      paint(elapsed.current,touch);
    });
    const viewport = new IntersectionObserver(([entry])=>{
      visible = entry.isIntersecting;
      update();
    });
    resize.observe(canvas);
    viewport.observe(canvas);
    intro.addEventListener("pointermove",move);
    intro.addEventListener("pointerdown",move);
    intro.addEventListener("pointerleave",leave);
    intro.addEventListener("pointercancel",leave);
    document.addEventListener("visibilitychange",update);
    return ()=>{
      cancelAnimationFrame(frame);
      resize.disconnect();
      viewport.disconnect();
      intro.removeEventListener("pointermove",move);
      intro.removeEventListener("pointerdown",move);
      intro.removeEventListener("pointerleave",leave);
      intro.removeEventListener("pointercancel",leave);
      document.removeEventListener("visibilitychange",update);
    };
  },[paused]);

  return <>
    <canvas ref={ref} className="sky" aria-hidden="true"/>
    <button className="sky-control" aria-label={paused?"Play background":"Pause background"}
      onClick={()=>setPaused(!paused)}>{paused?<Play/>:<Pause/>}</button>
  </>;
}
