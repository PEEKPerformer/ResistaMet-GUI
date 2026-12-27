// Profile settings: the knobs that live with the operator rather than on a
// tab. Save sends PATCH /profiles/{user} the keys that were edited and no
// others, so the backend's validation is the only validation.
//
// The instrument's address and backend are this computer's, not the profile's:
// the same operator's profile on another PC has a different bus. They are
// edited and saved here like the rest; Identify saves them too, once the
// instrument has answered.
//
// Edits are dropped only by Discard. Escape, the X and a click outside close
// a dialog without edits, and otherwise point at Save and Discard.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import { FIELD_META } from "../../generated/settings";
import { agentAccessNote } from "../../lib/agentAccess";
import { ApiError, type Issue, type Profile } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { dataDirectoryHint } from "../../lib/dataFolder";
import type { FieldSpec } from "../../lib/fields";
import { placeInSettings } from "../../lib/issueText";
import { AGENT_LIMITS, ALLOW_AGENTS, AUX, FILES, OUTPUT, SAFETY, SECTIONS, TIMING, type Section } from "../../lib/profileFields";
import { patchIssues, type PatchIssue } from "../../lib/patchIssues";
import { changesWiring, overlaid, profilePatch, sameWiring, withWiring, type Wiring } from "../../lib/profilePatch";
import { timedSilenceEnd, UNSILENCED } from "../../lib/safetySilence";
import { useDataFolder } from "../../state/dataFolder";
import { profileChanged } from "../../state/profileRevision";
import { useRefused } from "../../state/refusedText";
import { useSession } from "../../state/session";
import { setTheme, useUi } from "../../state/ui";
import { ErrorBoundary } from "../ErrorBoundary";
import { FieldRow } from "../forms/SettingsForm";
import { Button, Dialog, Field, Notice, Select } from "../ui";
import { DataFolderDialog } from "./DataFolderDialog";
import { InstrumentSection } from "./InstrumentSection";
import styles from "./dialogs.module.css";

interface Props {
  onClose: () => void;
}

/** The profile being edited, as the sections use it. */
interface ProfileForm {
  draft: Profile;
  set: (section: string, key: string, value: unknown) => void;
  issueFor: (section: string, key: string) => Issue | undefined;
  disabled: boolean;
}

export function SettingsDialog({ onClose }: Props) {
  const api = useApi();
  const ui = useUi();
  const session = useSession();
  const [section, setSection] = useState<Section>("timing");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [draft, setDraft] = useState<Profile>({});
  const [error, setError] = useState<string | null>(null);
  /** What the backend refused in the last Save, shown at the fields. */
  const [issues, setIssues] = useState<PatchIssue[]>([]);
  const [saving, setSaving] = useState(false);
  /** What the last Save has to say, until the next edit. */
  const [note, setNote] = useState<string | null>(null);
  /** Somebody tried to leave with edits. */
  const [leaving, setLeaving] = useState(false);
  /** The wiring an instrument answered on while this dialog was open. */
  const verified = useRef<Wiring | null>(null);
  /** Whether agent access is in force; null until GET /agents answers, or
   *  when it did not. */
  const [agentsEnabled, setAgentsEnabled] = useState<boolean | null>(null);
  /** The shell's data folder; null in a plain browser. */
  const dataFolder = useDataFolder();
  const [changingFolder, setChangingFolder] = useState(false);
  /** Where the stored data directory resolves, as the backend has it. */
  const [dataRoot, setDataRoot] = useState<string | null>(null);

  const running = session.status !== null && session.status.state !== "idle";

  useEffect(() => {
    if (!ui.username) return;
    api
      .profile(ui.username)
      .then((p) => {
        setProfile(p);
        setDraft(structuredClone(p));
      })
      .catch((e: unknown) => setError(reasonText(e)));
  }, [api, ui.username]);

  // After every load and Save: the stored directory, or the folder under it,
  // may have changed.
  useEffect(() => {
    if (!ui.username || profile === null) return;
    let stale = false;
    api
      .resultsDirectory(ui.username)
      .then((reply) => {
        if (!stale) setDataRoot(reply.root);
      })
      .catch(() => {
        if (!stale) setDataRoot(null);
      });
    return () => {
      stale = true;
    };
  }, [api, ui.username, profile, dataFolder]);

  const readAgentAccess = useCallback(() => {
    api
      .agents()
      .then((reply) => setAgentsEnabled(reply.enabled))
      .catch(() => setAgentsEnabled(null));
  }, [api]);
  useEffect(readAgentAccess, [readAgentAccess]);

  const patch = useMemo(() => (profile ? profilePatch(profile, draft) : {}), [draft, profile]);
  const edited = Object.keys(patch).length;
  const refused = useRefused("profile");
  const dirty = edited > 0 || refused.length > 0;

  const form: ProfileForm = {
    draft,
    disabled: running,
    set: (sectionName, key, value) => {
      setDraft((d) => ({ ...d, [sectionName]: { ...(d[sectionName] ?? {}), [key]: value } }));
      setIssues((all) => all.filter((i) => !(i.section === sectionName && i.key === key)));
      setNote(null);
    },
    issueFor: (sectionName, key) => {
      const found = issues.find((i) => i.section === sectionName && i.key === key);
      return found ? { key, message: found.message, severity: "error" } : undefined;
    },
  };

  /** What was stored is the profile now; edits made since stay edits. */
  const stored = (updated: Profile, sent: Profile) => {
    setProfile(updated);
    setDraft((now) => overlaid(updated, profilePatch(sent, now)));
    setLeaving(false);
    profileChanged();
  };

  const save = async () => {
    if (!ui.username) return;
    const sent = draft;
    setSaving(true);
    setError(null);
    setIssues([]);
    try {
      const updated = await api.patchProfile(ui.username, patch);
      stored(updated, sent);
      if (patch.measurement && ALLOW_AGENTS.key in patch.measurement) readAgentAccess();
      const unasked = changesWiring(patch) && !sameWiring(updated, verified.current);
      setNote(unasked ? "Saved. Not verified: no instrument was asked at this address." : "Saved");
    } catch (e) {
      const found = e instanceof ApiError ? patchIssues(e.detail) : [];
      setIssues(found);
      // Nothing was stored. The fields may be in a section that is not open.
      setError(found.length > 0 ? `Not saved: ${found.map((i) => placeInSettings(i.key) ?? i.key).join(", ")}` : reasonText(e));
    } finally {
      setSaving(false);
    }
  };

  // Identify stored the wiring: edits waiting in other sections stay as they are.
  const onIdentified = (updated: Profile, wiring: Wiring) => {
    verified.current = wiring;
    setProfile((p) => (p ? withWiring(p, updated) : updated));
    setDraft((d) => withWiring(d, updated));
    setNote("Saved");
    profileChanged();
  };

  const measurement = draft.measurement ?? {};
  // Under "Data directory": where its value actually lands.
  const directoryOf = (p: Profile | null) => String(p?.file?.["data_directory"] ?? "");
  const directoryHint = dataDirectoryHint(directoryOf(draft), directoryOf(profile), dataRoot, dataFolder?.folder ?? null);
  const agentNote = agentAccessNote(profile?.measurement?.[ALLOW_AGENTS.key], agentsEnabled);

  return (
    <Dialog
      title={`Settings — ${ui.username ?? ""}`}
      size="lg"
      onClose={dirty ? () => setLeaving(true) : onClose}
      footer={
        <>
          {refused.length > 0 ? (
            <span className={styles.refusedNote}>Save is off. {refused.map((r) => `${r.label}: ${r.reason}`).join("; ")}</span>
          ) : dirty && leaving ? (
            <span className={styles.refusedNote}>Unsaved edits: save or discard them.</span>
          ) : note ? (
            <span className={styles.savedNote} data-tone={note === "Saved" ? undefined : "warn"}>{note}</span>
          ) : null}
          <Button variant="ghost" onClick={onClose}>
            {dirty ? "Discard" : "Close"}
          </Button>
          <Button variant="primary" disabled={saving || edited === 0 || refused.length > 0} onClick={() => void save()}>
            Save {edited > 0 ? `(${edited})` : ""}
          </Button>
        </>
      }
    >
      <div className={styles.settingsLayout}>
        <nav className={styles.settingsNav}>
          {SECTIONS.map((s) => (
            <button
              key={s.id}
              type="button"
              className={styles.settingsNavItem}
              aria-current={section === s.id ? "page" : undefined}
              onClick={() => setSection(s.id)}
            >
              {s.label}
            </button>
          ))}
        </nav>
        <div className={styles.settingsBody}>
          <ErrorBoundary scope="the settings dialog" onDismiss={onClose} key={section}>
            {error ? <Notice tone="danger">{error}</Notice> : null}
            {profile === null && !error ? <div className={styles.muted}>Loading…</div> : null}

            {profile && section === "timing" ? <Fields form={form} section="measurement" model="InstrumentSettings" specs={TIMING} /> : null}

            {profile && section === "instrument" ? (
              <InstrumentSection measurement={measurement} set={(key, value) => form.set("measurement", key, value)} running={running} onIdentified={onIdentified} />
            ) : null}

            {profile && section === "aux" ? <Fields form={form} section="measurement" model="AuxSensorSettings" specs={AUX} /> : null}

            {profile && section === "safety" ? (
              <>
                <Fields form={form} section="measurement" model="SafetySettings" specs={SAFETY} />
                <TimedSilence
                  measurement={measurement}
                  disabled={running}
                  onClear={() => {
                    for (const [key, value] of Object.entries(UNSILENCED)) form.set("measurement", key, value);
                  }}
                />
              </>
            ) : null}

            {profile && section === "agents" ? (
              <>
                {/* Not held by a run: a person must be able to turn agents
                    out while one is running something. */}
                <Fields form={{ ...form, disabled: false }} section="measurement" model="InstrumentSettings" specs={[ALLOW_AGENTS]} />
                {agentNote ? <div className={styles.muted}>{agentNote}</div> : null}
                <div className={styles.subhead}>Limits on agent-started runs</div>
                <Fields form={form} section="agent_limits" model="AgentLimitSettings" specs={AGENT_LIMITS} />
              </>
            ) : null}

            {profile && section === "files" ? (
              <>
                {dataFolder?.managed ? (
                  <Field label="Data folder" stacked>
                    <div className={styles.folderRow}>
                      <span className="mono">{dataFolder.folder}</span>
                      <Button disabled={running || dirty} title={dirty ? "Save the edits first" : undefined} onClick={() => setChangingFolder(true)}>
                        Change…
                      </Button>
                    </div>
                  </Field>
                ) : null}
                {changingFolder && dataFolder ? <DataFolderDialog state={dataFolder} onClose={() => setChangingFolder(false)} /> : null}
                <Fields
                  form={form}
                  section="file"
                  model="FileSettings"
                  specs={FILES.map((spec) => (spec.key === "data_directory" && directoryHint !== null ? { ...spec, hint: directoryHint } : spec))}
                />
                <div className={styles.subhead}>Output</div>
                <Fields form={form} section="output" model="OutputSettings" specs={OUTPUT} />
              </>
            ) : null}

            {section === "display" ? (
              <Field label="Theme" hint="Stored on this computer, not in the profile.">
                <Select value={ui.theme} onChange={(e) => setTheme(e.target.value as typeof ui.theme)}>
                  <option value="dark">Dark</option>
                  <option value="light">Light</option>
                  <option value="system">Follow system</option>
                </Select>
              </Field>
            ) : null}
          </ErrorBoundary>
        </div>
      </div>
    </Dialog>
  );
}

/** One row per setting of a profile section, described by its model. */
function Fields({ form, section, model, specs }: { form: ProfileForm; section: string; model: string; specs: FieldSpec[] }) {
  return specs.map((spec) => (
    <FieldRow
      key={spec.key}
      spec={spec}
      meta={FIELD_META[model]?.[spec.key] ?? {}}
      value={form.draft[section]?.[spec.key]}
      onChange={(value) => form.set(section, spec.key, value)}
      issue={form.issueFor(section, spec.key)}
      disabled={form.disabled}
    />
  ));
}

/** A timed silence in force, from a prompt answered "for 7 days". Clear
 *  edits the draft like the switch above it, and Save stores it. */
function TimedSilence({
  measurement,
  disabled,
  onClear,
}: {
  measurement: Record<string, unknown>;
  disabled: boolean;
  onClear: () => void;
}) {
  const end = timedSilenceEnd(measurement, Date.now());
  if (end === null) return null;
  return (
    <Field label={`Silenced until ${end.toLocaleString()}`}>
      <Button size="sm" disabled={disabled} onClick={onClear}>
        Clear
      </Button>
    </Field>
  );
}
