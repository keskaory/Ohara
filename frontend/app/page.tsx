async function libraryReady() {
  try {
    const response = await fetch("http://127.0.0.1:8000/api/v1/health", {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    return response.ok && (await response.json()).status === "ok";
  } catch {
    return false;
  }
}

export default async function Home() {
  const ready = await libraryReady();

  return (
    <main className="mx-auto max-w-3xl px-6 pt-[18vh] text-stone-950">
      <h1 className="font-serif text-7xl tracking-tight">Ohara</h1>
      <p className="mt-6 flex items-center gap-3 text-lg">
        <span className={`size-3 rounded-full ${ready ? "bg-teal-700" : "bg-amber-600"}`} />
        {ready ? "Local library connected" : "Library unavailable. Check the API and reload."}
      </p>
      <div className="mt-8 flex gap-6 border-t border-stone-200 pt-5 text-teal-800 underline underline-offset-4">
        <a href="/">Check again</a>
        <a href="http://127.0.0.1:8000/docs">API docs</a>
      </div>
    </main>
  );
}
