export async function libraryReady() {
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
