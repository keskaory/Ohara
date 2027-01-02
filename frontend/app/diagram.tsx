export default function Diagram(){
  return <figure className="diagram" aria-label="How retrieval-augmented generation works">
    <svg viewBox="0 0 620 122" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <defs><pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 4 4 0" strokeWidth=".65"/></pattern></defs>
      <path d="M77 27H103C176 27 173 100 104 100H81Q66 115 45 116L55 96C13 79 23 27 77 27Z" fill="url(#hatch)"/>
      <path d="M77 24H103C168 24 168 94 103 94H76L45 116L55 91C13 74 23 24 77 24Z" fill="#f2faf6"/>
      <path d="M82 48C82 34 106 34 106 48S94 58 94 66" strokeWidth="6"/><circle cx="94" cy="77" r="3.5" fill="currentColor"/>
      {[165,395].map(x=><g transform={"translate("+x+" 65)"} key={x}><path strokeDasharray="1 8" strokeWidth="3" d="M0 0H69"/><path d="M72 0 65 -4V4Z" fill="currentColor"/></g>)}
      {[24,12,0].map(x=><g key={x} transform={`translate(${251+x} ${27-x*.8})`}>
        <rect x="4" y="5" width="81" height="83" rx="4" fill="url(#hatch)"/><rect width="81" height="83" rx="4" fill="#f1f9f5"/>
        <path d="M13 16H65 M13 28H60 M13 40H47 M13 52H59 M13 64H54"/>
      </g>)}
      <path d="M345 81 371 107Q379 116 384 107L356 78" fill="url(#hatch)"/>
      <circle cx="332" cy="65" r="29" fill="#deeee8"/><circle cx="332" cy="65" r="23" fill="#f2faf6"/><path d="M317 65Q318 52 332 50"/>
      <path d="M485 106V13H552L576 37V106Z" fill="#f4faf7"/><path d="M552 13V37H576Z" fill="url(#hatch)"/>
      <path d="M498 29H532M498 39H521M498 54H555M498 64H546M498 74H534M498 85H536"/>
      <circle cx="573" cy="87" r="25" fill="#eff9f4"/><path d="m562 87 8 8 15-17" strokeWidth="4"/>
    </svg>
    <figcaption><span>Question</span><span>Retrieve passages</span><span>Generate answer</span></figcaption>
  </figure>;
}
