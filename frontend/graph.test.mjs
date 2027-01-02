import test from "node:test";
import assert from "node:assert/strict";
import { graph, neighbors } from "./app/graph.ts";

function sample(groups, links = []) {
  const ids = [...new Set(groups.flat())];
  return {
    topic: "test topic",
    records: ids.map(id => ({selection: {paper: {arxiv_id: id, title: "paper " + id}}})),
    landscape: {
      clusters: groups.map((paper_ids, i) => ({name: "group " + i, paper_ids})),
      inferred_links: links,
    },
  };
}

test("shared papers appear once and never acquire invented links", () => {
  const {points, links} = graph(sample([["a","b","c"],["c","d","e"]]));
  assert.equal(points.length, 8);
  assert.deepEqual(points.find(p => p.id === "c").groups, [0,1]);
  assert.deepEqual(neighbors("c", links), new Set(["c","group-0","group-1"]));
  assert.ok(links.every(l => !l.inferred));
});

test("dense maps preserve evidence edges and settle consistently", () => {
  const groups = Array.from({length: 6}, (_, i) => Array.from({length: 4}, (_, j) => i+"."+j));
  const data = sample(groups, [{source:"0.1",target:"5.3"}]);
  const {points,links} = graph(data);
  assert.deepEqual(points, graph(data).points);
  assert.ok(neighbors("5.3", links).has("0.1"));
  assert.equal(links.filter(l => l.inferred).length, 1);
  for (const p of points) {
    for (const q of points) if (q !== p) assert.ok(Math.hypot(p.x-q.x,p.y-q.y) > 56);
  }
});
