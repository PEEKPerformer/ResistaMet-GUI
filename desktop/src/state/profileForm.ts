// The operator's stored settings as Settings edits them.
//
// A change is stored as it is made. There is no Save to forget, and nothing a
// click elsewhere could drop: what the backend would not take, or did not
// answer, stays here with the reason, over a change of view, and goes with the
// next change or when it is asked again. Beside each value stands what it was
// when Settings was opened, to put back.

import { useEffect } from "react";
import type { ApiClient, Profile } from "../lib/api";
import { ApiError, reasonText } from "../lib/apiError.ts";
import { patchIssues, type PatchIssue } from "../lib/patchIssues.ts";
import { same } from "../lib/overridesModel.ts";
import { editsAfter, listed, withEdit, type Sections } from "../lib/profileEdits.ts";
import { profileChanged } from "./profileRevision.ts";
import { holdingStart } from "./refusedText.ts";
import { newStore, useStorePart } from "./store.ts";

export interface FormState {
  username: string;
  /** Null until it has been read. */
  stored: Profile | null;
  /** Not stored yet. */
  edits: Sections;
  /** As it was when Settings was opened: only what has changed since. */
  before: Sections;
  issues: PatchIssue[];
  /** Why the last change is not stored, or the profile not read. */
  error: string | null;
  storing: boolean;
  /** When something was last stored here. */
  storedAt: number | null;
}

export type StoreClient = Pick<ApiClient, "profile" | "patchProfile">;

const fresh = (username: string): FormState => ({
  username,
  stored: null,
  edits: {},
  before: {},
  issues: [],
  error: null,
  storing: false,
  storedAt: null,
});

const forms = new Map<string, FormState>();
const changes = newStore(0);

export function formOf(username: string): FormState {
  let form = forms.get(username);
  if (form === undefined) forms.set(username, (form = fresh(username)));
  return form;
}

function update(username: string, change: Partial<FormState>): void {
  forms.set(username, { ...formOf(username), ...change });
  changes.set(changes.get() + 1);
}

/** Read the profile. What it was on opening is forgotten with `opening`. */
export async function readProfile(api: StoreClient, username: string, opening = false): Promise<void> {
  if (opening) update(username, { before: {}, storedAt: null });
  const { storedAt } = formOf(username);
  try {
    const stored = await api.profile(username);
    const form = formOf(username);
    // The reply to a change has the whole profile too, and is newer.
    if (form.storing || form.storedAt !== storedAt) return;
    const { edits } = form;
    let left: Sections = {};
    for (const { section, key, value } of listed(edits)) left = withEdit(left, stored, section, key, value);
    update(username, { stored, edits: left, ...(Object.keys(left).length === 0 ? { error: null, issues: [] } : {}) });
  } catch (reason) {
    update(username, { error: reasonText(reason) });
  }
}

export interface Change {
  section: string;
  key: string;
  value: unknown;
}

/** Change settings and store them, together: a sweep's limit changes unit with
 *  what it sources, and neither is valid without the other. */
export async function change(api: StoreClient, username: string, changes: readonly Change[]): Promise<void> {
  const form = formOf(username);
  if (form.stored === null) return;
  let { edits, before } = form;
  for (const { section, key, value } of changes) {
    const was = before[section] !== undefined && key in before[section] ? before[section][key] : form.stored[section]?.[key];
    // While a change is on its way what is stored is about to be another value:
    // putting back the one before is then a change too.
    edits = form.storing ? { ...edits, [section]: { ...edits[section], [key]: value } } : withEdit(edits, form.stored, section, key, value);
    // Put back: no longer a change to speak of.
    before = same(was, value) ? withoutKey(before, section, key) : { ...before, [section]: { ...before[section], [key]: was } };
  }
  const touched = (issue: PatchIssue) => changes.some((c) => c.section === issue.section && c.key === issue.key);
  update(username, { edits, before, issues: form.issues.filter((issue) => !touched(issue)) });
  await store(api, username);
}

/** Store what is not stored yet. One request at a time; a change made while
 *  one is out goes in the next. */
export async function store(api: StoreClient, username: string): Promise<void> {
  if (formOf(username).storing) return;
  update(username, { storing: true });
  await holdingStart("Settings", "being stored", () => storeAll(api, username));
}

async function storeAll(api: StoreClient, username: string): Promise<void> {
  let problem: Pick<FormState, "error" | "issues"> = { error: null, issues: [] };
  for (;;) {
    const sent = formOf(username).edits;
    if (listed(sent).length === 0) break;
    try {
      const stored = await api.patchProfile(username, sent);
      update(username, { stored, edits: editsAfter(formOf(username).edits, sent, stored), error: null, issues: [], storedAt: Date.now() });
      profileChanged();
    } catch (reason) {
      const { edits, stored } = formOf(username);
      const left = editsAfter(edits, {}, stored!);
      update(username, { edits: left });
      // Changed or put back meanwhile: that has not been refused.
      if (!same(left, sent)) continue;
      problem = { error: reasonText(reason), issues: reason instanceof ApiError ? patchIssues(reason.detail) : [] };
      break;
    }
  }
  update(username, { ...problem, storing: false });
}

/** Drop what could not be stored. */
export function dropEdits(username: string): void {
  let { before } = formOf(username);
  for (const { section, key } of listed(formOf(username).edits)) {
    if (same(before[section]?.[key], formOf(username).stored?.[section]?.[key])) before = withoutKey(before, section, key);
  }
  update(username, { edits: {}, before, issues: [], error: null });
}

function withoutKey(sections: Sections, section: string, key: string): Sections {
  const { [key]: _, ...others } = sections[section] ?? {};
  const { [section]: __, ...rest } = sections;
  return Object.keys(others).length > 0 ? { ...rest, [section]: others } : rest;
}

export function valueIn(form: FormState, section: string, key: string): unknown {
  const edits = form.edits[section];
  return edits !== undefined && key in edits ? edits[key] : form.stored?.[section]?.[key];
}

/** Read the profile when Settings opens, and follow it. */
export function useProfileForm(api: StoreClient, username: string): FormState {
  useEffect(() => void readProfile(api, username, true), [api, username]);
  return useStorePart(changes, () => formOf(username));
}
