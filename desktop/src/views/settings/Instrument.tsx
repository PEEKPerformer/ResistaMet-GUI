// The instrument on this PC: what answered, or what is in the way.
//
// The address is this computer's, not the operator's. It is stored when
// something has answered at it. For an instrument that is switched off it can
// be stored unasked, and is called that for as long as nothing has answered.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import { useKept } from "../../components/plot/useRemembered";
import type { Mode } from "../../generated/settings";
import { MODE_LABEL } from "../../lib/fields";
import { WIRING } from "../../lib/profileFields";
import { sideOf, terminalsOf } from "../../lib/terminals";
import { ApiError, reasonText } from "../../lib/apiError";
import { Drawing, type Draw } from "../../frame";
import type { InstrumentInfo, ScanReply, VisaBackend } from "../../generated/session";
import { Plane } from "../../instrument/plane/Plane";
import { calibratedOn, identityOf } from "../../lib/idn";
import { same } from "../../lib/overridesModel";
import { wiringOf, type Wiring } from "../../lib/profileEdits";
import { formatEngineering } from "../../lib/format";
import { usedElsewhere } from "../../lib/runState";
import { askInstrument, forgetInstrumentAsk, mayAskAtStart, useInstrumentAsk } from "../../state/instrumentAsk";
import { holdingStart } from "../../state/refusedText";
import { useSession } from "../../state/session";
import { Key, Notice, Reason, Segmented, TextField } from "../../ui";
import { useForm } from "./form";
import { InTheWay } from "./InTheWay";
import { Fact, Group, Section } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

const VISA = Object.entries(WIRING.find((spec) => spec.key === "visa_library")!.options!).map(([value, label]) => ({ value, label }));
const isSerial = (address: string) => address.toUpperCase().startsWith("ASRL");

export function Instrument() {
  const api = useApi();
  const { status, instrument } = useSession();
  const { state, set } = useForm();
  const [typed, setTyped] = useKept<Partial<Wiring>>("wiring", {});
  const [more, setMore] = useState(false);
  const [found, setFound] = useState<ScanReply | null>(null);
  const own = useAsk<"scan" | "practice">();
  const last = useInstrumentAsk();

  const stored = wiringOf(state.stored?.measurement);
  const wiring: Wiring = { ...stored, ...typed };
  const changed = !same(wiring, stored);
  const simulated = status?.simulated === true;
  const practice = status?.practice === true;
  const free = status?.state === "idle";
  const busy = own.busy ?? (last.asking ? "identify" : null);
  // Another address can always be typed: at that one nobody may be in the way.
  const elsewhere = usedElsewhere(status, wiring.gpib_address.trim()) !== null;
  const held = busy !== null || !free || elsewhere;
  const answered = instrument !== null && instrument.address === stored.gpib_address;
  // Of what was asked last, here or from the lamp: a run that gets there ends it.
  const failed: unknown = own.failed ?? last.failed?.reason ?? null;
  const clear = () => {
    own.clear();
    forgetInstrumentAsk();
  };
  // From the status word that comes with a reading, never from the settings.
  const reported = status?.instrument_state?.reported;

  const type = (key: keyof Wiring, value: string) => setTyped({ ...typed, [key]: value });
  const keep = (next: Wiring) => {
    set((Object.keys(next) as (keyof Wiring)[]).filter((key) => next[key] !== stored[key]).map((key) => ({ section: "measurement", key, value: next[key].trim() })));
    setTyped({});
  };

  const scan = () =>
    own.ask("scan", async () => {
      forgetInstrumentAsk();
      setFound(await api.resources(wiring.visa_library, wiring.gpib_interface));
    });
  /** The adapter is on another driver now: the list, and who is at this PC's address when it is in it. */
  const lookAgain = () =>
    own.ask("scan", async () => {
      forgetInstrumentAsk();
      const reply = await api.resources(stored.visa_library, stored.gpib_interface);
      setFound(reply);
      if (reply.diagnosis === null && status && mayAskAtStart(status, null)) await askInstrument(api, stored.gpib_address);
    });
  const identify = async (address: string) => {
    own.clear();
    if (!(await askInstrument(api, address, wiring))) return;
    // What a search said was about the address before this one.
    setFound((before) => before && { ...before, diagnosis: null });
    if (!practice) keep({ ...wiring, gpib_address: address });
  };
  const practise = (on: boolean) =>
    own.ask("practice", async () => {
      setFound(null);
      forgetInstrumentAsk();
      await holdingStart("Instrument", "being changed", () => api.practice(on));
      if (on) await askInstrument(api, stored.gpib_address);
    });

  const fault = failed instanceof ApiError ? failed.diagnosis : null;
  const terminals = terminalsOf(state.stored?.measurement);
  // A scan or an identify that worked may still have something to say: this
  // PC's address is not in the list, what answered is no SourceMeter.
  const remark = fault ? null : (last.oddity ?? found?.diagnosis ?? null);
  const listed = found?.resources ?? fault?.on_bus ?? [];

  return (
    <Section title="Instrument">
      <div className={styles.instrument} data-known={answered}>
        {answered && instrument.max_source_v !== null ? (
          <div className={styles.reach}>
            <Drawing draw={reachOf(instrument, Number(state.stored?.measurement?.safety_voltage_warn_v))} />
          </div>
        ) : null}
        <p className={styles.model}>
          {answered ? (instrument.model === null ? "Unknown model" : `Keithley ${instrument.model}`) : last.failed?.address === stored.gpib_address ? "No answer" : "Not asked yet"}
          {simulated ? <span className={styles.plate}>Simulated</span> : null}
        </p>
        <dl className={styles.facts}>
          <Fact label="Address" value={stored.gpib_address || "none"} />
          {answered ? (
            <>
              <Fact label="Serial number" value={identityOf(instrument.idn).serial ?? "not given"} />
              <Fact label="Firmware" value={identityOf(instrument.idn).firmware ?? "not given"} />
              {instrument.last_calibrated ? <Fact label="Last calibrated" value={calibratedOn(instrument.last_calibrated)} /> : null}
              {instrument.max_source_v !== null && instrument.max_source_i !== null ? (
                <Fact
                  label="Reaches"
                  value={[formatEngineering(instrument.max_source_v, "V"), formatEngineering(instrument.max_source_i, "A"), ...(instrument.max_power_w === null ? [] : [formatEngineering(instrument.max_power_w, "W")])].join(", ")}
                />
              ) : null}
              {reported ? (
                <Fact label="Reported in the last run" value={`${reported.sense}, ${reported.terminals} terminals, filter ${reported.filter ? "on" : "off"}`} />
              ) : null}
            </>
          ) : (
            <Fact label="Verified" value="No, nothing has answered there since the app started" />
          )}
        </dl>
        <div className={styles.keys}>
          <Key kind={answered ? "plain" : "primary"} disabled={held || !stored.gpib_address} onClick={() => void identify(stored.gpib_address)}>
            {busy === "identify" ? "Asking" : answered ? "Ask again" : "Ask what is there"}
          </Key>
          {practice ? null : (
            // It goes over the whole bus, whatever address is typed below.
            <Key disabled={held || status?.in_use_elsewhere != null} onClick={() => void scan()}>
              {busy === "scan" ? "Looking" : "Find instruments"}
            </Key>
          )}
          {!free && status?.state !== "identifying" && busy === null ? <Reason>A run has the instrument.</Reason> : elsewhere ? <Reason>Another ResistaMet is using the instrument.</Reason> : null}
        </div>
      </div>

      <InTheWay diagnosis={fault ?? remark} held={held} onChanged={() => void lookAgain()} />
      {failed !== null && !fault ? (
        <Notice tone="attention" title="That did not work" action={<Key size="small" onClick={clear}>Close</Key>}>
          <p>{reasonText(failed)}</p>
        </Notice>
      ) : null}

      {found || fault?.on_bus ? (
        <Group title="On the bus">
          {listed.length === 0 ? <p>VISA lists nothing.</p> : null}
          <ul className={styles.found}>
            {listed.filter((address) => !isSerial(address)).map((address) => (
              <li key={address}>
                <span>{address}</span>
                {answered && address === stored.gpib_address ? (
                  <b>In use</b>
                ) : (
                  <Key size="small" disabled={held} aria-label={`Use ${address}`} onClick={() => void identify(address)}>
                    Use
                  </Key>
                )}
              </li>
            ))}
          </ul>
          {listed.some(isSerial) ? <p className={styles.quiet}>Serial ports: {listed.filter(isSerial).join(", ")}</p> : null}
          {found && !simulated ? <p className={styles.quiet}>Answered by {describeBackend(found.backend)}{found.gpib_interface ? `, through ${found.gpib_interface}. Instruments behind it are not listed.` : "."}</p> : null}
        </Group>
      ) : null}

      {practice ? null : (
        <Group title="Set the address by hand">
          <div className={styles.line}>
            <TextField label="Address" figures={26} value={wiring.gpib_address} onChange={(value) => type("gpib_address", value)} disabled={busy !== null || !free} />
            {changed ? (
              <>
                <Key disabled={held || !wiring.gpib_address.trim()} onClick={() => void identify(wiring.gpib_address.trim())}>
                  Ask, then use
                </Key>
                <Key disabled={held || !wiring.gpib_address.trim()} onClick={() => (clear(), keep(wiring))}>
                  Use without asking
                </Key>
              </>
            ) : null}
            <Key aria-expanded={more} onClick={() => setMore(!more)}>
              More
            </Key>
          </div>
          {more ? (
            <div className={styles.line}>
              <Segmented label="VISA" options={VISA.some((v) => v.value === wiring.visa_library) ? VISA : [...VISA, { value: wiring.visa_library, label: wiring.visa_library }]} value={wiring.visa_library} onChange={(value) => type("visa_library", value)} disabled={held} />
              <TextField label="Prologix interface" figures={34} placeholder="PRLGX-ASRL::5::INTFC" value={wiring.gpib_interface} onChange={(value) => type("gpib_interface", value)} disabled={held} />
              <p className={styles.quiet}>
                pyvisa-py reaches a Prologix adapter, a serial link, and an NI USB adapter on a Mac, on Linux and on a Windows PC without NI&rsquo;s driver. The Prologix interface is used with it only: PRLGX-ASRL::5::INTFC for COM5, PRLGX-ASRL::/dev/cu.usbserial-…::INTFC, PRLGX-TCPIP::host::INTFC.
              </p>
            </div>
          ) : null}
        </Group>
      )}

      {practice ? null : (
        <Group title="Terminals">
          <ul className={styles.found}>
            {(Object.keys(MODE_LABEL) as Mode[]).map((mode) => (
              <li key={mode}>
                <span>
                  {MODE_LABEL[mode]}: {sideOf(terminals, mode) ?? "as on the instrument"}
                </span>
              </li>
            ))}
          </ul>
          {Object.keys(terminals).length > 0 ? (
            <Key size="small" disabled={held} onClick={() => set([{ section: "measurement", key: "terminals", value: {} }])}>
              All as on the instrument
            </Key>
          ) : null}
          <p className={styles.quiet}>For this PC and the 2400 series. Chosen beside Start in each measurement.</p>
        </Group>
      )}

      <Group title="Simulated instrument">
        {simulated && !practice ? (
          <p>This program was started on one, and stays on it.</p>
        ) : (
          <div className={styles.line}>
            <Key disabled={held} onClick={() => void practise(!practice)}>
              {practice ? "Back to the real instrument" : "Practice without an instrument"}
            </Key>
            <p>A made-up 100 Ω sample. The screen, every file and its name say simulated, and the files go to a folder of their own. The next launch starts with the real instrument.</p>
          </div>
        )}
      </Group>
    </Section>
  );
}

/** What the model can put out, on the same plane a run is drawn on. */
const reachOf =
  (limits: InstrumentInfo, hazardV: number): Draw =>
  (size) => <Plane face="small" {...size} limits={limits} ask={null} reported={{ source: false, limit: false }} output="off" reading={null} recent={null} hazardV={hazardV} />;

function describeBackend({ kind, version, library }: VisaBackend): string {
  const name = kind === "ivi" ? "the vendor's VISA" : kind === "py" ? "pyvisa-py" : "an unknown VISA";
  return [name, version, kind === "ivi" && library ? `(${library})` : null].filter(Boolean).join(" ");
}
