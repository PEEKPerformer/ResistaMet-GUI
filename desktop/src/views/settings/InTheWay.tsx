// What is in the way of the instrument, and the GPIB adapter of a Windows PC
// where somebody has to decide whose driver it is on: one without a driver, or
// one that ResistaMet has. An adapter on NI's driver works as it is and is not
// mentioned. On a Mac and on Linux there is none.

import { useCallback, useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { DocumentationLink } from "../../app/DocumentationLink";
import type { ConnectionDiagnosis, GpibAdapter } from "../../generated/session";
import { HELP } from "../../lib/documentation";
import { Key, Notice } from "../../ui";
import { Group } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

type Step = "use" | "give-back";

export function InTheWay({ diagnosis, held, onChanged }: { diagnosis: ConnectionDiagnosis | null; held: boolean; onChanged: () => void }) {
  const api = useApi();
  const [adapters, setAdapters] = useState<GpibAdapter[]>([]);
  const [restart, setRestart] = useState(false);
  const { busy, error, ask } = useAsk<string>();

  const look = useCallback(() => {
    // Nothing to say where it cannot be asked: the diagnosis says what is wrong.
    api.gpibAdapters().then(setAdapters, () => setAdapters([]));
  }, [api]);
  useEffect(look, [look, held]);

  const change = async ({ instance_id }: GpibAdapter, step: Step) => {
    await ask(instance_id, async () => {
      const after = await api.changeAdapterDriver(instance_id, step);
      setRestart(after.restart);
      if (!after.restart) onChanged();
    });
    look();
  };
  const button = (adapter: GpibAdapter, step: Step, name: string) => (
    <Key kind={step === "use" ? "primary" : undefined} size={step === "use" ? undefined : "small"} disabled={held || busy !== null} onClick={() => void change(adapter, step)}>
      {busy === adapter.instance_id ? "Waiting for Windows" : name}
    </Key>
  );

  const without = adapters.filter(({ driver }) => driver === "none");
  const ours = adapters.filter(({ driver, other_available }) => driver === "own" && other_available);
  return (
    <>
      {without.map((adapter) => (
        <Notice key={adapter.instance_id} tone="attention" title="The GPIB adapter has no driver" action={button(adapter, "use", "Use this adapter")}>
          <p>
            {adapter.name} is plugged in. ResistaMet has a driver for it: nothing is downloaded, and Windows asks for an administrator. LabVIEW and other programs need the driver from NI instead. <DocumentationLink place={HELP.adapterDriver}>Which of the two</DocumentationLink>
          </p>
        </Notice>
      ))}
      {diagnosis && !(diagnosis.code === "adapter_without_driver" && without.length > 0) ? (
        <Notice tone="attention" title={diagnosis.title}>
          <p>
            {diagnosis.next_step} <DocumentationLink place={HELP.notReached}>What to do</DocumentationLink>
          </p>
          {diagnosis.identity ? <p className={styles.quiet}>It answered: {diagnosis.identity}</p> : null}
        </Notice>
      ) : null}
      {error ? <Notice tone="attention" title={error} /> : null}
      {restart ? <Notice tone="attention" title="Restart the PC to finish." /> : null}
      {ours.map((adapter) => (
        <Group key={adapter.instance_id} title="GPIB adapter">
          <p>{adapter.name} is on ResistaMet&rsquo;s own driver. Other programs, such as LabVIEW and NI MAX, cannot use it.</p>
          {button(adapter, "give-back", "Give it back to NI's driver")}
        </Group>
      ))}
    </>
  );
}
