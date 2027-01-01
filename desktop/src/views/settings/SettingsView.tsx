// Settings: the instrument first, then what belongs to the operator, then what
// belongs to this PC. A change is stored as it is made (state/profileForm.ts);
// the bar below says so, or why not.

import type { ReactNode } from "react";
import { MODE_FIELDS, MODE_LABEL } from "../../lib/fields";
import { clockTime } from "../../lib/format";
import { MODE_MODEL, type Mode } from "../../generated/settings";
import { SECTION_LABEL, TIMING } from "../../lib/profileFields";
import { listed } from "../../lib/profileEdits";
import { settingName } from "../../lib/settingWords";
import { useRefused } from "../../state/refusedText";
import { showPlace, usePlace, type Place } from "../../state/settingsPlace";
import { setTheme, useUi } from "../../state/ui";
import { Key, Reason, RefusalScopeContext, Segmented } from "../../ui";
import { Stage } from "../shared/Stage";
import { About } from "./About";
import { Agents } from "./Agents";
import { Files } from "./Files";
import { TestList } from "../tests/TestList";
import { Folder } from "./Folder";
import { FormContext, useForm, useNewForm } from "./form";
import { Instrument } from "./Instrument";
import { FieldSection, Section } from "./Section";
import { SelfTest } from "./SelfTest";
import { Sensor } from "./Sensor";
import styles from "./settings.module.css";
import { Version1 } from "./Version1";
import { Voltage } from "./Voltage";

const MODES = Object.keys(MODE_FIELDS) as Mode[];

const nav = (operator: string): { title: string | null; places: Place[] }[] => [
  { title: null, places: ["instrument", "selftest"] },
  { title: `${operator}'s defaults`, places: [...MODES.map((mode): Place => `defaults:${mode}`), "tests"] },
  { title: operator, places: ["timing", "files", "sensor", "voltage"] },
  { title: "This PC", places: ["folder", "agents", "appearance"] },
  { title: "ResistaMet", places: ["version1", "about"] },
];

const modeOf = (place: Place): Mode | null => (place.startsWith("defaults:") ? (place.slice("defaults:".length) as Mode) : null);
const labelOf = (place: Place): string => {
  const mode = modeOf(place);
  return mode === null ? SECTION_LABEL[place as Exclude<Place, `defaults:${Mode}`>] : MODE_LABEL[mode];
};

export function SettingsView() {
  const { username } = useUi();
  // Asked for at launch, over whatever is open; there is nobody to show yet.
  if (username === null) return <Stage>{null}</Stage>;
  return (
    <RefusalScopeContext.Provider value="profile">
      <Settings key={username} username={username} />
    </RefusalScopeContext.Provider>
  );
}

function Settings({ username }: { username: string }) {
  const form = useNewForm(username);
  const place = usePlace();
  return (
    <FormContext.Provider value={form}>
      <Stage strip={<Stored />}>
        <div className={styles.view}>
          <nav className={styles.nav} aria-label="Settings">
            {nav(username).map(({ title, places }) => (
              <div key={title ?? "first"}>
                {title ? <h2>{title}</h2> : null}
                <ul>
                  {places.map((id) => (
                    <li key={id}>
                      <button type="button" aria-current={id === place ? "page" : undefined} onClick={() => showPlace(id)}>
                        {labelOf(id)}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
          <div className={styles.body} key={place}>
            {form.state.stored === null ? <p role="status">{form.state.error ?? "Reading the settings"}</p> : <Place place={place} />}
          </div>
        </div>
      </Stage>
    </FormContext.Provider>
  );
}

function Place({ place }: { place: Place }): ReactNode {
  const mode = modeOf(place);
  if (mode !== null) return <Defaults mode={mode} />;
  switch (place) {
    case "instrument":
      return <Instrument />;
    case "selftest":
      return <SelfTest />;
    case "tests":
      return (
        <Section title="Tests" note="A test is saved from its own screen. Files name the test and the version they were measured with.">
          <TestList />
        </Section>
      );
    case "timing":
      return <FieldSection title="Timing" note="Where a measurement's own screen has the same setting, that one holds for the run." groups={[{ stored: "measurement", model: "InstrumentSettings", specs: TIMING }]} />;
    case "files":
      return <Files />;
    case "sensor":
      return <Sensor />;
    case "voltage":
      return <Voltage />;
    case "folder":
      return <Folder />;
    case "agents":
      return <Agents />;
    case "appearance":
      return <Appearance />;
    case "version1":
      return <Version1 />;
    case "about":
      return <About />;
  }
}

function Defaults({ mode }: { mode: Mode }) {
  return (
    <FieldSection
      title={MODE_LABEL[mode]}
      note="What the screen starts from."
      groups={MODE_FIELDS[mode].map(({ title, fields }) => ({ title, stored: "measurement", model: MODE_MODEL[mode], specs: fields }))}
    />
  );
}

function Appearance() {
  const { theme } = useUi();
  return (
    <Section title="Appearance">
      <Segmented
        label="Theme"
        options={[
          { value: "system", label: "As the system" },
          { value: "light", label: "Light" },
          { value: "dark", label: "Dark" },
        ]}
        value={theme}
        onChange={setTheme}
      />
    </Section>
  );
}

/** Whether what is on the screen is stored, and what is not. */
function Stored() {
  const { state, set, retry, drop } = useForm();
  const refused = useRefused("profile");
  const waiting = listed(state.edits);
  const changed = listed(state.before);
  const failed = state.error !== null && waiting.length > 0;
  return (
    <div className={styles.stored}>
      <div role="status">
        {failed ? (
          <Reason>
            Not stored: {waiting.map(({ key }) => settingName(key)).join("; ")}.{" "}
            {state.issues.length === 0 ? state.error : null}
          </Reason>
        ) : refused.length > 0 ? (
          <Reason>Not stored: {refused.map(({ label, reason }) => `${label}, ${reason.toLowerCase()}`).join("; ")}</Reason>
        ) : state.storedAt !== null ? (
          <p>Stored {clockTime(state.storedAt)}</p>
        ) : (
          <p>Changes are stored as they are made.</p>
        )}
      </div>
      <div className={styles.keys}>
        {failed ? (
          <>
            <Key onClick={drop}>Drop {waiting.length === 1 ? "it" : "them"}</Key>
            {state.issues.length === 0 ? <Key onClick={retry}>Try again</Key> : null}
          </>
        ) : null}
        {changed.length > 1 && !failed ? <Key onClick={() => set(changed)}>Undo all {changed.length} changes</Key> : null}
      </div>
    </div>
  );
}
