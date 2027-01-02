import Run from "../../run";

export default async function LandscapePage({params}: {params: Promise<{id: string}>}) {
  return <Run id={(await params).id} saved/>;
}
