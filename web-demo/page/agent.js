// A conversation with an AI agent in which the visitor does the talking. The question and
// the agent's words were recorded; the visitor's keys write the question, and the agent's
// calls are made again, now, on what lies on the bench.
import { AGENT, STEPS } from "./words.js";

const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const still = matchMedia("(prefers-reduced-motion: reduce)");
const make = (tag, className, text) => Object.assign(document.createElement(tag), { className: className ?? "" }, text === undefined ? {} : { textContent: text });

const IDLE = 3500;              // ms without a key before it goes on writing by itself
const LEAST = 620;              // ms that a step of the agent is shown for

/** The little of Markdown that an answer has: paragraphs, lists, tables, bold and code. */
export function written(markdown) {
  const inline = (text) => text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean).map((part) =>
    part.startsWith("**") ? make("b", "", part.slice(2, -2)) : part.startsWith("`") ? make("code", "", part.slice(1, -1)) : document.createTextNode(part));
  const holding = (tag, text) => { const node = make(tag); node.append(...inline(text)); return node; };
  const blocks = [];
  let list = null;
  let table = null;
  for (const line of markdown.split("\n")) {
    const item = line.match(/^(-|\d+\.) (.*)/);
    const cells = line.startsWith("|") ? line.slice(1, -1).split("|").map((cell) => cell.trim()) : null;
    if (!item) list = null;
    if (!cells) table = null;
    if (item) {
      if (!list) blocks.push(list = make(item[1] === "-" ? "ul" : "ol"));
      list.append(holding("li", item[2]));
    } else if (cells) {
      if (cells.every((cell) => /^-+$/.test(cell))) continue;
      const row = make("tr");
      row.append(...cells.map((cell) => holding(table ? "td" : "th", cell)));
      if (!table) blocks.push(table = make("table"));
      table.append(row);
    } else if (line.trim()) blocks.push(holding("p", line));
  }
  return blocks;
}

/** Lets what is in `node` come word by word, as an agent's answer does. */
async function comes(node, blocks, follow, gone) {
  if (still.matches) return void node.append(...blocks);
  for (const block of blocks) {
    const texts = [];
    const walk = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) texts.push([walk.currentNode, walk.currentNode.data]);
    for (const [text] of texts) text.data = "";
    block.classList.add("coming");
    node.append(block);
    for (const [text, all] of texts) {
      for (const word of all.match(/\s*\S+\s*/g) ?? [all]) {
        text.data += word;
        follow();
        await wait(16 + Math.random() * 26);
        if (gone()) return;
      }
    }
    block.classList.remove("coming");
    await wait(90);
  }
}

/** `use` makes one call of the agent and gives its answer, `say` writes the caption,
 *  `readings` counts the readings of the run that is on, `next` goes to another sample. */
export function conversation(sheet, { recorded, name, use, say, readings, next }) {
  const { question, calls, answer } = recorded[name];
  const words = AGENT[name];
  let gone = false;
  let timer = 0;
  let sent = false;
  let written_ = 0;

  const you = make("div", "you");
  const typed = make("span", "typed");
  const field = Object.assign(make("textarea", "keys"), { spellcheck: false, autocomplete: "off", ariaLabel: "Your question. Any key writes the next letters of it" });
  you.append(typed, make("i", "caret"), field);
  const send = Object.assign(make("button", "send"), { type: "button", disabled: true });
  send.append(make("span", "", "Enter"), make("i", "", "↵"));
  const steps = make("ol", "steps");
  const reply = make("div", "reply");
  reply.setAttribute("aria-live", "polite");
  const after = make("div", "after");
  sheet.replaceChildren(you, send, steps, reply, after);
  sheet.scrollTop = 0;
  sheet.hidden = false;
  requestAnimationFrame(() => sheet.classList.add("there"));

  // The sheet follows what is written, until the visitor scrolls it.
  let reading = false;
  sheet.addEventListener("wheel", () => { reading = true; }, { passive: true });
  const follow = () => { if (!reading) sheet.scrollTop = sheet.scrollHeight; };

  // --- the visitor writes

  const show = (to) => {
    written_ = Math.max(0, Math.min(question.length, to));
    typed.textContent = question.slice(0, written_);
    const whole = written_ === question.length;
    send.disabled = !whole;
    you.classList.toggle("whole", whole);
    if (whole) say(words.whole);
    follow();
  };
  /** Two or three letters for a key, and the end of a word when it is that near. */
  const further = () => {
    let to = written_ + 2 + Math.round(Math.random() * 2);
    const end = question.indexOf(" ", to);
    if (end !== -1 && end - to <= 1) to = end + 1;
    show(to);
  };
  const byItself = () => {
    if (gone || sent || written_ === question.length) return;
    show(written_ + 1);
    timer = setTimeout(byItself, question[written_ - 1] === "." ? 260 : 24 + Math.random() * 40);
  };
  const idle = () => {
    clearTimeout(timer);
    timer = setTimeout(byItself, IDLE);
  };
  field.addEventListener("keydown", (event) => {
    if (sent || event.metaKey || event.ctrlKey || event.altKey || event.key === "Tab" || event.key === "Escape") return;
    event.preventDefault();
    if (event.key === "Enter") {
      if (written_ === question.length) return void go();
      // Whoever is in a hurry has said enough.
      clearTimeout(timer);
      show(question.length);
      return;
    }
    if (event.key === "Backspace") show(written_ - 3);
    else if (event.key.length === 1) further();
    idle();
  });
  sheet.addEventListener("click", () => { if (!sent) field.focus({ preventScroll: true }); });
  // Keys pressed anywhere on the page are meant for the question.
  const anywhere = (event) => {
    if (gone || sent || event.target === field || event.key.length !== 1 || /^(INPUT|TEXTAREA|BUTTON|A)$/.test(event.target.tagName)) return;
    field.focus({ preventScroll: true });
    field.dispatchEvent(new KeyboardEvent("keydown", { key: event.key, cancelable: true }));
    event.preventDefault();
  };
  addEventListener("keydown", anywhere);
  send.addEventListener("click", () => go());

  // --- the agent works

  async function go() {
    if (sent || gone) return;
    sent = true;
    clearTimeout(timer);
    send.remove();
    you.classList.add("sent");
    field.disabled = true;
    say(words.sent);
    await wait(still.matches ? 0 : 700);
    const said = {};
    for (const [tool, given] of calls) {
      if (gone) return;
      const { asks, hears } = STEPS[tool];
      const step = make("li", "under-way");
      const heard = make("span", "heard");
      step.append(make("span", "asks", asks), heard, make("code", "", tool === "Skill" ? "" : tool));
      steps.append(step);
      follow();
      const counting = tool === "wait_for" ? setInterval(() => { heard.textContent = `${readings()} readings`; }, 80) : 0;
      const least = wait(still.matches ? 0 : LEAST);
      const reached = tool === "Skill" ? {} : await use(tool, "run_id" in given ? { ...given, run_id: said.start_run.answer.run_id } : given);
      clearInterval(counting);
      await least;
      if (gone) return;
      said[tool] = reached;
      const { text, no } = hears(reached.answer ?? {}, given);
      heard.textContent = text || (counting ? `${readings()} readings` : "");
      step.className = no || reached.refused ? "no" : "done";
      if (reached.refused || (tool === "wait_for" && readings() < words.readings)) {
        // The recorded answer is about a run that went through.
        say(words.broken);
        offer(words.again, () => next(name));
        follow();
        return;
      }
    }
    await wait(still.matches ? 0 : 500);
    const blocks = written(words.fit(answer, said));
    await comes(reply, blocks.slice(0, words.first), follow, () => gone);
    if (gone) return;
    const more = Object.assign(make("button", "more", "Show the whole answer"), { type: "button" });
    more.addEventListener("click", () => {
      reading = true;
      more.replaceWith(...blocks.slice(words.first));
    });
    reply.append(more);
    say(words.after);
    for (const [label, to] of words.next) offer(label, typeof to === "string" ? () => next(to) : null, to.href);
    // The result stands at the beginning of an answer.
    if (!reading) sheet.scrollTo({ top: reply.offsetTop - 14, behavior: still.matches ? "auto" : "smooth" });
  }

  function offer(label, act, href) {
    const button = act ? Object.assign(make("button", "", label), { type: "button" }) : Object.assign(make("a", "", label), { href });
    if (act) button.addEventListener("click", act);
    after.append(button);
  }

  field.focus({ preventScroll: true });
  say(words.write);
  if (still.matches) show(question.length);
  else idle();

  return function leave() {
    gone = true;
    clearTimeout(timer);
    removeEventListener("keydown", anywhere);
    sheet.classList.remove("there");
    sheet.hidden = true;
    sheet.replaceChildren();
  };
}
