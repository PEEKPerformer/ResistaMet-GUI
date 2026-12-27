// The strip before a spot: the film, its size and thickness and the current,
// everything else under More, and Start with the number of the spot.

import { useState, type Ref } from "react";
import { SampleField, SettingsStrip } from "../../frame";
import { FIELD_META } from "../../generated/settings";
import { FOUR_POINT_FIELDS, MODE_TIMING } from "../../lib/fields";
import { SIZE_KEYS, isComplete } from "../../lib/map/sampleSize";
import { hazardNote, rateNote } from "../../lib/continuous/startNote";
import { setSampleName, useUi } from "../../state/ui";
import { Key, NumberField } from "../../ui";
import { Marked, SettingField, differs, held, type Settings } from "../shared/SettingField";
import { useStartReasons } from "../shared/useStartReasons";
import { KeepAsTest } from "../tests/KeepAsTest";
import { SizeFields } from "./SizeFields";
import type { FourPoint } from "./useFourPoint";
import styles from "./fourPoint.module.css";

const BOUNDS = FIELD_META.FourPointSettings ?? {};

/** What F84 has no use for: shown only where the rows use it. */
const K_ONLY = new Set(["fpp_k_factor", "fpp_alpha", "fpp_model"]);

/** What the strip's values were before anybody changed one. */
const startedFrom = ({ test }: Pick<Settings, "test">) => (test ? "test" : "profile");

export function SpotStrip({ fp, ref }: { fp: FourPoint; ref: Ref<HTMLDivElement> }) {
  const { run, size, index, state } = fp;
  const { sampleName } = useUi();
  const [more, setMore] = useState(false);
  return (
    <div ref={ref} className={styles.strip}>
      <SettingsStrip
        startLabel={state.redo ? `Redo spot ${index}` : `Start spot ${index}`}
        reasons={useStartReasons(fp.blockers)}
        note={hazardNote(run.resolved, Date.now()) ?? undefined}
        onStart={fp.start}
        more={<More fp={fp} />}
        moreOpen={more}
        onMore={() => setMore(!more)}
      >
        <SampleField value={sampleName} onChange={setSampleName} />
        <Marked on={SIZE_KEYS.some((key) => differs(run, key))} from={startedFrom(run)}>
          <div className={styles.size}>
            <SizeFields size={size} onSize={fp.onSize} invalid={!isComplete(size)} />
          </div>
        </Marked>
        <Thickness settings={run} />
        <SettingField mode="four_point" name="fpp_current" settings={run} figures={5} />
      </SettingsStrip>
    </div>
  );
}

function More({ fp }: { fp: FourPoint }) {
  const { run, check } = fp;
  const f84 = check.answer?.correction.method === "f84";
  const from = startedFrom(run);
  const groups = FOUR_POINT_FIELDS.filter(({ title }) => title !== "Film").map((group) => ({
    title: group.title,
    keys: group.fields.map(({ key }) => key as string).filter((key) => key !== "fpp_current" && !held(run, key) && !(f84 && K_ONLY.has(key))),
  }));
  return (
    <div className={styles.more}>
      {[...groups, { title: "Reading", keys: MODE_TIMING.four_point as string[] }].map(({ title, keys }) => (
        <section key={title} className={styles.group}>
          <h3>{title}</h3>
          <div>
            {keys.map((key) =>
              key === "fpp_spacing_cm" ? (
                <TipSpacing key={key} settings={run} />
              ) : (
                <SettingField key={key} mode="four_point" name={key} settings={run} figures={5} />
              ),
            )}
            {title === "Reading" && rateNote(run.resolved) ? <p className={styles.unused}>{rateNote(run.resolved)}</p> : null}
            {title === "Correction" && f84 ? <p className={styles.unused}>F84 uses no K, α or model.</p> : null}
          </div>
        </section>
      ))}
      <p className={styles.changed}>
        {run.changed === 0 ? `As in the ${from}.` : `${run.changed} ${run.changed === 1 ? "value differs" : "values differ"} from the ${from}.`}
        {run.changed > 0 ? (
          <Key size="small" onClick={run.reset}>
            Back to the {from}
          </Key>
        ) : null}
      </p>
      {run.test ? null : <KeepAsTest mode="four_point" run={run} />}
    </div>
  );
}

/** Stored as 0 where it is not known, which reads as a thickness of nothing. */
function Thickness({ settings }: { settings: Settings }) {
  const um = settings.overrides.fpp_thickness_um;
  return (
    <Marked on={differs(settings, "fpp_thickness_um")} from={startedFrom(settings)}>
      <NumberField
        label="Thickness"
        unit="µm"
        value={typeof um === "number" && um > 0 ? um : null}
        min={0}
        max={BOUNDS.fpp_thickness_um?.max}
        nullable
        figures={6}
        digits={4}
        placeholder="none"
        onChange={(value) => settings.onChange("fpp_thickness_um", value ?? 0)}
      />
    </Marked>
  );
}

/** Stored in cm, sold and written in mm. */
function TipSpacing({ settings }: { settings: Settings }) {
  const cm = settings.overrides.fpp_spacing_cm;
  const { min = 0.001, max = 5 } = (BOUNDS.fpp_spacing_cm ?? {});
  return (
    <Marked on={differs(settings, "fpp_spacing_cm")} from={startedFrom(settings)}>
      <NumberField
        label="Tip spacing"
        unit="mm"
        value={typeof cm === "number" ? Number((cm * 10).toPrecision(12)) : null}
        min={min * 10}
        max={max * 10}
        figures={5}
        onChange={(mm) => mm !== null && settings.onChange("fpp_spacing_cm", Number((mm / 10).toPrecision(12)))}
      />
    </Marked>
  );
}
