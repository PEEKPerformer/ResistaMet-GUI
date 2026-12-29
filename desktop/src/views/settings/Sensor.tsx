// The auxiliary sensor a run logs beside its readings: which, where, and what
// it says now.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { CommitField } from "../../components/forms/CommitField";
import type { SensorDriver } from "../../generated/session";
import { SENSOR } from "../../lib/profileFields";
import { readAt, type SensorRead } from "../../lib/sensorRead";
import { useSession } from "../../state/session";
import { Key, Notice, Reason, Select, Stat, Stats, Switch } from "../../ui";
import { useForm } from "./form";
import { Group, Section } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";
import { clockTime } from "../../lib/format";

const label = (key: string) => SENSOR.find((spec) => spec.key === key)!.label;

export function Sensor() {
  const api = useApi();
  const { status } = useSession();
  const { valueOf, set, state } = useForm();
  const [drivers, setDrivers] = useState<SensorDriver[]>([]);
  const [ports, setPorts] = useState<string[]>([]);
  const [last, setLast] = useState<SensorRead | null>(null);
  const { busy, error, ask } = useAsk<"ports" | "read">();
  useEffect(() => void api.sensors().then(setDrivers, () => undefined), [api]);

  const value = (key: string) => valueOf("measurement", key);
  const put = (key: string) => (next: unknown) => set([{ section: "measurement", key, value: next }]);
  const driver = String(value("aux_driver") ?? "");
  const address = String(value("aux_address") ?? "");
  const read = readAt(last, driver, address);
  const free = status?.state === "idle";
  // One another program put in the profile is shown as it is, not replaced.
  const known = drivers.some((d) => d.driver === driver);
  const options = [...drivers.map((d) => ({ value: d.driver, label: d.label })), ...(known || !driver ? [] : [{ value: driver, label: driver }])];

  return (
    <Section title="Aux sensor" note="Logged beside each reading of resistance, voltage source, current source and four-point runs. A sweep and a van der Pauw run go without.">
      <Switch label={label("aux_log_enabled")} checked={value("aux_log_enabled") === true} onChange={put("aux_log_enabled")} />
      <div className={styles.line}>
        <Select label={label("aux_driver")} figures={34} options={options} value={driver} onChange={put("aux_driver")} />
        <CommitField label={label("aux_address")} figures={18} value={address} onChange={put("aux_address")} />
        <Key
          disabled={busy !== null || !free}
          onClick={() =>
            void ask("ports", async () => {
              setPorts((await api.resources()).resources.filter((r) => r.toUpperCase().startsWith("ASRL")));
            })
          }
        >
          Find ports
        </Key>
      </div>
      {ports.length > 0 ? (
        <ul className={styles.found}>
          {ports.map((port) => (
            <li key={port}>
              <span>{port}</span>
              {port === address ? (
                <b>In use</b>
              ) : (
                <Key size="small" aria-label={`Use ${port}`} onClick={() => put("aux_address")(port)}>
                  Use
                </Key>
              )}
            </li>
          ))}
        </ul>
      ) : null}
      <Group title="Now">
        <div className={styles.line}>
          <Key disabled={busy !== null || !free || state.storing} onClick={() => void ask("read", async () => setLast({ driver, address, readout: await api.readSensor(driver, address) }))}>
            {busy === "read" ? "Reading" : "Read once"}
          </Key>
          {!free && busy === null ? <Reason>A run has the instrument.</Reason> : null}
          {read ? (
            <Stats>
              {read.channels.map((channel) => (
                <Stat key={channel.key} label={channel.label} value={channel.value === null ? "no value" : `${channel.value} ${channel.unit}`} />
              ))}
              <Stat label="Read" value={clockTime(read.read_at * 1000)} />
            </Stats>
          ) : null}
        </div>
        {read?.fault ? <Reason>The sensor reports a fault: {read.fault}</Reason> : null}
        {error ? (
          <Notice tone="attention" title="No reading">
            <p>{error}</p>
          </Notice>
        ) : null}
      </Group>
    </Section>
  );
}
