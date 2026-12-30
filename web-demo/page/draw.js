// The pen. Lines are computed once with a small wobble, always the same one, so
// that nothing shimmers when a part moves.
const SVG = "http://www.w3.org/2000/svg";

export function el(name, attributes = {}, ...children) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

/** The same random numbers for the same seed. */
export function dice(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

const at = (value) => Number(value.toFixed(1));

/** A smooth curve through the points. */
export function through(points, closed = false) {
  const count = points.length;
  const point = (index) => (closed ? points[(index + count) % count] : points[Math.min(count - 1, Math.max(0, index))]);
  let path = `M${at(points[0][0])} ${at(points[0][1])}`;
  for (let index = 0; index < (closed ? count : count - 1); index++) {
    const [before, from, to, after] = [point(index - 1), point(index), point(index + 1), point(index + 2)];
    path += `C${at(from[0] + (to[0] - before[0]) / 6)} ${at(from[1] + (to[1] - before[1]) / 6)} ${at(to[0] - (after[0] - from[0]) / 6)} ${at(to[1] - (after[1] - from[1]) / 6)} ${at(to[0])} ${at(to[1])}`;
  }
  return closed ? `${path}Z` : path;
}

/** Straight lines from corner to corner, as a hand draws them. */
export function sketched(corners, seed, { closed = false, by = 0.7, step = 14 } = {}) {
  const random = dice(seed);
  const points = [];
  const last = closed ? corners.length : corners.length - 1;
  for (let index = 0; index < last; index++) {
    const [from, to] = [corners[index], corners[(index + 1) % corners.length]];
    const parts = Math.max(1, Math.round(Math.hypot(to[0] - from[0], to[1] - from[1]) / step));
    for (let part = 0; part < parts; part++) {
      const share = part / parts;
      const off = part ? by : by / 2;
      points.push([from[0] + (to[0] - from[0]) * share + (random() - 0.5) * 2 * off, from[1] + (to[1] - from[1]) * share + (random() - 0.5) * 2 * off]);
    }
  }
  if (!closed) points.push(corners[corners.length - 1]);
  return `M${points.map(([x, y]) => `${at(x)} ${at(y)}`).join("L")}${closed ? "Z" : ""}`;
}

export const box = (x, y, width, height, seed, options = {}) =>
  sketched([[x, y], [x + width, y], [x + width, y + height], [x, y + height]], seed, { closed: true, ...options });

/** A circle that does not quite close on itself. */
export function ring(x, y, radius, seed, by = 0.05) {
  const random = dice(seed);
  const points = Array.from({ length: 9 }, (_, index) => {
    const turn = (index / 9) * 2 * Math.PI;
    const away = radius * (1 + (random() - 0.5) * 2 * by);
    return [x + Math.cos(turn) * away, y + Math.sin(turn) * away];
  });
  return through(points, true);
}

/** Pores that touch and do not overlap, largest first. */
export function pores(x, y, width, height, smallest, largest, seed, tries = 5200, gap = 1.5) {
  const random = dice(seed);
  const found = [];
  for (let index = 0; index < tries; index++) {
    const most = largest - (largest - smallest) * Math.min(1, (index / tries) * 1.25);
    const radius = smallest + (most - smallest) * random();
    const [cx, cy] = [x + radius + random() * (width - 2 * radius), y + radius + random() * (height - 2 * radius)];
    if (found.every((other) => Math.hypot(cx - other.x, cy - other.y) > radius + other.radius + gap)) found.push({ x: cx, y: cy, radius });
  }
  return found;
}

/** The ink that a path drags behind it: outline, core and beads of current. */
export function lead(path, kind = "force") {
  const parts = ["casing", "core", "beads"].map((part) => el("path", { d: path, class: `lead-${part}`, pathLength: 100 }));
  const group = el("g", { class: `lead ${kind}` }, ...parts);
  group.route = (next) => parts.forEach((part) => part.setAttribute("d", next));
  return group;
}
