// The values on a screen, kept as a test of one's own or the lab's. From a
// test's screen it is a copy with the changes, or the next version of a test
// that was saved before. On a mode's screen the key is under More.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import type { Mode } from "../../generated/settings";
import type { SaveTest } from "../../generated/tests";
import { reasonText } from "../../lib/apiError";
import { MODE_LABEL } from "../../lib/fields";
import { broughtBy, inputsOf } from "../../lib/namedTest";
import { same, type Overrides } from "../../lib/overridesModel";
import { resetOverrides } from "../../state/overrides";
import { readTests, useTests } from "../../state/tests";
import { getUi, goOnTo, useUi } from "../../state/ui";
import { Dialog, Key, Reason, Segmented, TextField } from "../../ui";
import type { Run } from "../shared/useRun";
import styles from "./tests.module.css";

export function KeepAsTest({ mode, run }: { mode: Mode; run: Run }) {
  const [open, setOpen] = useState(false);
  const { username } = useUi();
  if (username === null) return null;
  return (
    <div className={styles.saveKey}>
      <Key onClick={() => setOpen(true)}>Save as a test</Key>
      {open ? <Keep mode={mode} run={run} username={username} onClose={() => setOpen(false)} /> : null}
    </div>
  );
}

const WHOSE = [
  { value: "own", label: "Mine" },
  { value: "shared", label: "Everyone's" },
] as const;

function Keep({ mode, run, username, onClose }: { mode: Mode; run: Run; username: string; onClose: () => void }) {
  const api = useApi();
  const { list } = useTests();
  const { test } = run;
  const saved = test !== null && test.listed.scope !== "built-in" ? test.listed : null;
  const [title, setTitle] = useState(saved?.definition.title ?? "");
  const [whose, setWhose] = useState<"own" | "shared">(saved?.scope === "shared" ? "shared" : "own");
  const [why, setWhy] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const departs = Object.entries(test?.definition.fixed ?? {}).some(([key, fixed]) => !same(run.overrides[key], fixed?.value));
  const again = saved !== null && title.trim() === saved.definition.title && (whose === "shared") === (saved.scope === "shared");

  const keep = async () => {
    const from = getUi();
    setBusy(true);
    setProblem(null);
    try {
      const kept = await api.saveTest({ username, title: title.trim(), shared: whose === "shared", why: why.trim(), ...contents(mode, run, list?.never_held ?? {}) });
      const { definition } = kept;
      // The changes are the saved test's now, and no longer on top of this one.
      if (test) {
        resetOverrides(run.tab, Object.keys(run.overrides), { ...run.profile, ...(again && broughtBy(definition)) }, username);
        resetOverrides(`${run.tab} inputs`, [], {}, username);
      }
      await readTests(api, username);
      onClose();
      goOnTo(`test:${definition.id}`, from);
    } catch (reason) {
      setProblem(reasonText(reason));
      setBusy(false);
    }
  };
  return (
    <Dialog
      title="Save as a test"
      onClose={onClose}
      actions={
        <Key kind="primary" disabled={busy || title.trim() === ""} onClick={() => void keep()}>
          {again ? `Save as version ${saved.definition.version + 1}` : "Save"}
        </Key>
      }
    >
      <div className={styles.keep}>
        <p>{test ? `${test.definition.title}, with the values on this screen.` : `${MODE_LABEL[mode]}, with the values on this screen.`}</p>
        <TextField label="Name" figures={34} value={title} onChange={setTitle} />
        <Segmented label="Whose" options={WHOSE} value={whose} onChange={setWhose} />
        {departs ? <TextField label="Why it differs" figures={34} placeholder="written beside each changed setting" value={why} onChange={setWhy} /> : null}
        {problem ? <Reason>{problem}</Reason> : null}
      </div>
    </Dialog>
  );
}

/** Of a test, what was changed; of a mode, every value a test may hold. */
function contents(mode: Mode, { test, overrides, profile }: Run, neverHeld: Record<string, unknown>): Pick<SaveTest, "based_on" | "mode" | "settings" | "inputs"> {
  const start: Overrides = test && profile ? profile : {};
  const settings = Object.fromEntries(
    Object.entries(overrides).filter(
      // A lead resistance is of the day it was measured.
      ([key, value]) => value !== null && !(key in neverHeld) && key !== "res_cable_null" && !(key in start && same(value, start[key])),
    ),
  ) as NonNullable<SaveTest["settings"]>;
  if (test === null) return { mode, settings };
  const { id, version } = test.definition;
  const own = inputsOf(test.definition, {});
  return { based_on: { id, version }, settings, inputs: Object.fromEntries(Object.entries(test.inputs).filter(([name, value]) => !same(value, own[name]))) };
}
