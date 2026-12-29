// A simulated measurement backend: a real process on a port of its own, with a
// home, a working directory and a config.json nobody else uses.

import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync } from "node:fs";
import { mkdir, readdir, readFile, rename, stat, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { parseDataFile, type DataFile } from "./dataFile.ts";
import type { RecordedFile } from "./recordedRuns.ts";

const REPO = join(import.meta.dirname, "..", "..", "..");
const TOKEN = "e2e";

/** The interpreter the shell would use: RESISTAMET_PYTHON, then the repo's venv. */
function python(): string {
  if (process.env.RESISTAMET_PYTHON) return process.env.RESISTAMET_PYTHON;
  const venv = process.platform === "win32" ? [".venv", "Scripts", "python.exe"] : [".venv", "bin", "python"];
  const path = join(REPO, ...venv);
  return existsSync(path) ? path : "python3";
}

/** The simulated instrument (instrument.py) and what is connected to it. */
export interface Instrument {
  /** The sample's resistance; 100 unless given. */
  ohms?: number;
  /** Seconds a reading takes. Without it a sweep is over at once. */
  readingS?: number;
  /** What it answers to *IDN?. */
  idn?: string;
  /** A setting it takes without effect: ":SYST:RSEN". */
  ignores?: string;
  /** It does not hold a negative current on its low ranges, as one 2420 did not. */
  losesNegativeCurrent?: boolean;
  /** Its output was turned on at the front panel before anybody asked. */
  outputOn?: boolean;
  /** The scatter of its readings, relative to them. None unless given. */
  noise?: number;
  /** What the clock of the computer it is connected to shows at the start. */
  clock?: string;
}

/** What a profile holds once the question about `volts` was answered "not again
 *  today": until the next midnight here, where the backend runs too. */
export function silencedToday(volts: number): Record<string, number> {
  const midnight = new Date().setHours(24, 0, 0, 0);
  return { safety_voltage_warn_silenced_until: midnight / 1000, safety_voltage_warn_silenced_v: volts };
}

export class Backend {
  url = "";
  readonly token: string = TOKEN;
  private child: any = null;
  private stderr = "";

  /** `folder` is the backend's home, its working directory and where it keeps
   *  config.json; it outlives a kill, as a lab PC's disk does. */
  constructor(
    private readonly folder: string,
    private readonly instrument: Instrument = {},
    /** False only for a spec that puts a practice instrument in place before
     *  it does anything else: nothing here may reach a real bus. */
    private readonly simulate = true,
  ) {}

  async start(): Promise<void> {
    await mkdir(this.folder, { recursive: true });
    // The same port after a restart: a page in a plain browser holds the URL.
    const port = this.url ? new URL(this.url).port : "0";
    const { ohms = 100, readingS = 0, idn = "", ignores = "", outputOn = false, losesNegativeCurrent = false, noise = 0, clock = "" } = this.instrument;
    const program = this.simulate ? [join(import.meta.dirname, "instrument.py"), "--simulate", "--sim-resistance", String(ohms)] : ["-m", "resistamet_gui.api"];
    const child = spawn(
      python(),
      [...program, "--port", port, "--token", TOKEN, "--config", join(this.folder, "config.json")],
      {
        cwd: this.folder,
        env: {
          ...process.env,
          HOME: this.folder,
          USERPROFILE: this.folder,
          PYTHONPATH: REPO,
          PYTHONDONTWRITEBYTECODE: "1",
          RESISTAMET_DISABLE_NI_USB: "1",
          SIM_READING_S: String(readingS),
          SIM_IDN: idn,
          SIM_IGNORES: ignores,
          SIM_LOSES_NEGATIVE: losesNegativeCurrent ? "1" : "",
          SIM_OUTPUT_ON: outputOn ? "1" : "",
          SIM_NOISE_RSD: String(noise),
          SIM_CLOCK: clock ? String(Date.parse(clock) / 1000) : "",
        },
      },
    );
    this.child = child;
    child.stderr.on("data", (chunk: unknown) => (this.stderr += String(chunk)));
    for await (const line of createInterface({ input: child.stdout })) {
      this.url = JSON.parse(line).url;
      return;
    }
    throw new Error(`The backend did not start:\n${this.stderr}`);
  }

  /** Press a key on the instrument's front, in time for its next reading or for
   *  the next question about its output. */
  press = (key: "2-wire" | "rear" | "output"): Promise<void> => this.handle("front-panel", key);

  /** Connect a sample of this many ohms; again, during a run, to change it. */
  connectSample = (ohms: number): Promise<void> => this.handle("sample_ohms", String(ohms));

  /** The instrument takes a reading and does not answer, until it is let go. */
  holdReadings = (held: boolean): Promise<void> => this.handle("hold", held ? "1" : "");

  /** What a hand does at the bench is a file that instrument.py looks at. */
  private async handle(what: string, text: string): Promise<void> {
    const file = join(this.folder, what);
    // Whole at once: the instrument may be reading it.
    await writeFile(`${file}.new`, text);
    await rename(`${file}.new`, file);
  }

  /** The process dies on the spot, as in a crash or a power cut. */
  async kill(): Promise<void> {
    await this.end((child) => child.kill("SIGKILL"));
  }

  /** A new process at the old address, over the same files. */
  async restart(): Promise<void> {
    await this.kill();
    await this.start();
  }

  /** The ordered exit the shell asks for: stop the run, output off, close the file. */
  async close(): Promise<void> {
    await this.end((child) => child.stdin.end());
  }

  private async end(how: (child: any) => void): Promise<void> {
    const child = this.child;
    if (child === null) return;
    this.child = null;
    const exited = once(child, "exit");
    how(child);
    await exited;
  }

  /** Cut config.json short, as a sync that has not finished leaves it. The
   *  whole of it comes back to be put there again. */
  async truncateConfig(): Promise<string> {
    const path = join(this.folder, "config.json");
    const whole = await readFile(path, "utf8");
    await writeFile(path, whole.slice(0, whole.length / 2));
    return whole;
  }

  async writeConfig(text: string): Promise<void> {
    await writeFile(join(this.folder, "config.json"), text);
  }

  log(): string {
    return this.stderr;
  }

  /** Let AI agents in, and be one: the same as call(), with an agent's token
   *  from the file its MCP server reads. */
  async asAgent(): Promise<(method: string, path: string, body?: unknown) => Promise<any>> {
    const { users } = await this.call("GET", "/users");
    await this.call("PATCH", `/profiles/${users[0]}`, { measurement: { allow_agents: true } });
    const { agent_token } = JSON.parse(await readFile(join(this.folder, ".resistamet", "api", "connection.json"), "utf8"));
    return (method, path, body) => this.call(method, path, body, agent_token);
  }

  async call(method: string, path: string, body?: unknown, token = TOKEN): Promise<any> {
    const reply = await fetch(this.url + path, {
      method,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    if (!reply.ok) throw new Error(`${method} ${path} answered ${reply.status}: ${await reply.text()}`);
    return reply.json();
  }

  async addOperator(name: string): Promise<void> {
    await this.call("POST", "/users", { username: name });
  }

  /** Somebody tidies up while a run is going: an operator's folder is renamed. */
  async renameDataFolder(operator: string): Promise<void> {
    const folder = join(this.folder, "measurement_data");
    await rename(join(folder, operator), join(folder, `${operator} old`));
  }

  // --- what is on disk ------------------------------------------------------

  /** Where something of this backend's is on disk. */
  path(...parts: string[]): string {
    return join(this.folder, ...parts);
  }

  /** The names of the files an operator's runs have written, oldest first;
   *  `under` is a folder of practice runs. */
  async dataFiles(operator: string, under = ""): Promise<string[]> {
    const folder = join(this.folder, "measurement_data", under, operator);
    if (!existsSync(folder)) return [];
    return (await readdir(folder, { recursive: true })).filter((name: string) => /\.(csv|h5|json|gz)$/.test(name)).sort();
  }

  async dataText(operator: string, name: string): Promise<string> {
    return readFile(join(this.folder, "measurement_data", operator, name), "utf8");
  }

  /** The operator's only data file. */
  async dataFile(operator: string, under = ""): Promise<DataFile> {
    const names = await this.dataFiles(operator, under);
    if (names.length !== 1) throw new Error(`Expected one data file for ${operator}, found ${names.length}: ${names.join(", ")}`);
    return parseDataFile(await readFile(join(this.folder, "measurement_data", under, operator, names[0]!), "utf8"));
  }

  /** The text of every copy made of a config.json that could not be read. */
  async copiesOfConfig(): Promise<string[]> {
    const names = (await readdir(this.folder)).filter((name: string) => name.startsWith("config.json.corrupt-"));
    return Promise.all(names.map((name: string) => readFile(join(this.folder, name), "utf8")));
  }

  /** Files that earlier runs of this operator left. */
  async leaveRuns(operator: string, files: RecordedFile[]): Promise<void> {
    const folder = join(this.folder, "measurement_data", operator);
    await mkdir(folder, { recursive: true });
    for (const { name, text } of files) await writeFile(join(folder, name), text);
  }

  /** Every file in the data folder with its contents and time: what must be
   *  the same after somebody has only looked. */
  async dataFolder(): Promise<Record<string, string>> {
    const root = join(this.folder, "measurement_data");
    const found: Record<string, string> = {};
    for (const name of (await readdir(root, { recursive: true })).sort()) {
      const { mtimeMs, size } = await stat(join(root, name));
      found[name] = `${size} ${mtimeMs} ${/\.(csv|gz|json)$/.test(name) ? await readFile(join(root, name), "base64") : ""}`;
    }
    return found;
  }

  /** config.json as it is on disk. */
  async config(): Promise<any> {
    // Python writes an unmeasured temperature as a bare NaN, which JSON lacks.
    const text = await readFile(join(this.folder, "config.json"), "utf8");
    return JSON.parse(text.replace(/\bNaN\b/g, "null"));
  }
}
