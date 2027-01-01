// The bench: what the visitor holds in the hand, and what the lamp, the leads and the
// pencil do with what the simulated instrument reports. The app beside it is not
// touched from here; it is started, and it is told by the program like any window.
import { conversation } from "./agent.js";
import { el, lead, sketched, through } from "./draw.js";
import { foam, HAND_TRAVEL, instrument, notebook, plot, SCENES, SOCKETS } from "./scenes.js";
import { LINES, SAMPLES, spoken } from "./words.js";

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const still = matchMedia("(prefers-reduced-motion: reduce)");
const VISITOR = "visitor";
const FULL = 20;                // percent
const FOLLOWS = 8;              // percent per second: how fast the press goes after the hand
const TURN = 9.6;               // where the resistance is lowest

const NEEDS = 1000;             // pixels, for the app and the bench side by side
const live = "Suspending" in WebAssembly && innerWidth >= NEEDS;

// --- what stands there -------------------------------------------------------

const drawing = $("drawing");
const keithley = instrument();
const cable = el("g", { class: "plug", role: "button", tabindex: 0, "aria-label": "Cable between the app and the instrument: pull it out" });
const asked = el("path", { class: "cable asked" });
const drawn = el("path", { class: "cable", pathLength: 100, "stroke-dasharray": "0 100" });
const reach = el("path", { class: "reach", "stroke-width": 30 });
const plug = el("g");
plug.append(el("path", { class: "pin", d: "M-15 -4H-9M-15 4H-9" }), el("path", { class: "plug-body", d: "M-9 -9H6L13 -4V4L6 9H-9Z" }));
cable.append(asked, drawn, reach, plug);
const wires = {
  hi: lead("M0 0"), lo: lead("M0 0"),
  senseHi: lead("M0 0", "sense"), senseLo: lead("M0 0", "sense"),
};
const place = el("g");
const graph = plot();
const notes = notebook();
drawing.append(cable, place, ...Object.values(wires), keithley.group, graph.group, notes.group);

const state = {
  sample: "foam", scene: null, plugged: true, lamp: false, senses: false, running: false, ready: !live,
  hand: 0, strain: 0, deepest: 0, presses: 0, touched: false, pulledWhileOn: false, turnedDown: false, busy: false,
};

/** What can be put on the bench: the samples of the shelf, and the one for an agent. */
const choices = () => document.querySelectorAll("#shelf button, #ask");

function say(line) {
  if (line && $("caption").textContent !== line) $("caption").textContent = line;
}

function hangCable() {
  if (state.plugged) {
    const path = "M58 52C44 52 40 60 26 58S12 52 -1 52";
    for (const part of [asked, drawn, reach]) part.setAttribute("d", path);
    plug.setAttribute("transform", "translate(14 54) rotate(4)");
  } else {
    const path = "M58 52C40 54 34 78 38 104S30 132 26 139";
    for (const part of [asked, drawn, reach]) part.setAttribute("d", path);
    plug.setAttribute("transform", "translate(24 148) rotate(-68)");
  }
  cable.setAttribute("aria-pressed", String(!state.plugged));
}

function run(from, to, seed, sag = 0) {
  const middle = (from[1] + to[1]) / 2;
  return through([from, [from[0] + seed * 0.6, from[1] + (middle - from[1]) * 0.55], [(from[0] + to[0]) / 2 + seed * 2, middle + sag], [to[0] - seed * 0.4, to[1] - (to[1] - middle) * 0.45], to]);
}

function hangLeads() {
  const to = state.scene.leads(state.strain);
  const foams = state.sample === "foam";
  for (const [index, name] of Object.keys(wires).entries()) {
    const from = SOCKETS[name];
    const end = to[name];
    if (foams) {
      // Down the right side of the press, clear of the lever.
      const out = name.endsWith("Hi") || name === "hi" ? 331 : 339;
      wires[name].route(through([from, [out - 4, 128], [out, 166], [out - 6, Math.max(end[1] - 8, 206)], [end[0] + 44, end[1] + 4], end]));
    } else wires[name].route(run(from, end, [-3, 3, -5, 5][index]));
    wires[name].style.display = name.startsWith("sense") && !state.senses ? "none" : "";
  }
}

function show() {
  drawing.classList.toggle("on", state.lamp);
  const [main, small] = keithley.display;
  if (!state.lamp) {
    main.textContent = state.ready ? "output off" : "";
    small.textContent = "";
  }
  hangCable();
  hangLeads();
}

function clipIn(name) {
  state.sample = name;
  state.scene = name === "foam" ? foam() : SCENES[name]();
  Object.assign(state, { hand: 0, strain: 0, deepest: 0, presses: 0, senses: false });
  place.replaceChildren(state.scene.group);
  graph.group.style.display = name === "foam" ? "" : "none";
  const asking = "operator" in SAMPLES[name];
  document.querySelector("main").classList.toggle("asking", asking);
  drawing.setAttribute("viewBox", asking ? "0 0 344 262" : "0 0 344 486");      // the rest is for the sheet
  drawing.classList.toggle("away", name === "oxide");
  graph.clear();
  notes.clear();
  if (name === "foam") holdLever(state.scene.arm);
  const { about, link } = SAMPLES[name];
  $("about").replaceChildren(about);
  if (link) $("about").append(" ", Object.assign(document.createElement("a"), { textContent: link[0], href: link[1] }), ".");
  for (const button of choices()) button.setAttribute("aria-pressed", String(button.dataset.sample === name));
  drawing.classList.remove("lifted");
  show();
}

// --- the lever ----------------------------------------------------------------

let moving = 0;
let lastFrame = 0;
let listener = () => {};        // the program, or a recording of it

function push(hand, byVisitor = true) {
  state.hand = Math.min(FULL, Math.max(0, hand));
  if (byVisitor) state.touched = true;
  $("lever").value = state.hand;
  if (!moving) {
    lastFrame = performance.now();
    moving = requestAnimationFrame(follow);
  }
}

function follow(now) {
  const most = (FOLLOWS * (now - lastFrame)) / 1000;
  lastFrame = now;
  const before = state.strain;
  state.strain += Math.max(-most, Math.min(most, state.hand - state.strain));
  if (Math.abs(state.hand - state.strain) < 0.02) state.strain = state.hand;
  state.scene.show?.(state.strain);
  hangLeads();
  listener(state.strain);
  if (state.strain > state.deepest) state.deepest = state.strain;
  if (before > 0.5 && state.strain <= 0.5 && state.deepest > 2) state.presses++;
  $("lever").setAttribute("aria-valuetext", `${state.strain.toFixed(1)} percent compressed`);
  narrate();
  moving = state.strain === state.hand ? 0 : requestAnimationFrame(follow);
}

function holdLever(arm) {
  arm.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    arm.setPointerCapture(event.pointerId);
    drawing.classList.add("held");
    const scale = drawing.getScreenCTM()?.a || 1;
    const from = event.clientY - (state.hand / FULL) * HAND_TRAVEL * scale;
    const move = (next) => push(((next.clientY - from) / (HAND_TRAVEL * scale)) * FULL);
    const release = () => {
      arm.removeEventListener("pointermove", move);
      drawing.classList.remove("held");
      push(0);              // a press has a spring
    };
    arm.addEventListener("pointermove", move);
    arm.addEventListener("lostpointercapture", release, { once: true });
  });
}
$("lever").addEventListener("input", (event) => push(Number(event.target.value)));

function narrate() {
  if (state.sample !== "foam" || !state.plugged || state.pulledWhileOn || !state.running) return;
  if (state.strain > TURN + 1.6) say(LINES.rising);
  else if (state.strain > 1.5 && state.hand >= state.strain) say(LINES.falling);
  else if (state.strain < 0.5 && state.deepest > TURN + 1.6 && live) say(LINES.pull);
}

/** If nobody touches it, the press goes down once by itself. */
async function demonstrate() {
  await wait(7000);
  if (state.touched || still.matches || state.sample !== "foam" || !state.running || !state.plugged) return;
  push(15, false);
  await wait(3200);
  if (!state.touched) push(0, false);
}

// --- readings -----------------------------------------------------------------

const PREFIX = { "-9": "n", "-6": "µ", "-3": "m", 0: "", 3: "k", 6: "M" };
export function engineering(value, unit) {
  if (!Number.isFinite(value) || Math.abs(value) > 1e30) return "overflow";
  if (value === 0) return `0.0000 ${unit}`;
  const power = Math.max(-9, Math.min(6, Math.floor(Math.log10(Math.abs(value)) / 3) * 3));
  const scaled = value / 10 ** power;
  return `${scaled.toFixed(Math.max(0, 4 - Math.floor(Math.log10(Math.abs(scaled)))))} ${PREFIX[power]}${unit}`;
}

function read({ volts, amps, ohms, strain, presses }) {
  const [main, small] = keithley.display;
  main.textContent = engineering(volts, "V");
  small.textContent = engineering(amps, "A");
  if (strain !== undefined && ohms !== undefined) graph.mark(strain, ohms, presses);
}

// --- a recording, where the app has no room ------------------------------------

async function playRecording() {
  document.documentElement.classList.add("recorded");
  $("what").textContent = "and a foam to press. The foam is a model; the readings were taken by the program and recorded.";
  const recording = await (await fetch("./recorded.json")).json();
  $("window").innerHTML = "";
  const picture = Object.assign(new Image(), { src: `./app-${document.documentElement.dataset.theme}.webp`, alt: "The ResistaMet window during a resistance run on the foam", width: 1200, height: 750 });
  const note = document.createElement("p");
  note.textContent = innerWidth < NEEDS
    ? "The app needs a window 1000 pixels wide. Open this page on a computer and it runs here."
    : "This browser cannot run the app here. Chrome, Edge, Firefox and Safari 27 can.";
  $("window").append(picture, note);
  Object.assign(state, { lamp: true, running: true });
  clipIn("foam");
  say("Push the lever down. These readings were taken by the program before; your press picks them.");
  let before = 0;
  let taken = 0;
  listener = (strain) => {
    const branch = strain >= before ? recording.down : recording.up;
    before = strain;
    if (performance.now() - taken < 70) return;
    taken = performance.now();
    const nearest = branch.reduce((best, each) => (Math.abs(each[0] - strain) < Math.abs(best[0] - strain) ? each : best));
    read({ volts: nearest[1] * 1e-3, amps: 1e-3, ohms: nearest[1], strain: nearest[0], presses: state.presses });
  };
  listener(0);
}

// --- the program ----------------------------------------------------------------

function runProgram() {
  const backend = new Worker("./worker.js", { type: "module" });
  window.resistametBackend = backend;       // the app's page finds it here
  let asking = 0;
  const answers = new Map();
  const tape = [];

  const ask = (method, path, body) => new Promise((resolve, reject) => {
    const request = `bench-${++asking}`;
    answers.set(request, ({ status, body: reply }) => {
      const text = new TextDecoder().decode(reply);
      const value = text ? JSON.parse(text) : null;
      if (status < 400) resolve(value);
      else reject(new Error(`${method} ${path}: ${status} ${text.slice(0, 300)}`));
    });
    backend.postMessage({ request, method, path, headers: { Authorization: "Bearer in-this-tab", "Content-Type": "application/json" }, body: body === undefined ? null : new TextEncoder().encode(JSON.stringify(body)) });
  });
  const hand = (bench, value) => backend.postMessage({ bench, value });
  /** One call of an AI agent: what the tool answers, or why it refuses. */
  const use = (tool, given) => new Promise((resolve) => {
    const agent = `agent-${++asking}`;
    answers.set(agent, ({ body }) => resolve(JSON.parse(new TextDecoder().decode(body))));
    backend.postMessage({ agent, tool, given });
  });

  // --- the app's window

  let frame = null;
  const fit = () => {
    if (!frame) return;
    const { width, height } = $("window").getBoundingClientRect();
    const scale = Math.min(1, width / 1024, height / 640);
    frame.style.width = `${width / scale}px`;
    frame.style.height = `${height / scale}px`;
    frame.style.transform = scale < 1 ? `scale(${scale})` : "";
  };
  addEventListener("resize", fit);

  /** Opens the app where this sample is measured. What the app keeps between two
   *  launches is set first, so that it does not ask a visitor who is measuring. */
  async function openApp(name) {
    const { view, operator = VISITOR } = SAMPLES[name];
    frame?.remove();
    localStorage.removeItem("resistamet.overrides.v3");
    localStorage.setItem("resistamet.ui", JSON.stringify({ view, lastUsername: operator, theme: document.documentElement.dataset.theme }));
    localStorage.setItem("resistamet.dataFolderDismissed", "true");
    sessionStorage.setItem("resistamet.launch", JSON.stringify({ username: operator, sample: operator === VISITOR ? SAMPLES[name].name : "", measured: {}, started: null, logOpen: false }));
    frame = document.createElement("iframe");
    frame.title = "ResistaMet";
    frame.allow = "clipboard-write";
    frame.src = "./app/index.html";
    const loaded = new Promise((done) => frame.addEventListener("load", done, { once: true }));
    $("window").append(frame);
    fit();
    await loaded;
    await wait(120);
    $("window").classList.add("filled");
    $("intro")?.remove();
    frame.classList.add("shown");
  }

  const idle = async () => {
    while ((await ask("GET", "/session")).state !== "idle") await wait(60);
  };

  async function change(name, again = false) {
    if (state.busy || (name === state.sample && !again)) return;
    state.busy = true;
    for (const button of choices()) button.disabled = true;
    try {
      if (!state.plugged) turnPlug(true);
      if ((await ask("GET", "/session")).state !== "idle") {
        say(LINES.busy);
        await ask("POST", "/session/stop");
        await idle();
      }
      await prepare(name);
    } finally {
      state.busy = false;
      for (const button of choices()) button.disabled = false;
    }
  }

  async function prepare(name) {
    const { settings, start, view, operator } = SAMPLES[name];
    spots = 0;
    leave();
    clipIn(name);
    Object.assign(state, { pulledWhileOn: false, touched: false, turnedDown: false });
    hand("sample", name);
    if (operator) return await prepareToAsk(name);
    await ask("PATCH", `/profiles/${VISITOR}`, { measurement: { sampling_rate: 10, nplc: 1, filter_enabled: false, ...settings } });
    if (name === "foam") {
      await ask("POST", "/session/start", { mode: view, username: VISITOR, sample_name: SAMPLES.foam.name });
      say(start);
      demonstrate();
    } else say(start);
    await openApp(name);
  }

  // --- an agent, whom the visitor asks

  let leave = () => {};
  let taken = 0;                // readings of the run that is on

  async function prepareToAsk(name) {
    const { operator, start } = SAMPLES[name];
    const recorded = fetch("./conversations.json").then((reply) => reply.json());
    const talk = async () => {
      await ready;
      if (state.sample !== name) return;
      leave = conversation($("sheet"), { recorded: await recorded, name, use, say, readings: () => taken, next: (to) => change(to, true) });
    };
    const open = async () => {
      // They measure with the settings a new operator has, as in the recording.
      const { users } = await ask("GET", "/users");
      if (!users.includes(operator)) await ask("POST", "/users", { username: operator });
      await openApp(name);
    };
    const ready = open();
    // The probe can be taken as soon as the page says so; the app may still be opening.
    const placed = state.scene.probe ? new Promise((down) => putDown(state.scene, down)) : Promise.resolve();
    say(start ?? "");
    placed.then(talk);
    await ready;
  }

  /** The visitor takes the probe and puts it on the film. It stays there. */
  function putDown({ probe, lower, down }, then) {
    let from = null;
    let at = 0;
    const move = (to) => {
      at = Math.max(0, Math.min(down, to));
      lower(at);
      hangLeads();
    };
    const landed = () => {
      probe.removeEventListener("pointerdown", take);
      probe.removeEventListener("keydown", key);
      probe.classList.add("landed");
      drawing.classList.remove("held");
      then();
    };
    /** Let go in the air, or pressed with a key: it goes the rest of the way by itself. */
    const fall = async () => {
      if (still.matches) move(down);
      for (let speed = 1; at < down; speed += 1.1) {
        move(at + speed);
        await wait(16);
      }
      landed();
    };
    const take = (event) => {
      event.preventDefault();
      probe.setPointerCapture(event.pointerId);
      drawing.classList.add("held");
      from = event.clientY - at * (drawing.getScreenCTM()?.a || 1);
      probe.addEventListener("pointermove", pull);
      probe.addEventListener("lostpointercapture", () => { probe.removeEventListener("pointermove", pull); fall(); }, { once: true });
    };
    const pull = (event) => move((event.clientY - from) / (drawing.getScreenCTM()?.a || 1));
    const key = (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      fall();
    };
    probe.addEventListener("pointerdown", take);
    probe.addEventListener("keydown", key);
  }

  // --- the hand

  function turnPlug(plugged) {
    if (plugged === state.plugged) return;
    state.plugged = plugged;
    if (!plugged) {
      state.pulledWhileOn = state.lamp;
      if (state.lamp) say(LINES.pulled);
    } else if (state.pulledWhileOn) say(state.running ? "" : LINES.back);
    hand("cable", plugged);
    show();
  }
  let pulledFrom = null;
  cable.addEventListener("pointerdown", (event) => { pulledFrom = [event.clientX, event.clientY]; cable.setPointerCapture(event.pointerId); });
  cable.addEventListener("pointermove", (event) => {
    if (!pulledFrom || Math.hypot(event.clientX - pulledFrom[0], event.clientY - pulledFrom[1]) < 16) return;
    pulledFrom = null;
    turnPlug(!state.plugged);
  });
  cable.addEventListener("pointerup", () => { if (pulledFrom) turnPlug(!state.plugged); pulledFrom = null; });
  const pressKey = () => { hand("output_key"); if (state.running) say(LINES.key); };
  keithley.key.addEventListener("click", pressKey);
  for (const [part, action] of [[cable, () => turnPlug(!state.plugged)], [keithley.key, pressKey]])
    part.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      action();
    });
  let told = 0;
  listener = (strain) => {
    if (performance.now() - told < 25 && strain !== state.hand) return;
    told = performance.now();
    hand("press", strain);
  };

  // --- the tape

  $("listen").addEventListener("click", () => {
    const listening = $("tape").hidden;
    $("tape").hidden = !listening;
    $("listen").textContent = listening ? "back to the bench" : "listen in on the cable";
    if (listening) $("tape").replaceChildren(...tape.map(line));
    $("tape").scrollTop = $("tape").scrollHeight;
  });
  function line({ sent, answer, heard }) {
    const item = document.createElement("li");
    const words = document.createElement("i");
    words.textContent = heard ? spoken(sent) : "nobody hears it";
    item.append(sent, words);
    if (!heard) item.className = "lost";
    if (answer !== null) item.append(Object.assign(document.createElement("b"), { textContent: answer }));
    return item;
  }
  function overhear(message) {
    tape.push(message);
    if (tape.length > 400) tape.shift();
    if (message.sent.startsWith(":SYST:RSEN ")) {
      state.senses = / (ON|1)$/.test(message.sent);
      hangLeads();
    }
    if ($("tape").hidden) return;
    const { scrollTop, scrollHeight, clientHeight } = $("tape");
    const following = scrollHeight - scrollTop - clientHeight < 40;
    $("tape").append(line(message));
    if ($("tape").children.length > 400) $("tape").firstChild.remove();
    if (following) $("tape").scrollTop = $("tape").scrollHeight;
  }

  // --- what the bench reports

  function heard(message) {
    if ("lamp" in message) {
      const went = state.lamp && !message.lamp;
      state.lamp = message.lamp;
      if (went && state.pulledWhileOn && state.plugged) {
        state.pulledWhileOn = false;
        say(LINES.confirmed);
      }
      show();
    } else if ("sent" in message) overhear(message);
    else if (message.sample !== state.sample) return;
    else if ("values" in message) {
      const { voltage, current, resistance } = message.values;
      taken++;
      read({ volts: voltage, amps: current, ohms: resistance, strain: message.of.strain, presses: message.of.presses });
    } else happened(message);
  }

  let statistics = null;
  let spots = 0;

  function happened({ event, of, payload }) {
    const { after } = SAMPLES[state.sample];
    if (event === "run_started") {
      state.running = true;
      statistics = null;
      taken = 0;
      drawing.classList.remove("lifted");
    }
    if (event === "run_started" || event === "prompt") {
      state.scene.show?.(state.sample === "foam" ? state.strain : of);
      hangLeads();
    }
    if (event === "statistics") statistics = payload;
    if (event === "spot_complete" && Number.isFinite(payload.stats.rs?.mean)) {
      state.scene.mark?.(of, String(Math.round(payload.stats.rs.mean)));
      drawing.classList.toggle("lifted", state.sample === "film");      // so that the numbers can be read
      spots++;
      say(after?.[Math.min(spots, after.length) - 1]);
    }
    if (event === "sweep_result" && payload.forward) {
      notes.write(payload.forward.curved ? "sweep, curved" : "sweep, straight", engineering(payload.forward.r, "Ω"));
      if (state.sample === "contact") say(after);
    }
    if (event === "vdp_result" && payload.valid) {
      notes.write("sheet resistance", `${Math.round(payload.sheet_resistance)} Ω per square`);
      if (payload.rho_avg > 0) notes.write("conductivity", `${Math.round(1 / payload.rho_avg)} S/cm`);
      if (state.sample === "square") say(after);
    }
    if (event === "run_ended") {
      state.running = false;
      if (state.pulledWhileOn) {
        if (state.plugged) say(LINES.back);
      } else if (payload.ok && !state.busy) {
        if (state.sample === "foam") say(LINES.stopped);
        else if (statistics?.r) {
          notes.write(state.senses ? "four wires" : "two wires", `${statistics.r.mean.toFixed(3)} Ω`);
          if (state.sample === "resistor") say(after[state.senses ? 1 : 0]);
        }
      }
    }
  }

  // --- the beginning

  let total = 0;
  fetch("./python/size.json").then((reply) => reply.json()).then((size) => { total = size.bytes; });

  backend.addEventListener("message", async ({ data }) => {
    if (data.request !== undefined) {
      answers.get(data.request)?.(data);
      answers.delete(data.request);
    } else if (data.bench) heard(data.bench);
    else if (data.received !== undefined && total) drawn.setAttribute("stroke-dasharray", `${Math.min(94, (data.received / total) * 94)} 100`);
    else if (data.file) {
      const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([data.body])), download: data.file });
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
    } else if (data.step === "failed") {
      console.error(data.why);
      say(LINES.failed);
      playRecording();
    } else if (data.step === "ready") {
      try {
        drawn.setAttribute("stroke-dasharray", "none");
        state.ready = true;
        await ask("POST", "/users", { username: VISITOR });
        localStorage.removeItem("resistamet.cables");
        for (const key of ["resistamet.runs", "resistamet.failureSeen", "resistamet.warningsSeen"]) sessionStorage.removeItem(key);
        await prepare("foam");
        for (const button of choices()) button.disabled = false;
      } catch (error) {
        console.error(error);
        say(LINES.failed);
      }
    }
  });

  for (const button of choices()) button.addEventListener("click", () => change(button.dataset.sample));
  say(LINES.loading);
}

// --- the shelf --------------------------------------------------------------------

const CROP = { foam: "26 192 180 100", resistor: "24 200 284 100", film: "52 166 240 240", square: "64 176 210 210", contact: "36 212 264 90" };
for (const [name, { name: title, shelf = true }] of Object.entries(SAMPLES)) {
  if (!shelf) continue;
  const button = Object.assign(document.createElement("button"), { type: "button", disabled: true });
  button.dataset.sample = name;
  const small = el("svg", { viewBox: CROP[name], "aria-hidden": "true" });
  const scene = SCENES[name]();
  small.append(name === "foam" ? scene.group.querySelector(".block") : scene.group);
  button.append(small, Object.assign(document.createElement("span"), { textContent: title }));
  $("shelf").append(button);
}

clipIn("foam");
if (live) runProgram();
else playRecording();
