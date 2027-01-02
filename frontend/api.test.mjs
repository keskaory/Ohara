import test from "node:test";
import assert from "node:assert/strict";
import { api, count, guidedSearch, request, start, startingTopic, title } from "./app/api.ts";

test("guided searches reuse matching saved maps and leave ordinary topics alone", async t => {
  assert.equal(startingTopic("Jarvis, show me where to start with RAG"), "RAG");
  assert.equal(startingTopic("where should I begin with graph neural networks?"), "graph neural networks");
  assert.equal(startingTopic("where do I start?"), "");
  assert.equal(startingTopic("learning to rank"), null);
  const fetch = t.mock.method(globalThis, "fetch", async (url, options) =>
    options.method ? Response.json({id:"new"}) : Response.json([
      {id:"saved", topic:"retrieval-augmented generation", query:"retrieval augmented generation"},
    ]));
  assert.equal(await guidedSearch("RAG"), "/landscape/saved?guide=1#knowledge-map");
  assert.equal(fetch.mock.callCount(), 1);
  assert.equal(await guidedSearch("GNN"), "/research/new?guide=1#knowledge-map");
});

test("only explicit refresh bypasses the retrieval cache", async t => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, api + "/jobs");
    assert.equal(options.method, "POST");
    calls.push(JSON.parse(options.body));
    return Response.json({id: "job"}, {status: 202});
  });
  assert.equal((await start("rag")).id, "job");
  await start("rag", true);
  assert.deepEqual(calls, [
    {query: "rag", force_refresh: false},
    {query: "rag", force_refresh: true},
  ]);
});

test("keep server guidance and explain a lost connection", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () =>
    Response.json({detail: "Wait for this search."}, {status: 409}));
  await assert.rejects(start("rag", true), /Wait for this search/);
  fetch.mock.mockImplementation(async () => { throw new TypeError("offline"); });
  await assert.rejects(request("/landscapes"), /Check that the API is running/);
});

test("display topic names and actual counts", () => {
  assert.equal(title("ai agents"), "AI agents");
  assert.equal(title("small llms"), "Small LLMs");
  assert.equal(count(1), "1 paper");
  assert.equal(count(0, "cluster"), "0 clusters");
});
