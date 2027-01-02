import Run from "../../run";

export default async function JobPage({params}: {params: Promise<{id: string}>}) {
  return <Run id={(await params).id}/>;
}
