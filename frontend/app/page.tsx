import SearchBox from "./search";
import Library from "./library-list";
import Sky from "./sky";

export default async function Home({searchParams}: {searchParams: Promise<{topic?: string}>}) {
  const params = await searchParams;
  const topic = typeof params.topic === "string" ? params.topic.slice(0,240) : "";
  return <main className="home">
    <section className="intro">
      <Sky/>
      <div className="welcome">
        <h1>Ohara</h1>
        <p>An AI research assistant that maps related papers from arXiv and suggests what to read first.</p>
      </div>
      <div className="topic-search">
        <label htmlFor="search">Enter a topic or question, then select Explore.</label>
        <SearchBox key={topic} initial={topic}/>
      </div>
    </section>
    <Library recent/>
  </main>;
}
