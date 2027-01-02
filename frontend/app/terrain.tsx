const points = [
  [55,139],[110,141],[140,113],[188,130],[227,101],[260,87],[278,142],[367,110],
  [400,190],[431,166],[457,41],[504,58],[549,141],[608,83],[596,48],[671,19],
  [702,90],[622,112],[754,173],[801,151],[859,113],[920,146],[738,206],[635,141],
];

// the ridges share a baseline so the line spacing tightens near each summit.
const contours = Array.from({length: 92}, (_, i) => {
  const t = i / 91;
  let d = "";
  for (let x = -160; x <= 970; x += 5) {
    const peak = (center: number, width: number) => Math.exp(-(((x - center) / width) ** 2));
    const y = 162 - x * .133 + 255*t + 6*Math.sin(x/38+t*9) + 2*Math.sin(x/12+t*15)
      - (80*peak(470,87)+41*peak(720,90)+40*peak(225,74))*(1-t)**3
      - (52*peak(385,91)+42*peak(687,102)+55*peak(920,71))*Math.sin(t*Math.PI)**2
      - (101*peak(556,128)+48*peak(353,76))*t**1.45 + 1.6*Math.sin(x/6+t*16)*Math.sin(x/19-t*11);
    d += (d ? "L" : "M") + x + " " + y.toFixed(1);
  }
  return d;
}).join("");

export default function Terrain() {
  return <svg className="terrain" aria-hidden="true" viewBox="0 0 900 370" preserveAspectRatio="none">
    <defs>
      <linearGradient id="fade"><stop stopColor="white" stopOpacity="0"/><stop offset=".48" stopColor="white"/></linearGradient>
      <linearGradient id="bottom" x2="0" y2="1"><stop offset=".46" stopColor="white"/><stop offset="1" stopColor="white" stopOpacity="0"/></linearGradient>
      <mask id="left"><rect width="100%" height="100%" fill="url(#fade)"/></mask>
      <mask id="base"><rect width="100%" height="100%" fill="url(#bottom)"/></mask>
    </defs>
    <g mask="url(#left)"><g mask="url(#base)">
      <path d={contours} fill="none" stroke="#368b87" strokeWidth=".58" opacity=".82"/>
    </g></g>
    <g transform="translate(80 0) scale(.94 1)" fill="#005354">
      <path d="M55 139 140 113 188 130 260 87 367 110 457 41 504 58 608 83 671 19 702 90 754 173 801 151 859 113M55 139 110 141 188 130 278 142 367 110M227 101 260 87 278 142 400 190 431 166 549 141 608 83 596 48 671 19 622 112 549 141 702 90M549 141 635 141 754 173 738 206 801 151 920 146M671 19 859 113" fill="none" stroke="currentColor" strokeWidth=".75" opacity=".6"/>
      {points.map(([x,y],i)=><circle key={i} cx={x} cy={y} r={[12,15,16,22].includes(i)?5:2.7}/>)}
    </g>
  </svg>;
}

export function MiniMap({index}: {index: number}) {
  const [a,b] = [["#57328b","#cc4175"],["#008464","#005459"],["#ce9200","#b65a07"]][index%3];
  const dots = index%3===2
    ? [[4,30],[13,17],[20,38],[29,11],[37,26],[50,48],[59,29],[68,7],[82,19],[81,41],[95,12],[106,6],[105,31],[117,41],[120,21]]
    : [[5,39],[17,18],[20,31],[30,7],[41,21],[55,12],[49,44],[65,28],[75,10],[84,39],[96,3],[106,12],[100,33],[119,26],[109,44]];
  return <svg className="mini" viewBox="0 0 125 50" aria-hidden="true">
    {dots.map(([x,y],i)=>{
      const color=i<8?a:b;
      const cy = index%3 === 1 ? 50-y : y;
      return <g key={i} stroke={color}>
        <path fill="none" opacity=".45" strokeWidth=".65" d={`M${x} ${cy} L${i<8?"49 35":"91 27"} M${x} ${cy} L${dots[i+1]?.[0]??x} ${index%3===1?50-(dots[i+1]?.[1]??y):dots[i+1]?.[1]??y}`}/>
        <circle cx={x} cy={cy} r="2.3" fill={color}/>
      </g>;
    })}
    <circle cx="49" cy="35" r="6" fill={a}/><circle cx="91" cy="27" r="5" fill={b}/>
  </svg>;
}
