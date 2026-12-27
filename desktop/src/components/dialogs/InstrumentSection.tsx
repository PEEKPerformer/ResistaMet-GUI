// Which instrument this computer talks to, and through what. Identify asks
// it who it is before saving; the dialog's Save stores the address unasked,
// for an instrument that is off or not yet connected.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import type { InstrumentInfo, Profile, VisaBackend } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { wiringOf, type Wiring } from "../../lib/profilePatch";
import { setIdentifiedInstrument } from "../../state/session";
import { useUi } from "../../state/ui";
import { Button, Field, Input, Notice, Select } from "../ui";
import styles from "./dialogs.module.css";

/** The VISA implementations the backend understands (visa_backend.py). */
const VISA_LIBRARIES: { value: string; label: string }[] = [
  { value: "", label: "Automatic" },
  { value: "@ivi", label: "Vendor VISA (NI-VISA)" },
  { value: "@py", label: "pyvisa-py" },
];

function describeBackend(backend: VisaBackend): string {
  const name = backend.kind === "ivi" ? "vendor VISA" : backend.kind === "py" ? "pyvisa-py" : "unknown backend";
  const version = backend.version ? ` ${backend.version}` : "";
  const library = backend.kind === "ivi" && backend.library ? ` (${backend.library})` : "";
  return `${name}${version}${library}`;
}

interface Props {
  /** The measurement section being edited. */
  measurement: Record<string, unknown>;
  set: (key: keyof Wiring, value: string) => void;
  running: boolean;
  /** An instrument answered on `wiring`, which is stored now. */
  onIdentified: (stored: Profile, wiring: Wiring) => void;
}

/** Scan and Identify touch the bus, so they are refused while a run holds it
 *  and the backend says so. */
export function InstrumentSection({ measurement, set, running, onIdentified }: Props) {
  const api = useApi();
  const ui = useUi();
  const wiring = wiringOf(measurement);
  const { gpib_address: address, visa_library: library, gpib_interface: gpibInterface } = wiring;
  const [openInterface, setOpenInterface] = useState<string | null>(null);
  const [resources, setResources] = useState<string[] | null>(null);
  const [backend, setBackend] = useState<VisaBackend | null>(null);
  const [info, setInfo] = useState<InstrumentInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };

  const scan = async () => {
    const reply = await api.resources(library, gpibInterface);
    setResources(reply.resources);
    setBackend(reply.backend);
    setOpenInterface(reply.gpib_interface);
  };

  const identify = async () => {
    if (!ui.username) return;
    const identified = await api.identify(address, library, gpibInterface);
    setInfo(identified);
    setIdentifiedInstrument(identified);
    onIdentified(await api.patchProfile(ui.username, { measurement: { ...wiring } }), wiring);
  };

  return (
    <>
      <Field
        label="VISA backend"
        hint="Automatic takes the vendor library when installed. Choose pyvisa-py for a Prologix adapter, a serial link, or the NI USB adapter on a Mac."
        stacked
      >
        <Select value={library} onChange={(e) => set("visa_library", e.target.value)} disabled={running}>
          {VISA_LIBRARIES.map((choice) => (
            <option key={choice.value} value={choice.value}>
              {choice.label}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        label="GPIB interface (Prologix)"
        hint="pyvisa-py only. PRLGX-ASRL::/dev/cu.usbserial-…::INTFC, PRLGX-ASRL::5::INTFC (COM5), PRLGX-TCPIP::host::INTFC."
        stacked
      >
        <Input
          className="mono"
          value={String(measurement.gpib_interface ?? "")}
          onChange={(e) => set("gpib_interface", e.target.value.trim())}
          disabled={running}
        />
      </Field>
      <Field label="Address" hint="Machine-local: saved for this PC, not carried with the profile." stacked>
        <div className={styles.addressRow}>
          <Input className="mono" value={String(measurement.gpib_address ?? "")} onChange={(e) => set("gpib_address", e.target.value.trim())} disabled={running} list="visa-resources" />
          <datalist id="visa-resources">{(resources ?? []).map((r) => <option key={r} value={r} />)}</datalist>
          <Button disabled={busy || running} onClick={() => void run(scan)}>
            Scan
          </Button>
          <Button disabled={busy || running || address === ""} onClick={() => void run(identify)}>
            Identify & save
          </Button>
        </div>
      </Field>
      {backend ? <div className={styles.muted}>Answered by {describeBackend(backend)}.</div> : null}
      {openInterface ? <div className={styles.muted}>Interface {openInterface} open; instruments behind it are not listed.</div> : null}
      {resources !== null && resources.length === 0 ? <div className={styles.muted}>VISA sees no resources.</div> : null}
      {info ? (
        <div className={styles.instrumentInfo}>
          <div>
            <strong>Keithley {info.model ?? "?"}</strong>
          </div>
          <div className="mono">{info.idn}</div>
          {info.max_source_v !== null ? (
            <div className={styles.muted}>
              max {info.max_source_v} V · {info.max_source_i} A · {info.max_power_w} W
            </div>
          ) : null}
        </div>
      ) : null}
      {error ? <Notice tone="danger">{error}</Notice> : null}
    </>
  );
}
