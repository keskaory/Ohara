import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from "d3-force";
import type { SimulationNodeDatum } from "d3-force";
import type { Research } from "./api";

export const palette = ["#2bad98", "#497cdd", "#dcba32", "#f6776c", "#8265c7", "#91b969"];

export type Point = SimulationNodeDatum & {
  id: string;
  kind: "topic" | "cluster" | "paper";
  label: string;
  color: string;
  x: number;
  y: number;
  groups: number[];
};

export type Connection = { source: string; target: string; inferred: boolean };

export function graph(data: Research) {
  const map = data.landscape!;
  const root: Point = {
    id: "topic", kind: "topic", label: data.topic, color: "#006158",
    x: 0, y: 0, fx: 0, fy: 0, groups: [],
  };
  const points = [root];
  const links: Connection[] = [];
  const papers = new Map<string, Point>();
  const total = map.clusters.length;
  const sparse = total <= 2;

  map.clusters.forEach((cluster, index) => {
    const angle = Math.PI + Math.PI * 2 * index / total + (sparse ? 0.16 : Math.PI / total);
    const center: Point = {
      id: "group-" + index, kind: "cluster", label: cluster.name, groups: [index],
      color: palette[index % palette.length],
      x: Math.cos(angle) * (sparse ? 207 : 315),
      y: Math.sin(angle) * (sparse ? 255 : 197),
    };
    points.push(center);
    links.push({ source: root.id, target: center.id, inferred: false });
    cluster.paper_ids.forEach((id, j) => {
      links.push({ source: center.id, target: id, inferred: false });
      const shared = papers.get(id);
      if (shared) {
        shared.groups.push(index);
        return;
      }
      const paper = data.records.find(row => row.selection.paper.arxiv_id === id)!.selection.paper;
      const offset = j / Math.max(1, cluster.paper_ids.length - 1) - 0.5;
      const direction = angle + (cluster.paper_ids.length === 1 ? 0 : offset * (sparse ? 2 : 2.65));
      const radius = sparse ? 133 : 85;
      const point: Point = {
        id, kind: "paper", label: paper.title, groups: [index], color: center.color,
        x: center.x + Math.cos(direction) * radius,
        y: center.y + Math.sin(direction) * radius,
      };
      papers.set(id, point);
      points.push(point);
    });
  });

  for (const link of map.inferred_links) {
    links.push({ source: link.source, target: link.target, inferred: true });
  }

  // d3 replaces edge ids with node objects, so keep the render data separate.
  const springs = forceLink<Point, Connection>(links.map(edge => ({ ...edge })))
    .id(p => p.id)
    .distance((_, i) => links[i].inferred ? 180 : links[i].source === "topic" ? 240 : sparse ? 132 : 86)
    .strength((_, i) => links[i].inferred ? 0.02 : 0.12);
  forceSimulation(points).stop()
    .force("links", springs)
    .force("charge", forceManyBody().strength(-180))
    .force("space", forceCollide<Point>().radius(p => p.kind === "topic" ? 86 : p.kind === "cluster" ? 58 : 35))
    .force("x", forceX<Point>(p => p.x).strength(0.34))
    .force("y", forceY<Point>(p => p.y).strength(0.34))
    .tick(110);

  return { points, links };
}

export function neighbors(id: string, links: Connection[]) {
  const ids = new Set([id]);
  for (const { source, target } of links) {
    if (source === id) ids.add(target);
    if (target === id) ids.add(source);
  }
  return ids;
}
