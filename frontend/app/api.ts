export const api = "http://127.0.0.1:8000/api/v1";

export async function request<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(api + path, {
    cache: "no-store", signal: AbortSignal.timeout(12000),
    ...(body && {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}),
  }).catch(() => { throw new Error("Can’t reach Ohara. Check that the API is running and try again."); });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "Couldn’t load this request.");
  }
  return response.json();
}

export const start = (query: string, force_refresh = false) =>
  request<{id: string}>("/jobs", {query, force_refresh});

export function startingTopic(input: string) {
  const words = input.trim().replace(/^(?:hey\s+)?(?:jarvis|ohara)[,:]?\s+/i, "");
  const match = words.match(/^(?:show me where to start|where (?:do|should|can) i (?:start|begin)|get me started|what should i read first)(?:\s+(?:with|on|in|for|about)\s+(.+?))?[?!.]*$/i);
  return match ? (match[1] || "").trim() : null;
}

export function topicKey(input: string) {
  const name = input.toLowerCase().replace(/[-\s]+/g," ").trim();
  const aliases: Record<string,string> = {
    "retrieval augmented generation":"rag", "graph neural networks":"gnn",
    "diffusion policy learning":"diffusion policy", "large language models":"llm",
  };
  return Object.hasOwn(aliases,name) ? aliases[name] : name;
}

export async function guidedSearch(topic: string) {
  const maps = await request<Saved[]>("/landscapes");
  const saved = maps.find(m => [m.query,m.topic].some(q => topicKey(q) === topicKey(topic)));
  const path = saved ? "/landscape/"+saved.id : "/research/"+(await start(topic)).id;
  return path+"?guide=1#knowledge-map";
}

export type Saved = { id: string; job_id: string; query: string; topic: string; searched_at: string; paper_count: number };
export type Job = {id: string; query: string; status: string; error: string | null; created_at: string};
export type Progress = { id: number; stage: string; status: string; papers: number | null };
export type Finding = {text: string; evidence: string[]; basis: string};
export type Paper = {arxiv_id: string; title: string; authors: string[]; published: string; abstract: string; url: string; pdf_url: string};
export type Entry = {
  selection: {paper: Paper; reason: string};
  analysis: {
    claims: {kind: string; summary: string; quote: string}[];
    interpretation: {why_read: string; difficulty: string; prerequisites: string[]; concepts: string[]};
  };
  evidence_ids: string[];
};
export type Cluster = {name: string; central_question: string; description: Finding; paper_ids: string[]; representative: string};
export type Research = {
  search_id: string; topic: string; records: Entry[]; status: string; clarification: string | null;
  coverage: string; failed_queries: number; issues: {stage: string; reason: string}[];
  landscape: null | {
    overview: Finding[]; clusters: Cluster[]; open_problems: Finding[]; tensions: Finding[];
    inferred_links: {source: string; target: string; relation: string; explanation: Finding}[];
  };
  reading_path: null | {steps: {paper_id: string; objective: string; why_next: string; requires: string[]}[]};
};

export function title(topic: string) {
  if (topic === "retrieval-augmented generation") return "Retrieval-Augmented Generation";
  return topic.replace(/\b(ai|rag|llms?|gnns?|nlp)\b/gi, word => word.toUpperCase().replace(/S$/, "s"))
    .replace(/^./, c => c.toUpperCase());
}

export function count(n: number, noun = "paper") {
  return n + " " + noun + (n === 1 ? "" : "s");
}
