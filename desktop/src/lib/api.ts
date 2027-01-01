// The HTTP side of the backend, one method per route.
//
// Thin on purpose: no caching, no retries, and no state beyond the order the
// session requests went out in. Each method builds a
// request, sends the bearer token, and turns a non-2xx response into an
// ApiError carrying the backend's `detail` so the UI can show the reason the
// backend gave rather than one it made up.

import type { BackendInfo } from "./backend";
import type { ClientInfo, ConfigStatus, HazardPreview, Mode, RunRequest, SettingsWarning } from "../generated/settings";
import type { EventEnvelope } from "../generated/events";
import type {
  AdapterDriverReply,
  ConnectionDiagnosis,
  GpibAdapter,
  Health,
  IdentifyReply,
  ImportChoice,
  ImportOffer,
  ImportResult,
  ScanReply,
  SensorDriver,
  SensorReadout,
  SessionStatus,
} from "../generated/session";
import type { Comparison, RunDetail, RunList } from "../generated/results";
import type { InstrumentRecord, SelfTestPlan, SelfTestRequest, SelfTestState } from "../generated/self_test";
import type { InstrumentChecks, Listed, SaveTest, TestList, TestRequest } from "../generated/tests";
import type { MapEditRequest, MapEntry, MapImage, MapImageRegistration, SpotMap, SpotPreflight, SpotPreflightRequest } from "../generated/maps";
import type { WiringStep } from "../instrument/circuit/vdpMoves";
import { version as packageVersion } from "../../package.json";
import { describeDetail } from "./apiDetail";
import { ApiError } from "./apiError";
import type { CableNull } from "./cableNull";
import type { RunSummary } from "./continuous/lastRun";
import { ReplyOrder } from "./replyOrder";
import { isTimeout, timeoutFor, timeoutSignal } from "./requestTimeout";

/** Written into the header of every file a run started from here produces:
 *  a script may start one too. */
const CLIENT: ClientInfo = { name: "resistamet-desktop", version: packageVersion };

// What GET /session and the session commands answer with: generated from the
// backend's SessionStatus model, re-exported here so callers keep one import.
export type { InstrumentInfo, PendingPrompt, SessionStatus } from "../generated/session";
export { ApiError };

/** What a view hands to start(): the backend's RunRequest, which is the model
 *  POST /session/start validates and which refuses a field it does not know.
 *  `client` is filled in here, not by the views. `spot` is four-point only. */
export type StartRequest = Omit<RunRequest, "client" | "overrides"> & {
  overrides?: Record<string, unknown>;
};

export interface Issue {
  key: string;
  message: string;
  severity: "error" | "warning";
}

export interface Resolved {
  settings: Record<string, Record<string, unknown>>;
  derived: Record<string, unknown>;
  ok: boolean;
  issues: Issue[];
  /** What the run will warn about once it is going (a rate the timing cannot
   *  reach, a four-point power above its warning threshold). Never blocks. */
  warnings: SettingsWarning[];
  hazard: HazardPreview | null;
  /** In a sentence: what the last self-test found wrong that this run would use. */
  self_test_found: string | null;
}

interface ModeSchema {
  /** van der Pauw only: the four wirings its run asks for, in order. */
  wiring?: WiringStep[];
}

export interface EventPage {
  events: EventEnvelope[];
  /** The backend's place in its stream after them. */
  cursor: number;
}

/** An export the backend has written: its name, and the folder it is in. */
interface SavedExport {
  file: string;
  folder: string;
}

export type Profile = Record<string, Record<string, unknown>>;

/** Which runs of the record to list. */
export interface RunQuery {
  /** One operator's; without it everyone's. */
  user?: string | null;
  /** Words to find in the sample, operator, mode, test, date or file name. */
  search?: string;
  mode?: Mode | null;
  /** A named test's id. */
  test?: string | null;
  /** Started at or after, in Unix seconds. */
  since?: number | null;
  /** Runs of one sample side by side, instead of by time alone. */
  bySample?: boolean;
  limit?: number;
}

/** Where the client reports what the session routes tell it, so the run
 *  state on screen follows a command's reply rather than the next poll. */
interface ApiHooks {
  /** The status GET /session and every session command answer with. */
  onStatus?: (status: SessionStatus) => void;
  /** The backend has started this run. */
  onStarted?: (runId: string, request: StartRequest) => void;
  /** The backend accepted an answer to this prompt. */
  onPromptAnswered?: (promptId: string) => void;
  /** The run the UI believes this prompt belongs to, sent with the answer so
   *  the backend can refuse one meant for another run. */
  promptRunId?: (promptId: string) => string | null;
}

export class ApiClient {
  private readonly statusOrder = new ReplyOrder();

  constructor(
    readonly backend: BackendInfo,
    private readonly hooks: ApiHooks = {},
  ) {}

  // --- session -----------------------------------------------------------

  status(): Promise<SessionStatus> {
    return this.sessionRequest("GET", "/session");
  }

  async start(request: StartRequest): Promise<{ run_id: string }> {
    const reply = await this.request<{ run_id: string }>("POST", "/session/start", { ...request, client: CLIENT });
    this.hooks.onStarted?.(reply.run_id, request);
    // Start answers with the run id only. Read the status before returning,
    // so the caller's "busy" does not end on a screen that still says idle.
    await this.status().catch(() => undefined);
    return reply;
  }

  stop(): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/stop");
  }

  abort(): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/abort");
  }

  pause(): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/pause");
  }

  resume(): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/resume");
  }

  mark(label = "MARK"): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/mark", { label });
  }

  /** The next row is where what the run's test steps by hand has this value. */
  markStep(step: number): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/mark", { step });
  }

  /** Step `step`, counted from 1, was mistyped: out of the running result. */
  withdrawStep(step: number): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/mark", { withdraw_step: step });
  }

  async answerPrompt(
    promptId: string,
    choice: string,
    fields: Record<string, unknown> = {},
  ): Promise<SessionStatus> {
    const body: { prompt_id: string; choice: string; fields: Record<string, unknown>; run_id?: string } = {
      prompt_id: promptId,
      choice,
      fields,
    };
    const runId = this.hooks.promptRunId?.(promptId) ?? null;
    if (runId !== null) body.run_id = runId;
    const ticket = this.statusOrder.sent();
    const status = await this.request<SessionStatus>("POST", "/session/prompt", body);
    // Before the status: the reply may still name the prompt it answered.
    this.hooks.onPromptAnswered?.(promptId);
    if (this.statusOrder.accepts(ticket)) this.hooks.onStatus?.(status);
    return status;
  }

  /** A person has looked at that instrument: its output is off. */
  outputChecked(address: string): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/output-checked", { address });
  }

  events(sinceSeq = 0, runId?: string, limit = 500): Promise<EventPage> {
    const params = new URLSearchParams({ since_seq: String(sinceSeq), limit: String(limit) });
    if (runId) params.set("run_id", runId);
    return this.request("GET", `/session/events?${params}`);
  }

  /** The WebSocket URL for the live stream, resuming from a position if
   *  given. `sinceCursor` is the backend's cross-run cursor and is what it
   *  resumes from when sent; (run id, seq) is for a backend without one. */
  eventsSocketUrl(runId?: string | null, sinceSeq = 0, sinceCursor: number | null = null): string {
    const url = new URL(this.backend.url.replace(/^http/, "ws"));
    url.pathname = "/session/events/ws";
    url.searchParams.set("token", this.backend.token);
    if (runId) url.searchParams.set("run_id", runId);
    if (sinceSeq) url.searchParams.set("since_seq", String(sinceSeq));
    if (sinceCursor !== null) url.searchParams.set("since_cursor", String(sinceCursor));
    return url.toString();
  }

  // --- settings ----------------------------------------------------------

  /** Whether the settings files could be read. Asking again is trying again. */
  configStatus(): Promise<ConfigStatus> {
    return this.request("GET", "/config");
  }

  /** Go on with the defaults in place of a file that cannot be read. */
  goOnWithDefaults(): Promise<ConfigStatus> {
    return this.request("POST", "/config/acknowledge");
  }

  users(): Promise<{ users: string[]; last_user: string | null }> {
    return this.request("GET", "/users");
  }

  /** Create a profile, or select an existing one as last_user. */
  addUser(username: string): Promise<{ users: string[]; last_user: string }> {
    return this.request("POST", "/users", { username });
  }

  profile(username: string): Promise<Profile> {
    return this.request("GET", `/profiles/${encodeURIComponent(username)}`);
  }

  patchProfile(username: string, sections: Partial<Profile>): Promise<Profile> {
    return this.request("PATCH", `/profiles/${encodeURIComponent(username)}`, sections);
  }

  /** Whether agent access is in force, which is not always the stored
   *  allow_agents. */
  agents(): Promise<{ enabled: boolean }> {
    return this.request("GET", "/agents");
  }

  schema(): Promise<{ modes: Record<Mode, ModeSchema> }> {
    return this.request("GET", "/schema/settings");
  }

  resolve(
    mode: Mode,
    username: string,
    overrides: Record<string, unknown>,
    strict = true,
    test: TestRequest | null = null,
  ): Promise<Resolved> {
    return this.request("POST", "/settings/resolve", { mode, username, overrides, strict, test });
  }

  // --- tests -------------------------------------------------------------

  /** Every test this operator can choose, their own first. */
  tests(user: string): Promise<TestList> {
    return this.request("GET", `/tests?user=${encodeURIComponent(user)}`);
  }

  /** Keep a changed copy under a title, or the next version of one's own. */
  saveTest(test: SaveTest): Promise<Listed> {
    return this.request("POST", "/tests", test);
  }

  /** Take a saved test off the list. The versions files cite are kept. */
  async withdrawTest(id: string, user: string, shared: boolean): Promise<void> {
    await this.send("DELETE", `/tests/${encodeURIComponent(id)}?user=${encodeURIComponent(user)}&shared=${shared}`);
  }

  /** The checks each instrument has had, from the logs beside `user`'s data. */
  instrumentChecks(user: string): Promise<InstrumentChecks> {
    return this.request("GET", `/tests/checks?user=${encodeURIComponent(user)}`);
  }

  // --- results -----------------------------------------------------------

  /** One page of the record of runs, newest first, each with its result. */
  runs({ user, search, mode, test, since, bySample, limit }: RunQuery): Promise<RunList> {
    const given = { user, q: search, mode, test, since, by_sample: bySample, limit };
    const params = new URLSearchParams();
    for (const [name, value] of Object.entries(given)) if (value) params.set(name, String(value));
    return this.request("GET", `/results/runs?${params}`);
  }

  /** One run or film, with what its file says but its rows. `id`: a run's
   *  path will do. */
  run(id: string): Promise<RunDetail> {
    return this.request("GET", `/results/run?id=${encodeURIComponent(id)}`);
  }

  /** The runs' values by sample, with the spread between samples. */
  compareRuns(ids: readonly string[]): Promise<Comparison> {
    return this.request("POST", "/results/compare", { ids });
  }

  /** The runs as one CSV table that names each run's file. */
  async runsTable(ids: readonly string[], user: string | null): Promise<Blob> {
    const query = user ? `?user=${encodeURIComponent(user)}` : "";
    return (await this.send("POST", `/results/table${query}`, JSON.stringify({ ids }), "application/json")).blob();
  }

  /** A data file the person picked anywhere on this PC. Its bytes are sent;
   *  the backend never learns, or opens, where it is. */
  async readGiven(file: File): Promise<RunDetail> {
    const response = await this.send("POST", `/results/given?name=${encodeURIComponent(file.name)}`, file, "application/octet-stream");
    return (await response.json()) as RunDetail;
  }

  /** The same of a finished run, or counts the step again. Its file stays. */
  async changeStep(id: string, step: number, withdrawn: boolean, by: string): Promise<void> {
    await this.request("POST", `/results/steps?id=${encodeURIComponent(id)}`, { step, withdrawn, by });
  }

  /** Open the run's folder on this PC, with its file selected. */
  async showRun(id: string): Promise<void> {
    await this.request("POST", `/results/show?id=${encodeURIComponent(id)}`);
  }

  /** A run's header, statistics and result, from its file. */
  runSummary(id: string): Promise<RunSummary> {
    return this.request("GET", `/results/summary?path=${encodeURIComponent(id)}`);
  }

  /** A run's CSV text, also when it is stored as .csv.gz or .h5. */
  async resultFile(path: string): Promise<string> {
    const response = await fetch(`${this.backend.url}/results/file?path=${encodeURIComponent(path)}`, {
      headers: { Authorization: `Bearer ${this.backend.token}` },
    });
    if (!response.ok) {
      let detail = response.statusText;
      try {
        detail = describeDetail(((await response.json()) as { detail?: unknown }).detail, detail);
      } catch {
        // keep status text
      }
      throw new ApiError(response.status, detail);
    }
    return response.text();
  }

  /** Where `user`'s files go, absolute; without one, the last operator's. */
  resultsDirectory(user?: string | null): Promise<{ root: string }> {
    return this.request("GET", `/results/directory${user ? `?user=${encodeURIComponent(user)}` : ""}`);
  }

  // --- four-point maps ---------------------------------------------------

  /** The operator's maps of one sample, newest first. */
  async maps(user: string, sample: string): Promise<MapEntry[]> {
    const query = new URLSearchParams({ user, sample });
    return (await this.request<{ entries: MapEntry[] }>("GET", `/maps?${query}`)).entries;
  }

  /** The map as the run files describe it now. 404 until a run names it. */
  map(mapId: string, user: string): Promise<SpotMap> {
    return this.request("GET", `/maps/${encodeURIComponent(mapId)}?user=${encodeURIComponent(user)}`);
  }

  /** Record a decision about a spot; the map with it. */
  editMap(mapId: string, user: string, edit: MapEditRequest): Promise<SpotMap> {
    return this.request("PATCH", `/maps/${encodeURIComponent(mapId)}?user=${encodeURIComponent(user)}`, edit);
  }

  /** Rs of every reading of one of the map's runs that counts, Ω/sq. */
  async mapReadings(mapId: string, user: string, file: string): Promise<number[]> {
    const query = new URLSearchParams({ user, file });
    return (await this.request<{ readings: number[] }>("GET", `/maps/${encodeURIComponent(mapId)}/readings?${query}`)).readings;
  }

  /** Write the spots as a CSV beside the runs. */
  exportMapTable(mapId: string, user: string): Promise<SavedExport> {
    return this.request("POST", `/maps/${encodeURIComponent(mapId)}/table?user=${encodeURIComponent(user)}`);
  }

  /** Keep a figure of the map beside the runs. */
  async exportMapFigure(mapId: string, user: string, quantity: string, figure: Blob): Promise<SavedExport> {
    const query = new URLSearchParams({ user, quantity });
    const response = await this.send("POST", `/maps/${encodeURIComponent(mapId)}/figure?${query}`, figure, figure.type);
    return (await response.json()) as SavedExport;
  }

  /** Store the photograph beside the map's runs: the raw bytes under their
   *  content type. Resolves for 201 (stored) and 200 (already there); an
   *  ApiError 409 means the map holds another image and `replace` would
   *  move it aside, 413 and 415 carry the reason. */
  async putMapImage(mapId: string, user: string, image: Blob, contentType: string, replace = false): Promise<{ sha256: string }> {
    const query = `user=${encodeURIComponent(user)}${replace ? "&replace=true" : ""}`;
    const response = await this.send("PUT", `/maps/${encodeURIComponent(mapId)}/image?${query}`, image, contentType);
    return (await response.json()) as { sha256: string };
  }

  /** Where the stored photograph sits on the sample. */
  putMapRegistration(mapId: string, user: string, registration: MapImageRegistration): Promise<MapImage> {
    return this.request("PUT", `/maps/${encodeURIComponent(mapId)}/registration?user=${encodeURIComponent(user)}`, registration);
  }

  /** The stored photograph's bytes. The route wants the token, so an <img>
   *  cannot point at it; the caller shows the blob. */
  async mapImage(mapId: string, user: string): Promise<Blob> {
    const response = await this.send("GET", `/maps/${encodeURIComponent(mapId)}/image?user=${encodeURIComponent(user)}`);
    return response.blob();
  }

  /** What a four-point run with this body would record about the spot's
   *  position, without the run. 422 wherever Start would be. */
  spotPreflight(body: SpotPreflightRequest): Promise<SpotPreflight> {
    return this.request("POST", "/spots/preflight", body);
  }

  // --- instruments -------------------------------------------------------

  /** `visaLibrary` / `gpibInterface` undefined = this machine's saved value. */
  resources(visaLibrary?: string, gpibInterface?: string): Promise<ScanReply> {
    const params = new URLSearchParams();
    if (visaLibrary !== undefined) params.set("visa_library", visaLibrary);
    if (gpibInterface !== undefined) params.set("gpib_interface", gpibInterface);
    const encoded = params.toString();
    const query = encoded ? `?${encoded}` : "";
    return this.request("GET", `/instruments/resources${query}`);
  }

  identify(address: string, visaLibrary?: string, gpibInterface?: string): Promise<IdentifyReply> {
    const body: { address: string; visa_library?: string; gpib_interface?: string } = { address };
    if (visaLibrary !== undefined) body.visa_library = visaLibrary;
    if (gpibInterface !== undefined) body.gpib_interface = gpibInterface;
    return this.request("POST", "/instruments/identify", body);
  }

  /** The NI GPIB adapters of a Windows PC and whose driver each is on; elsewhere none. */
  async gpibAdapters(): Promise<GpibAdapter[]> {
    return (await this.request<{ adapters: GpibAdapter[] }>("GET", "/instruments/adapters")).adapters;
  }

  /** Put one on ResistaMet's own driver, or give it back. Windows asks for an administrator first. */
  changeAdapterDriver(instanceId: string, step: "use" | "give-back"): Promise<AdapterDriverReply> {
    return this.request("POST", "/instruments/adapters/driver", { instance_id: instanceId, step });
  }

  /** What was last measured of this PC's leads; null when nothing was. */
  async cableNull(): Promise<CableNull | null> {
    return (await this.request<{ cable_null: CableNull | null }>("GET", "/instruments/cable-null")).cable_null;
  }

  /** Measure the leads, tips shorted. Turns the output on for a moment. */
  measureCableNull(username: string, testCurrentA: number): Promise<CableNull> {
    return this.request("POST", "/instruments/cable-null", { username, test_current_a: testCurrentA });
  }

  /** Which ranges of the connected instrument a resistor would test. */
  selfTestPlan(ohms: number, watts: number, fourLeads: boolean): Promise<SelfTestPlan> {
    return this.request("GET", `/instruments/self-test/plan?ohms=${ohms}&watts=${watts}&four_leads=${fourLeads}`);
  }

  /** Turns the output on, up to 12 V, for about half a minute. */
  startSelfTest(asked: SelfTestRequest): Promise<SelfTestState> {
    return this.request("POST", "/instruments/self-test", asked);
  }

  selfTest(): Promise<SelfTestState> {
    return this.request("GET", "/instruments/self-test");
  }

  /** The log of the instrument seen last; null before one has answered. */
  instrumentRecord(user: string): Promise<InstrumentRecord | null> {
    return this.request("GET", `/instruments/record?user=${encodeURIComponent(user)}`);
  }

  addInstrumentNote(username: string, text: string): Promise<InstrumentRecord | null> {
    return this.request("POST", "/instruments/record/notes", { username, text });
  }

  answerReminder(username: string, answer: "later" | "never" | "yearly"): Promise<InstrumentRecord | null> {
    return this.request("POST", "/instruments/record/reminder", { username, answer });
  }

  /** Put a simulated instrument in place of the real one, or take it away. */
  practice(on: boolean): Promise<SessionStatus> {
    return this.sessionRequest("POST", "/session/practice", { on });
  }

  /** The kinds of auxiliary sensor there are. */
  sensors(): Promise<SensorDriver[]> {
    return this.request("GET", "/sensors");
  }

  /** One reading, now. */
  readSensor(driver: string, address: string): Promise<SensorReadout> {
    return this.request("POST", "/sensors/read", { driver, address });
  }

  // --- this install ------------------------------------------------------

  health(): Promise<Health> {
    return this.request("GET", "/health");
  }

  /** What a version 1 config.json would bring. Changes nothing. */
  importPreview(path: string): Promise<ImportOffer> {
    return this.request("POST", "/settings/import/preview", { path });
  }

  importSettings(choice: ImportChoice): Promise<ImportResult> {
    return this.request("POST", "/settings/import", choice);
  }

  // --- transport ---------------------------------------------------------

  /** A route that answers with the session's status: report it, unless a
   *  request sent after this one has already been answered. */
  private async sessionRequest(method: string, path: string, body?: unknown): Promise<SessionStatus> {
    const ticket = this.statusOrder.sent();
    const status = await this.request<SessionStatus>(method, path, body);
    if (this.statusOrder.accepts(ticket)) this.hooks.onStatus?.(status);
    return status;
  }

  private async request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const response = await this.send(method, path, body === undefined ? undefined : JSON.stringify(body), "application/json");
    return (await response.json()) as T;
  }

  /** One request with the token; a non-2xx answer is an ApiError. */
  private async send(method: string, path: string, body?: BodyInit, contentType?: string): Promise<Response> {
    const headers: Record<string, string> = { Authorization: `Bearer ${this.backend.token}` };
    const init: RequestInit = { method, headers };
    if (body !== undefined) {
      if (contentType !== undefined) headers["Content-Type"] = contentType;
      init.body = body;
    }
    init.signal = timeoutSignal(timeoutFor(method, path));
    let response: Response;
    try {
      response = await fetch(`${this.backend.url}${path}`, init);
    } catch (error) {
      // The webview's own words for a dead backend are "Failed to fetch".
      throw new ApiError(0, isTimeout(error) ? "The backend did not answer in time." : "The backend is not answering.");
    }
    if (!response.ok) {
      let detail = response.statusText;
      let diagnosis: ConnectionDiagnosis | undefined;
      try {
        const body = (await response.json()) as { detail?: unknown; diagnosis?: ConnectionDiagnosis };
        detail = describeDetail(body.detail, detail);
        diagnosis = body.diagnosis;
      } catch {
        // no JSON body; keep the status text
      }
      throw new ApiError(response.status, detail, diagnosis);
    }
    return response;
  }
}
