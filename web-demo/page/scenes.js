// What stands on the bench: the instrument, and one drawing for each sample. A scene
// draws itself into a group and says where the leads go. Units are pixels of a drawing
// 344 wide; the bench is 1:1 with the app beside it.
import { box, dice, el, pores, ring, sketched, through } from "./draw.js";

/** Where the four sockets of the instrument are: force and sense, high and low. */
export const SOCKETS = { senseHi: [214, 88], hi: [244, 88], senseLo: [284, 88], lo: [314, 88] };

export function instrument() {
  const group = el("g", { class: "instrument" });
  group.append(
    el("path", { class: "body", d: box(58, 8, 278, 92, 11) }),
    el("path", { class: "line faint", d: sketched([[200, 14], [200, 95]], 12) }),
    el("rect", { class: "glass", x: 70, y: 20, width: 120, height: 44, rx: 2 }),
    el("text", { class: "display", x: 79, y: 40 }, "off"),
    el("text", { class: "display small", x: 79, y: 56 }, ""),
    el("text", { class: "print", x: 70, y: 86 }, "2420, simulated"),
  );
  for (const [name, [x, y]] of Object.entries(SOCKETS)) {
    const y0 = y - 11;
    group.append(el("circle", { class: `socket ${name}`, cx: x, cy: y0, r: 5.5 }), el("circle", { class: "hole", cx: x, cy: y0, r: 2 }));
  }
  group.append(
    el("text", { class: "print", x: 229, y: 66, "text-anchor": "middle" }, "HI"),
    el("text", { class: "print", x: 299, y: 66, "text-anchor": "middle" }, "LO"),
  );
  const key = el("g", { class: "output-key", role: "button", tabindex: 0, "aria-label": "OUTPUT key of the instrument" });
  const rays = Array.from({ length: 7 }, (_, index) => {
    const turn = Math.PI * (0.08 + index * 0.14) + Math.PI;
    const from = [306 + Math.cos(turn) * 11, 32 + Math.sin(turn) * 11];
    const to = [306 + Math.cos(turn) * 17, 32 + Math.sin(turn) * 17];
    return el("path", { class: "ray", d: sketched([from, to], 40 + index, { by: 0.4, step: 4 }) });
  });
  key.append(
    el("rect", { class: "reach", x: 212, y: 14, width: 114, height: 38 }),
    el("path", { class: "key", d: box(216, 21, 66, 22, 14, { by: 0.5 }) }),
    el("text", { class: "print key-name", x: 249, y: 36, "text-anchor": "middle" }, "OUTPUT"),
    el("circle", { class: "lamp", cx: 306, cy: 32, r: 6.5 }),
    ...rays,
  );
  group.append(key);
  return { group, key, display: group.querySelectorAll(".display") };
}

// --- the foam, in a small press ---------------------------------------------

const PRESS = { pivot: [74, 150], plate: 116, hand: 316, top: 200, foam: 84, left: 34, right: 198 };
/** Full strain is 20 % of 84 px at the plate. The hand is further from the pivot, and
 *  moves that much further. */
const LEVER = (PRESS.hand - PRESS.pivot[0]) / (PRESS.plate - PRESS.pivot[0]);
export const HAND_TRAVEL = 0.2 * PRESS.foam * LEVER;

export function foam() {
  const group = el("g", { class: "scene foam" });
  const { pivot, plate, hand, top, foam: high, left, right } = PRESS;
  const base = top + high;
  const wide = right - left;

  // The foam squashes about its base; it is drawn at rest and scaled.
  const block = el("g", { class: "block" });
  block.append(el("path", { class: "matrix", d: box(left, top, wide, high, 21, { by: 1.2 }) }));
  const random = dice(5);
  for (const pore of pores(left + 3, top + 3, wide - 6, high - 6, 3.4, 15, 8)) {
    block.append(el("path", { class: "pore", d: ring(pore.x, pore.y, pore.radius, Math.round(pore.x * 31 + pore.y)) }));
    // Graphene on the wall of the pore, in short platelets.
    const sheets = Math.max(3, Math.round(pore.radius * 0.75));
    const first = random() * 6.28;
    for (let index = 0; index < sheets; index++) {
      const turn = first + (index / sheets) * 6.28;
      const half = 0.36 * (6.28 / sheets);
      const spot = (angle) => [pore.x + Math.cos(angle) * pore.radius, pore.y + Math.sin(angle) * pore.radius];
      block.append(el("path", { class: "sheet", d: through([spot(turn - half), spot(turn), spot(turn + half)]) }));
    }
  }

  const upper = el("g", { class: "upper" });
  upper.append(
    el("path", { class: "copper", d: box(left - 8, top - 6, wide + 16, 5, 22, { by: 0.4 }) }),
    el("path", { class: "steel", d: box(left - 4, top - 17, wide + 8, 10, 23) }),
    el("path", { class: "line", d: sketched([[plate, top - 17], [plate, pivot[1] + 2]], 24) }),
  );
  const arm = el("g", { class: "arm", tabindex: -1 });
  arm.append(
    el("path", { class: "reach", d: `M${pivot[0]} ${pivot[1]}L${hand + 14} ${pivot[1]}` }),
    el("path", { class: "steel", d: sketched([[pivot[0] - 12, pivot[1] - 5], [hand - 34, pivot[1] - 3.5], [hand - 34, pivot[1] + 3.5], [pivot[0] - 12, pivot[1] + 5]], 25, { closed: true }) }),
    el("path", { class: "grip", d: box(hand - 36, pivot[1] - 7, 50, 14, 26, { by: 0.9 }) }),
    el("path", { class: "line", d: ring(pivot[0], pivot[1], 3.4, 27) }),
  );
  group.append(
    el("path", { class: "line faint", d: sketched([[pivot[0] - 52, base + 21], [pivot[0] - 52, pivot[1] + 14], [pivot[0], pivot[1] + 14], [pivot[0], pivot[1] + 4]], 28) }),
    el("path", { class: "steel", d: box(left - 14, base + 7, wide + 28, 11, 29) }),
    el("path", { class: "copper", d: box(left - 8, base + 1, wide + 16, 5, 30, { by: 0.4 }) }),
    block, upper, arm,
  );

  const show = (strain) => {
    const down = (strain / 100) * high;
    block.setAttribute("transform", `translate(${(left + right) / 2} ${base}) scale(${1 + strain * 0.0016} ${1 - strain / 100}) translate(${-(left + right) / 2} ${-base})`);
    upper.setAttribute("transform", `translate(0 ${down})`);
    const turn = (Math.atan2(down, plate - pivot[0]) * 180) / Math.PI;
    arm.setAttribute("transform", `rotate(${turn} ${pivot[0]} ${pivot[1]})`);
    return down;
  };
  show(0);
  return {
    group, arm, show,
    leads: (strain = 0) => {
      const y = top - 3.5 + (strain / 100) * high;
      return { hi: [right + 7, y], lo: [right + 7, base + 3.5], senseHi: [right + 7, y], senseLo: [right + 7, base + 3.5] };
    },
  };
}

// --- a resistor ---------------------------------------------------------------

export function resistor() {
  const group = el("g", { class: "scene resistor" });
  const [y, left, right] = [250, 76, 252];
  const body = through([[left, y], [left + 6, y - 24], [left + 26, y - 27], [left + 46, y - 20], [right - 46, y - 20], [right - 26, y - 27], [right - 6, y - 24], [right, y],
    [right - 6, y + 24], [right - 26, y + 27], [right - 46, y + 20], [left + 46, y + 20], [left + 26, y + 27], [left + 6, y + 24]], true);
  group.append(
    el("path", { class: "wire", d: sketched([[30, y], [left, y]], 51) }),
    el("path", { class: "wire", d: sketched([[right, y], [300, y]], 52) }),
    el("path", { class: "clay", d: body }),
  );
  // 10 ohm, 1 %: brown, black, black, gold, brown.
  for (const [x, colour, tall] of [[left + 20, "brown", 26], [left + 56, "black", 20], [left + 80, "black", 20], [left + 104, "gold", 20], [right - 21, "brown", 26]])
    group.append(el("path", { class: `band ${colour}`, d: box(x - 4.5, y - tall, 9, 2 * tall, x, { by: 0.6 }) }));
  return { group, leads: () => ({ hi: [38, y], lo: [292, y], senseHi: [62, y], senseLo: [267, y] }) };
}

// --- a film under four points -------------------------------------------------

const FILM = { left: 62, top: 176, side: 220, mm: 25 };

export function film() {
  const group = el("g", { class: "scene film" });
  const { left, top, side, mm } = FILM;
  const scale = side / mm;
  const place = (x, y) => [left + side / 2 + x * scale, top + side / 2 - y * scale];
  const marks = el("g", { class: "spots" });
  const probe = el("g", { class: "probe" });
  group.append(
    el("path", { class: "coat", d: box(left, top, side, side, 61, { by: 1 }) }),
    // Strokes of the brush: the film is not the same everywhere, and does not show where.
    ...Array.from({ length: 9 }, (_, index) => el("path", { class: "line faint", d: sketched([[left + 14, top + 22 + index * 22], [left + side - 14, top + 16 + index * 22]], 62 + index, { by: 2.4, step: 30 }) })),
    marks, probe,
  );
  const show = ({ x = 0, y = 0, angle = 0, spacing = 1 } = {}) => {
    const [cx, cy] = place(x, y);
    const turn = (angle * Math.PI) / 180;
    probe.replaceChildren(...[-1.5, -0.5, 0.5, 1.5].map((step) =>
      el("circle", { class: "tip", cx: cx + Math.cos(turn) * step * spacing * scale, cy: cy - Math.sin(turn) * step * spacing * scale, r: 2.6 })));
    return [cx, cy];
  };
  let at = show();
  return {
    group,
    show: (where) => { at = show(where); },
    mark: (where, text) => {
      const [x, y] = place(where.x, where.y);
      const beside = x > left + side * 0.7 ? -1 : 1;
      marks.append(el("path", { class: "pencil", d: ring(x, y, 4, Math.round(x + y)) }),
        el("text", { class: "note", x: x + beside * 9, y: y - 8, "text-anchor": beside < 0 ? "end" : "start" }, text));
    },
    clear: () => marks.replaceChildren(),
    leads: () => ({ hi: [at[0] - 13, at[1] - 3], lo: [at[0] + 13, at[1] - 3], senseHi: [at[0] - 4.4, at[1] - 3], senseLo: [at[0] + 4.4, at[1] - 3] }),
  };
}

// --- a square with a contact at each corner -----------------------------------

export function square() {
  const group = el("g", { class: "scene square" });
  const [left, top, side] = [74, 186, 190];
  // Counter-clockwise from the top left, as the app draws them.
  const corners = { 1: [left, top], 2: [left, top + side], 3: [left + side, top + side], 4: [left + side, top] };
  group.append(el("path", { class: "coat", d: box(left, top, side, side, 71, { by: 1 }) }));
  for (const [number, [x, y]] of Object.entries(corners)) {
    const inward = [x === left ? 1 : -1, y === top ? 1 : -1];
    group.append(el("path", { class: "copper", d: ring(x + inward[0] * 7, y + inward[1] * 7, 8, 72 + Number(number)) }),
      el("text", { class: "note", x: x + inward[0] * 25, y: y + inward[1] * 25 + 5, "text-anchor": "middle" }, number));
  }
  const at = (number) => [corners[number][0] + (corners[number][0] === left ? 7 : -7), corners[number][1] + (corners[number][1] === top ? 7 : -7)];
  // As the app asks for them: current in, current out, voltage high, voltage low.
  const WIRINGS = [[2, 1, 3, 4], [3, 2, 4, 1], [4, 3, 1, 2], [1, 4, 2, 3]];
  let wiring = 0;
  return {
    group,
    show: ({ wiring: next = 0 } = {}) => { wiring = next; },
    leads: () => {
      const [hi, lo, senseHi, senseLo] = WIRINGS[wiring].map(at);
      return { hi, lo, senseHi, senseLo };
    },
  };
}

// --- a strip with one bad clip --------------------------------------------------

export function contact() {
  const group = el("g", { class: "scene contact" });
  const [left, top, wide, high] = [50, 236, 236, 50];
  const random = dice(9);
  const rust = Array.from({ length: 26 }, () => {
    const [x, y] = [left + wide - 40 + random() * 36, top - 3 + random() * 9];
    return el("path", { class: "rust", d: ring(x, y, 1.2 + random() * 2.6, Math.round(x * y), 0.25) });
  });
  group.append(
    el("path", { class: "coat", d: box(left, top, wide, high, 81, { by: 1 }) }),
    el("path", { class: "copper", d: box(left + 4, top - 5, 36, 9, 82, { by: 0.6 }) }),
    el("path", { class: "copper dull", d: box(left + wide - 40, top - 5, 36, 9, 83, { by: 0.6 }) }),
    ...rust,
    el("text", { class: "note", x: left + 22, y: top + 72, "text-anchor": "middle" }, "clean"),
    el("text", { class: "note", x: left + wide - 22, y: top + 72, "text-anchor": "middle" }, "tarnished"),
  );
  return { group, leads: () => ({ hi: [left + 14, top - 5], lo: [left + wide - 14, top - 5], senseHi: [left + 30, top - 5], senseLo: [left + wide - 30, top - 5] }) };
}

// --- a small piece of film, and a probe that is put down on it ------------------

const PROBE = { up: 0, down: 46, middle: 172, tips: [-36, -12, 12, 36] };

export function chip() {
  const group = el("g", { class: "scene chip" });
  const { middle, tips, down } = PROBE;
  const top = 232;
  group.append(
    el("path", { class: "coat", d: box(middle - 88, top, 176, 12, 121, { by: 0.6 }) }),
    el("path", { class: "ito", d: sketched([[middle - 87, top - 2], [middle + 87, top - 2]], 122, { by: 0.3 }) }),
    el("path", { class: "steel", d: box(middle - 122, top + 13, 244, 9, 123, { by: 0.5 }) }),
    el("text", { class: "note", x: middle + 96, y: top + 6 }, "ITO"),
  );
  const probe = el("g", { class: "head", role: "button", tabindex: 0, "aria-label": "Probe with four tips: put it down on the film" });
  probe.append(
    el("rect", { class: "reach", x: middle - 74, y: 128, width: 148, height: 62 }),
    ...tips.map((x, index) => el("path", { class: "needle", d: sketched([[middle + x, 172], [middle + x, 184]], 124 + index, { by: 0.2 }) })),
    el("path", { class: "steel", d: box(middle - 52, 146, 104, 27, 130, { by: 0.8 }) }),
    el("path", { class: "grip", d: box(middle - 22, 134, 44, 12, 131, { by: 0.6 }) }),
  );
  const arrow = el("path", { class: "pencil hint", d: "M286 146V190M278 181L286 191L294 181" });
  group.append(probe, arrow);
  let at = 0;
  const lower = (to) => {
    at = Math.max(0, Math.min(down, to));
    probe.setAttribute("transform", `translate(0 ${at})`);
    arrow.style.display = at > 4 ? "none" : "";
  };
  lower(0);
  return {
    group, probe, lower, down,
    leads: () => {
      const [hi, senseHi, senseLo, lo] = tips.map((x) => [middle + x, 147 + at]);
      return { hi, lo, senseHi, senseLo };
    },
  };
}

// --- a capacitor in a lab where nobody is ------------------------------------------

export function oxide() {
  const group = el("g", { class: "scene oxide" });
  const [left, top] = [84, 176];
  group.append(
    el("path", { class: "copper", d: box(left + 50, top, 76, 9, 141, { by: 0.5 }) }),
    el("path", { class: "coat", d: box(left, top + 10, 176, 7, 142, { by: 0.4 }) }),
    el("path", { class: "copper dull", d: box(left, top + 18, 176, 11, 143, { by: 0.6 }) }),
    el("text", { class: "note", x: left + 88, y: top + 50, "text-anchor": "middle" }, "in the lab, nobody there"),
  );
  return { group, leads: () => ({ hi: [left + 88, top], lo: [left + 164, top + 20], senseHi: [left + 70, top], senseLo: [left + 150, top + 20] }) };
}

export const SCENES = { foam, resistor, film, square, contact, chip, oxide };

// --- what is written under a sample: the results, as the program gave them ----------

export function notebook() {
  const group = el("g", { class: "notebook" });
  const lines = [];
  return {
    group,
    clear: () => { lines.length = 0; group.replaceChildren(); },
    write(what, value) {
      lines.push([what, value]);
      if (lines.length > 3) lines.shift();
      group.replaceChildren(...lines.flatMap(([name, result], index) => {
        const y = 412 + index * 27;
        return [el("text", { class: "written faint", x: 52, y }, name), el("text", { class: "written", x: 290, y, "text-anchor": "end" }, result),
          el("path", { class: "line faint", d: sketched([[48, y + 7], [292, y + 7]], 100 + index) })];
      }));
    },
  };
}

// --- the pencil plot: resistance against strain, one mark for each reading --------

export function plot() {
  const [left, bottom, wide, high] = [44, 462, 284, 118];
  const [lowest, highest] = [8, 16];
  const x = (strain) => left + (strain / 20) * wide;
  const y = (ohms) => bottom - ((ohms - lowest) / (highest - lowest)) * high;
  const group = el("g", { class: "plot" });
  const marks = el("g", { class: "marks" });
  group.append(el("path", { class: "line", d: sketched([[left, bottom - high - 8], [left, bottom], [left + wide + 4, bottom]], 91) }));
  for (const ohms of [8, 12, 16]) group.append(el("text", { class: "print", x: left - 6, y: y(ohms) + 4, "text-anchor": "end" }, String(ohms)));
  for (const strain of [0, 10, 20]) group.append(el("text", { class: "print", x: x(strain), y: bottom + 15, "text-anchor": strain ? "middle" : "start" }, `${strain} %`));
  group.append(
    el("text", { class: "print", x: left + 6, y: bottom - high - 2 }, "Ω"),
    el("text", { class: "print", x: x(5), y: bottom + 15, "text-anchor": "middle" }, "pressed"),
    marks,
  );
  const drawn = [];
  let last = null;
  return {
    group,
    clear: () => { marks.replaceChildren(); drawn.length = 0; last = null; },
    /** `press` counts the presses before this one; older ones fade. */
    mark(strain, ohms, press) {
      if (!Number.isFinite(ohms)) return;
      // At rest nothing new is learned, and the marks would run into a blot.
      if (last && Math.abs(last.strain - strain) < 0.15 && Math.abs(last.ohms - ohms) < 0.6) return;
      last = { strain, ohms };
      const random = dice(drawn.length + 1);
      const [cx, cy] = [x(strain), Math.max(bottom - high - 6, Math.min(bottom - 2, y(ohms)))];
      const slant = 2.2 + random() * 1.2;
      const mark = el("path", { class: "pencil", d: `M${(cx - slant).toFixed(1)} ${(cy - slant + random()).toFixed(1)}L${(cx + slant).toFixed(1)} ${(cy + slant - random()).toFixed(1)}M${(cx - slant).toFixed(1)} ${(cy + slant).toFixed(1)}L${(cx + slant).toFixed(1)} ${(cy - slant).toFixed(1)}` });
      marks.append(mark);
      drawn.push({ mark, press });
      for (const old of drawn) old.mark.style.opacity = Math.max(0.16, 1 - 0.3 * (press - old.press));
      while (drawn.length > 500) drawn.shift().mark.remove();
    },
  };
}
