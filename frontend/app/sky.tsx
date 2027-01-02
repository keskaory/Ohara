"use client";

import { useEffect, useRef } from "react";

export default function Sky() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const {sin, cos, PI} = Math;

    function draw(c: CanvasRenderingContext2D) {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      const dpr = Math.min(devicePixelRatio, 2);
      canvas.width = w*dpr;
      canvas.height = h*dpr;
      c.scale(dpr,dpr);
      // fixed seed keeps the same sky through resizes and theme changes.
      let seed = 183;
      function rand() {
        seed = seed*16807 % 2147483647;
        return seed/2147483647;
      }
      function light(x:number,y:number,r:number,color:string) {
        const glow = c.createRadialGradient(x,y,0,x,y,r);
        glow.addColorStop(0,color);
        glow.addColorStop(1,"transparent");
        c.fillStyle=glow;
        c.fillRect(x-r,y-r,r*2,r*2);
      }
      c.globalCompositeOperation="lighter";
      for(let i=0;i<w*2;i++) {
        const size=rand()**5*1.4+.45;
        c.fillStyle="rgba(173,222,255,"+rand()*.58+")";
        c.fillRect(rand()*w,rand()*h,size,size);
      }
      const scale = Math.max(w,840);
      function ridge(x:number,z:number) {
        const u=(x-w/2)/scale;
        return h*(.29+z*.55
          + .065*sin(u*12 + z*7)
          + .09*cos(6*u-z*4)
          + .048*cos(22*u+z*6)
          + .019*sin(41*u+z*8));
      }
      for(let i=0;i<96;i++) {
        const z=i/95;
        c.beginPath();
        for(let x=-4;x<=w+6;x+=5) c.lineTo(x,ridge(x,z));
        c.lineWidth=.55;
        c.strokeStyle="rgba(97,211,241,"+(.035+rand()*.15)+")";
        c.stroke();
        for(let j=0;j<w/4;j++) {
          const x=rand()*w, y=ridge(x,z)+(rand()-.5)*h*.066;
          const s=.5+rand()**6*1.65;
          c.fillStyle=rand()>.25?"rgba(95,212,246,.5)":"rgba(255,203,160,.75)";
          c.fillRect(x,y,s,s);
        }
      }
      const stars=Array.from({length:Math.floor(w/32)},()=> {
        const x=rand()*w;
        return {x,y:ridge(x,.08+rand()*.65),r:rand()**3*3.8+1.3};
      });
      for(const p of stars) {
        for(const q of stars) {
          if(q.x<=p.x || Math.hypot(q.x-p.x,q.y-p.y)>scale*.137) continue;
          c.beginPath();
          c.moveTo(p.x,p.y);
          c.lineTo(q.x,q.y);
          c.strokeStyle="rgba(133,221,249,.33)";
          c.stroke();
        }
        light(p.x,p.y,p.r*6,"#279dce90");
        c.fillStyle="#b5f7ff";
        c.beginPath();
        c.arc(p.x,p.y,p.r,0,PI*2);
        c.fill();
      }
    }
    const observer = new ResizeObserver(()=>draw(ctx));
    observer.observe(canvas);
    return ()=>observer.disconnect();
  },[]);
  return <canvas ref={ref} className="sky" aria-hidden="true"/>;
}
