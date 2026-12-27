// Bringing in a version 1 config.json: point at it, see what each operator
// would get and what stays behind and why, choose, done. The backend reads
// the file and never writes to it.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import type { ImportOffer, ImportResult, OfferedOperator, OperatorChoice } from "../../generated/session";
import { settingName, settingPlace, settingValue } from "../../lib/settingWords";
import { invokeShell, inTauri } from "../../shell/tauri";
import { profileChanged } from "../../state/profileRevision";
import { Key, Notice, Segmented, Switch, Table, TextField } from "../../ui";
import { useKept } from "./form";
import { Group, Section } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

export function Version1() {
  return (
    <Section title="Version 1 settings" note="The config.json beside the old program has its operators and their settings. The file is read, not changed.">
      <Import />
    </Section>
  );
}

const KEEP_ADDRESS = "";

export function Import({ onDone }: { onDone?: ((result: ImportResult) => void) | undefined }) {
  const api = useApi();
  const [path, setPath] = useKept("version 1 file", "");
  const [offer, setOffer] = useState<ImportOffer | null>(null);
  const [picked, setPicked] = useState<Record<string, OperatorChoice>>({});
  const [address, setAddress] = useState(KEEP_ADDRESS);
  const [result, setResult] = useState<ImportResult | null>(null);
  const { busy, error, ask } = useAsk<"browse" | "look" | "store">();

  const look = (file: string) =>
    ask("look", async () => {
      setResult(null);
      setOffer(null);
      const next = await api.importPreview(file.trim());
      setOffer(next);
      // Those who are not here yet are what somebody comes for. One who is
      // here has settings of their own, which nobody has asked to replace.
      setPicked(Object.fromEntries(next.operators.filter((o) => !o.exists).map((o) => [o.name, { name: o.name, action: "add", data_directory: o.data_directory !== null }])));
      setAddress(KEEP_ADDRESS);
    });
  const browse = () =>
    ask("browse", async () => {
      const file = await invokeShell<string | null>("pick_settings_file");
      if (file === null) return;
      setPath(file);
      await look(file);
    });
  const choices = Object.values(picked);
  const store = () =>
    ask("store", async () => {
      const stored = await api.importSettings({ path: offer!.path, sha256: offer!.sha256, operators: choices, address: address === KEEP_ADDRESS ? null : address });
      setResult(stored);
      setOffer(null);
      profileChanged();
      onDone?.(stored);
    });

  const pick = (operator: OfferedOperator, on: boolean) => {
    const { [operator.name]: _, ...others } = picked;
    setPicked(on ? { ...others, [operator.name]: { name: operator.name, action: operator.exists ? "overwrite" : "add", data_directory: operator.data_directory !== null } } : others);
  };

  return (
    <div className={styles.stack}>
      <div className={styles.line}>
        <TextField label="config.json of version 1" figures={44} placeholder="C:\ResistaMet\config.json" value={path} onChange={setPath} disabled={busy !== null} />
        {inTauri() ? (
          <Key disabled={busy !== null} onClick={() => void browse()}>
            Browse
          </Key>
        ) : null}
        <Key kind={offer ? "plain" : "primary"} disabled={busy !== null || path.trim() === ""} onClick={() => void look(path)}>
          {busy === "look" ? "Reading" : "Show what is in it"}
        </Key>
      </div>
      {error ? (
        <Notice tone="attention" title="Nothing was brought in">
          <p>{error}</p>
        </Notice>
      ) : null}
      {result ? (
        <Notice tone="attention" title={result.operators.length > 0 ? `Brought in: ${result.operators.join(", ")}` : "Brought in"}>
          {result.address ? <p>The instrument's address is {result.address} now.</p> : null}
          {result.backups.length > 0 ? <p>The settings as they were: {result.backups.join(", ")}</p> : null}
        </Notice>
      ) : null}
      {offer ? (
        <>
          <Group title="Operators">
            {offer.operators.length === 0 ? <p>The file names none.</p> : null}
            {offer.operators.map((operator) => (
              <Operator key={operator.name} operator={operator} choice={picked[operator.name] ?? null} onPick={(on) => pick(operator, on)} onFolder={(on) => setPicked({ ...picked, [operator.name]: { ...picked[operator.name]!, data_directory: on } })} />
            ))}
          </Group>
          {offer.addresses.length > 0 ? (
            <Group title="Address of the instrument">
              <Segmented
                label={`Now ${offer.current_address}`}
                options={[
                  { value: KEEP_ADDRESS, label: "Leave it" },
                  ...offer.addresses
                    .filter((found, at, all) => found.address !== offer.current_address && all.findIndex((other) => other.address === found.address) === at)
                    .map((found) => ({ value: found.address, label: `${found.address}${found.this_computer ? ", set on this PC" : found.computer ? `, set on ${found.computer}` : ""}` })),
                ]}
                value={address}
                onChange={setAddress}
              />
            </Group>
          ) : null}
          {offer.left_out.length > 0 ? (
            <Group title="Stays behind">
              <Table
                label="What is not brought in"
                columns={[
                  { id: "what", head: "Setting", text: true, cell: (row) => settingName(row.setting) },
                  { id: "value", head: "Value", text: true, cell: (row) => settingValue(row.setting, row.value) },
                  { id: "whose", head: "Of", text: true, cell: (row) => row.operators.join(", ") },
                  { id: "why", head: "Why", text: true, cell: (row) => <span className={styles.why}>{row.reason}</span> },
                ]}
                rows={offer.left_out}
                rowKey={(row) => `${row.setting} ${row.operators.join()} ${row.reason}`}
              />
            </Group>
          ) : null}
          <div className={styles.line}>
            <Key kind="primary" disabled={busy !== null || (choices.length === 0 && address === KEEP_ADDRESS)} onClick={() => void store()}>
              {busy === "store" ? "Bringing in" : choices.length === 0 ? "Bring in the address" : `Bring in ${choices.map((c) => c.name).join(", ")}`}
            </Key>
          </div>
        </>
      ) : null}
    </div>
  );
}

function Operator({ operator, choice, onPick, onFolder }: { operator: OfferedOperator; choice: OperatorChoice | null; onPick: (on: boolean) => void; onFolder: (on: boolean) => void }) {
  const [open, setOpen] = useState(false);
  // The old window's plot colours come along for it; nothing here shows them.
  const shown = operator.settings.filter((setting) => settingPlace(setting.key) !== null);
  const changes = shown.filter((setting) => JSON.stringify(setting.value) !== JSON.stringify(setting.current));
  return (
    <div className={styles.operator}>
      <div className={styles.line}>
        <Switch label={operator.exists ? `${operator.name}, replacing the settings here` : operator.name} checked={choice !== null} onChange={onPick} />
        <Key size="small" aria-expanded={open} aria-label={`Settings of ${operator.name}`} disabled={changes.length === 0} onClick={() => setOpen(!open)}>
          {changes.length === 0 ? "All as the defaults" : `${changes.length} ${changes.length === 1 ? "setting" : "settings"} differ`}
        </Key>
      </div>
      {operator.data_directory !== null && choice !== null ? <Switch label={`Keep saving in ${operator.data_directory}`} checked={choice.data_directory === true} onChange={onFolder} /> : null}
      {open ? (
        <Table
          label={`What ${operator.name} would get`}
          columns={[
            { id: "place", head: "Where", text: true, cell: (row) => settingPlace(row.key)?.place },
            { id: "what", head: "Setting", text: true, cell: (row) => settingPlace(row.key)?.label },
            { id: "now", head: operator.exists ? "Here now" : "Default here", cell: (row) => settingValue(row.key, row.current) },
            { id: "then", head: "Brought in", cell: (row) => settingValue(row.key, row.value) },
          ]}
          rows={changes}
          rowKey={(row) => `${row.section}.${row.key}`}
        />
      ) : null}
    </div>
  );
}
