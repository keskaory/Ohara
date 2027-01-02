import SearchBox from "./search";
import Library from "./library-list";
import Terrain from "./terrain";

export default async function Home({searchParams}: {searchParams: Promise<{topic?: string}>}) {
  const {topic} = await searchParams;
  return <main className="home">
    <Terrain/>
    <section className="intro">
      <h1>What will you explore?</h1>
      <SearchBox key={topic} initial={topic}/>
    </section>
    <Library recent/>
  </main>;
}
