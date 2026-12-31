// What the search of the documentation finds, asked of the built site's own
// search worker: the page sends it what was typed, unchanged, so this ranks as
// the site does and needs no browser.
//
//     mkdocs build --strict -d site && node tools/check_docs_search.mjs site
//
// Fails when something typed does not lead to its page first. For a message of
// the app the section shown first has to be the right one too. docs.yml runs it.

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";

/** What a person types, and the page that answers it. */
const WORDS = {
  "four-point": ["four-point probe", "four point probe", "sheet resistance", "which current", "substrate", "glass", "thin film"],
  resistance: ["overnight", "weekend"],
  safety: ["touch", "safe", "60 V", "sense lead", "shock"],
  installation: ["install", "NI-VISA", "NI-488.2", "Windows", "Linux", "Ubuntu", "driver"],
  troubleshooting: ["negative resistance", "no instrument"],
  outputs: ["Excel", "Origin", "V_COMP"],
  uncertainty: ["±"],
  concepts: ["compliance", "NPLC"],
  "van-der-pauw": ["van der Pauw"],
  "iv-sweep": ["I-V sweep"],
  "old-data": ["old data"],
  citation: ["cite"],
  api: ["python"],
  mcp: ["MCP"],
  gpib: ["Prologix"],
  "gpib-mac": ["Apple silicon"],
  "from-labtracer": ["LabTracer", "KickStart alternative"],
  "error-codes": ["803", "undefined header", "VI_ERROR_TMO", "error"],
  "correction-factors": ["correction factor"],
};

/** What the app says, and the headings of troubleshooting.md that answer it. */
const MESSAGES = {
  "No VISA library on this computer": ["no-visa-library-on-this-computer"],
  "The chosen VISA library does not load": ["the-chosen-visa-library-does-not-load"],
  "The GPIB adapter has no driver": ["the-gpib-adapter-has-no-driver"],
  "The GPIB adapter is on NI's driver": ["the-gpib-adapter-is-on-nis-driver"],
  "The GPIB adapter is on ResistaMet's own driver": ["the-gpib-adapter-is-on-resistamets-own-driver"],
  "Another program is using the adapter": ["another-program-is-using-the-adapter"],
  "No GPIB adapter found": ["no-gpib-adapter-found"],
  "There is no adapter GPIB1": ["there-is-no-adapter-gpib1"],
  "The GPIB adapter did not open": ["the-gpib-adapter-did-not-open"],
  "Nothing answers at": ["nothing-answers-at"],
  "Not a supported SourceMeter at": ["not-a-supported-sourcemeter-at"],
  "is in use by another ResistaMet process": ["is-in-use-by-another-resistamet-process", "in-use-by-another-resistamet"],
  "is in use by another program": ["is-in-use-by-another-program"],
  "stopped answering": ["stopped-answering"],
  "may still be on": ["the-output-may-still-be-on"],
  // The search leaves out "not" and takes "nothing" for it. Both sections help.
  "Not connected": ["no-instruments-are-found", "nothing-seems-to-be-connected-at-the-front-terminals"],
  "The two directions of the current disagree": ["the-two-directions-of-the-current-disagree"],
  "Nothing seems to be connected at the front terminals": ["nothing-seems-to-be-connected-at-the-front-terminals"],
  "backend did not answer within 120 s": ["the-measurement-backend-did-not-start"],
  "The measurement backend has stopped": ["the-measurement-backend-has-stopped"],
};

const site = process.argv[2] ?? "site";
const workers = join(site, "assets", "javascripts", "workers");
const worker = readdirSync(workers).find((name) => /^search\..*\.js$/.test(name));
let hear;
let answered;
const scope = { console, URL, addEventListener: (_, handler) => (hear = handler), postMessage: (reply) => answered(reply) };
scope.self = scope.window = scope;
vm.runInNewContext(readFileSync(join(workers, worker), "utf8"), scope);
const ask = (type, data) => new Promise((resolve) => ((answered = resolve), hear({ data: { type, data } })));
// SearchMessageType, in the theme.
const SETUP = 0;
const QUERY = 2;
await ask(SETUP, { ...JSON.parse(readFileSync(join(site, "search", "search_index.json"), "utf8")), options: { suggest: false } });

/** The pages found, best first, each with the section that is shown under it. */
async function search(typed) {
  const { items } = (await ask(QUERY, typed)).data;
  return Array.from(items, (found) => ({
    page: found[0].location.split("#")[0].replace(/\/$/, "") || "index",
    section: Array.from(found).find(({ location }) => location.includes("#"))?.location.split("#")[1] ?? "",
  }));
}

let wrong = 0;
const say = (ok, typed, text) => {
  if (!ok) wrong += 1;
  console.log(`${ok ? "    " : "BAD "} ${typed.padEnd(54)} ${text}`);
};
for (const [page, typed] of Object.entries(WORDS)) {
  for (const words of typed) {
    const found = await search(words);
    const place = found.findIndex((hit) => hit.page === page) + 1;
    say(place === 1, words, place === 1 ? page : `${page} is ${place || "not found"}; first: ${found.slice(0, 3).map((hit) => hit.page).join(", ") || "nothing"}`);
  }
}
for (const [message, sections] of Object.entries(MESSAGES)) {
  const [first] = await search(message);
  say(first?.page === "troubleshooting" && sections.includes(first.section), message, `${first?.page ?? "nothing"} > ${first?.section ?? ""}`);
}
console.log(wrong === 0 ? "\nEverything leads to its page." : `\n${wrong} lead elsewhere.`);
process.exitCode = wrong === 0 ? 0 : 1;
