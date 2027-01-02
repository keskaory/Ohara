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
