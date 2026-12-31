// The GPIB adapter of a Windows PC, where somebody has to decide whose driver it
// is on: one without a driver, or one that ResistaMet has. An adapter on NI's
// driver works as it is and is not mentioned. On a Mac and on Linux there is none.

import { useCallback, useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { GpibAdapter } from "../../generated/session";
import { Key, Notice } from "../../ui";
import { Group } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

export function Adapter({ held, onChanged }: { held: boolean; onChanged: () => void }) {
  const api = useApi();
  const [adapters, setAdapters] = useState<GpibAdapter[]>([]);
  const [restart, setRestart] = useState(false);
  const { busy, error, ask } = useAsk<string>();

  const look = useCallback(() => {
    // Nothing to say where it cannot be asked: the scan says what is wrong.
    api.gpibAdapters().then(setAdapters, () => setAdapters([]));
  }, [api]);
  useEffect(look, [look, held]);

  const change = async ({ instance_id }: GpibAdapter, step: "use" | "give-back") => {
    await ask(instance_id, async () => {
      const after = await api.changeAdapterDriver(instance_id, step);
      setRestart(after.restart);
      if (!after.restart) onChanged();
    });
    look();
  };

  const shown = adapters.filter(({ driver, other_available }) => driver === "none" || (driver === "own" && other_available));
  if (shown.length === 0 && error === null && !restart) return null;
  return (
    <Group title="GPIB adapter">
      {shown.map((adapter) =>
        adapter.driver === "none" ? (
          <div key={adapter.instance_id}>
            <p>{adapter.name} is plugged in, and Windows has no driver for it.</p>
            <div className={styles.line}>
              <Key kind="primary" disabled={held || busy !== null} onClick={() => void change(adapter, "use")}>
                {busy === adapter.instance_id ? "Waiting for Windows" : "Use this adapter"}
              </Key>
              <p className={styles.quiet}>With ResistaMet&rsquo;s own driver. Nothing is downloaded, and Windows asks for an administrator. LabVIEW and other programs need the driver from NI instead.</p>
            </div>
          </div>
        ) : (
          <div key={adapter.instance_id}>
            <p>{adapter.name} is on ResistaMet&rsquo;s own driver. Other programs, such as LabVIEW and NI MAX, cannot use it.</p>
            <Key size="small" disabled={held || busy !== null} onClick={() => void change(adapter, "give-back")}>
              {busy === adapter.instance_id ? "Waiting for Windows" : "Give it back to NI's driver"}
            </Key>
          </div>
        ),
      )}
      {error ? <Notice tone="attention" title={error} /> : null}
      {restart ? <Notice tone="attention" title="Restart the PC to finish." /> : null}
    </Group>
  );
}
