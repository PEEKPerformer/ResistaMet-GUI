// The settings of the next run in a timed mode: what is changed daily in
// sight, the rest under More in groups.

import { useRef, type ReactNode } from "react";
import { SampleField, SettingsStrip } from "../../frame";
import { useRemembered } from "../../components/plot/useRemembered";
import { metaOf, specOf } from "../../lib/fieldOf";
import type { TimedMode } from "../../lib/continuous/reading";
import { startNote } from "../../lib/continuous/startNote";
import { DURATION_KEY } from "../../lib/continuous/words";
import { settingValue } from "../../lib/settingWords";
import type { Blocker } from "../../lib/startBlockers";
import { setSampleName, useUi } from "../../state/ui";
import { FixedField, Key, NumberField, Segmented } from "../../ui";
import { differs, held, Marked, refuses, SettingField, type Settings } from "../shared/SettingField";
import type { Run } from "../shared/useRun";
import { useStartReasons } from "../shared/useStartReasons";
import { KeepAsTest } from "../tests/KeepAsTest";
import { CableNullMeasure, CableNullTag } from "./CableNull";
import { useNulling } from "./useNulling";
import styles from "./continuous.module.css";

/** Each mode's own settings: the source, its limit, and how it measures. */
const KEYS: Record<TimedMode, { source: string; limit: string; range: string }> = {
  resistance: { source: "res_test_current", limit: "res_voltage_compliance", range: "res_auto_range" },
  source_v: { source: "vsource_voltage", limit: "vsource_current_compliance", range: "vsource_current_range_auto" },
  source_i: { source: "isource_current", limit: "isource_voltage_compliance", range: "isource_voltage_range_auto" },
};

interface Props {
  mode: TimedMode;
  run: Run;
  /** The run just finished, whose sample is followed by the next. */
  after: string | null;
}

export function TimedStrip({ mode, run, after }: Props) {
  const { sampleName } = useUi();
  const fields = useRef<HTMLFieldSetElement>(null);
  const [{ open }, setOpen] = useRemembered<{ open: boolean }>("strip more", { open: false });
  const nulling = useNulling(run);
  const blockers = run.blockers(nulling.busy ? [{ text: "The cable null is being measured." }] : []);
  // What a named test has to be told is in the row over this one.
  const focus = (selector: string) => () => (fields.current?.querySelector<HTMLInputElement>(selector) ?? document.querySelector<HTMLInputElement>(`main ${selector}`))?.focus();
  const reasons = useStartReasons(blockers).map((reason, i) => ({ ...reason, onGo: reason.onGo ?? wayTo(blockers[i], focus) }));

  const { source, limit } = KEYS[mode];
  const auto = mode === "resistance" && run.overrides.res_auto_range === true;
  const field = (name: string, figures?: number, digits?: number) => <SettingField mode={mode} name={name} settings={run} figures={figures} digits={digits} />;
  const changed = changedText(mode, run);
  return (
    <SettingsStrip
      reasons={run.commands.waiting("start") ? [{ text: "" }] : reasons}
      note={startNote(run.resolved, Date.now())}
      onStart={() => void run.start()}
      moreOpen={open}
      onMore={() => setOpen({ open: !open })}
      more={
        <fieldset className={styles.more} disabled={run.locked}>
          <Group title="Reading">
            {mode === "resistance" ? field("res_offset_comp") : field(KEYS[mode].range)}
            {field("nplc", 5, 3)}
            {field("auto_zero")}
          </Group>
          <Group title="Averaging">
            {field("filter_enabled")}
            {field("filter_type")}
            {field("filter_count", 4)}
          </Group>
          <Group title="Run">
            {field("stop_on_compliance")}
            {field("aux_log_enabled")}
            <FixedField label="Settle" value={settle(run)} />
          </Group>
          {mode === "resistance" && nulling.offeredHere && !held(run, "res_cable_null") ? (
            <Group title="Cable null">
              <CableNullMeasure nulling={nulling} />
            </Group>
          ) : null}
          {changed.length > 0 ? (
            <div className={styles.changed}>
              <span>
                Not as in the {run.test ? "test" : "profile"}: {changed.join(", ")}
              </span>
              <Key size="small" onClick={run.reset}>
                Reset to {run.test ? "the test" : "profile"}
              </Key>
            </div>
          ) : null}
          {run.test ? null : <KeepAsTest mode={mode} run={run} />}
        </fieldset>
      }
    >
      <fieldset key={run.resets} ref={fields} className={styles.fields} disabled={run.locked}>
        <SampleField value={sampleName} onChange={setSampleName} after={after} />
        {mode === "resistance" && !held(run, "res_auto_range") ? (
          <Marked on={differs(run, "res_auto_range")} from={run.test ? "test" : "profile"}>
            <Segmented
              label="Range"
              options={RANGES}
              value={auto ? "auto" : "fixed"}
              onChange={(value) => run.onChange("res_auto_range", value === "auto")}
            />
          </Marked>
        ) : null}
        {auto ? null : (
          <>
            {field(source, 6)}
            {field(limit, 5, 3)}
          </>
        )}
        {mode === "resistance" ? field("res_measurement_type") : <FixedField label="Leads" value="2-wire" />}
        {field("sampling_rate", 4, 3)}
        {run.test?.definition.ends_after ? null : <StopAfter mode={mode} settings={run} />}
        <CableNullTag nulling={nulling} />
      </fieldset>
    </SettingsStrip>
  );
}

const RANGES = [
  { value: "auto", label: "Auto" },
  { value: "fixed", label: "Fixed" },
] as const;

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={title} className={styles.group}>
      <h3>{title}</h3>
      <div>{children}</div>
    </div>
  );
}

/** Kept in hours, asked in minutes; empty runs until stopped. */
function StopAfter({ mode, settings }: { mode: TimedMode; settings: Settings }) {
  const name = DURATION_KEY[mode];
  if (name === null) return null;
  const hours = settings.overrides[name];
  const { max } = metaOf(mode, name);
  return (
    <Marked on={differs(settings, name)}>
      <NumberField
        label="Stop after"
        unit="min"
        nullable
        placeholder="never"
        figures={6}
        min={0}
        max={max === undefined ? undefined : max * 60}
        value={typeof hours === "number" && hours > 0 ? hours * 60 : null}
        invalid={refuses(settings, name)}
        onChange={(minutes) => settings.onChange(name, (minutes ?? 0) / 60)}
      />
    </Marked>
  );
}

function settle({ profile }: Settings): string {
  const seconds = profile?.settling_time;
  return typeof seconds === "number" ? `${seconds}\u00a0s` : "–";
}

/** Where a blocker can be dealt with: the sample's name, or the number a
 *  field refused. */
function wayTo(blocker: Blocker | undefined, focus: (selector: string) => () => void): (() => void) | undefined {
  if (blocker === undefined) return undefined;
  if (blocker.text === "Name the sample.") return focus("input");
  return /: /.test(blocker.text) ? focus('[aria-invalid="true"]') : undefined;
}

/** Each value that is not the profile's, with the profile's. */
function changedText(mode: TimedMode, settings: Run): string[] {
  const { profile, overrides, changed } = settings;
  if (profile === null || changed === 0) return [];
  return Object.keys(overrides)
    .filter((key) => differs(settings, key))
    .map((key) => `${specOf(mode, key).label.toLowerCase()} (${settingValue(key, profile[key])})`);
}
