import type { components } from "@/generated/openapi";

export type Space = components["schemas"]["SpaceResponse"];

export function summarizeSpaces(spaces: Space[]) {
  const active = spaces.filter(space => space.active).length;

  return {
    total: spaces.length,
    active,
    inactive: spaces.length - active,
  };
}

export function polygonPoints(space: Space) {
  return space.polygon
    .map(([x, y]) => `${x},${y}`)
    .join(" ");
}

export function regionBounds(spaces: Space[]) {
  const points = spaces.flatMap(space => space.polygon);

  if (!points.length) {
    return "0 0 100 100";
  }

  const xs = points.map(point => point[0]);
  const ys = points.map(point => point[1]);

  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const maxX = Math.max(...xs);
  const maxY = Math.max(...ys);

  const padding = 20;

  return [
    minX - padding,
    minY - padding,
    maxX - minX + padding * 2,
    maxY - minY + padding * 2,
  ].join(" ");
}