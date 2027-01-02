import SearchBox from "./search";
import Library from "./library-list";
import Terrain from "./terrain";
import Sky from "./sky";

export default async function Home({searchParams}: {searchParams: Promise<{topic?: string}>}) {
  const params = await searchParams;
  const topic = typeof params.topic === "string" ? params.topic.slice(0,240) : "";
  return <main className="home">
    <Terrain/>
    <section className="intro">
      <Sky/>
      <h1><span>Ohara</span>What will you explore?</h1>
      <SearchBox key={topic} initial={topic}/>
      <div className="intro-copy">
        <p>Start with a question. Ohara searches arXiv, groups related papers and suggests what to read first.</p>
        <p>Follow a connection on the map or open a citation to check the authors’ own words.</p>
      </div>
    </section>
    <Library recent/>
  </main>;
}
