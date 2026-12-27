import { useEffect, useState } from "react";
import { version } from "../../../package.json";
import { useApi } from "../../app/AppContext";
import type { Health } from "../../generated/session";
import { buildText, citation, COPYRIGHT, LICENCE, REPOSITORY, TYPEFACE } from "../../lib/about";
import { inTauri, invokeShell } from "../../shell/tauri";
import { Key } from "../../ui";
import { Group, Section } from "./Section";
import styles from "./settings.module.css";

export function About() {
  const api = useApi();
  const [health, setHealth] = useState<Health | null>(null);
  const [logs, setLogs] = useState<string | null>(null);
  useEffect(() => void api.health().then(setHealth, () => setHealth(null)), [api]);
  useEffect(() => {
    if (inTauri()) void invokeShell<string>("log_folder").then(setLogs, () => setLogs(null));
  }, []);
  const cite = citation(version);
  return (
    <Section title="About">
      <dl className={styles.facts}>
        <Row label="ResistaMet" value={version} />
        <Row label="Measurement backend" value={health?.version ?? "not answering"} />
        <Row label="Commit" value={health ? buildText(health) : "not known"} />
        <Row label="Logs" value={logs ?? "in the terminal the backend was started from"} />
      </dl>
      <Group title="To cite">
        <div className={styles.line}>
          <p className={styles.cite}>{cite}</p>
          <Copy text={cite} />
        </div>
      </Group>
      <Group title="Licence">
        <p>
          {LICENCE}. {COPYRIGHT}.
        </p>
        <p>Typeface: {TYPEFACE}.</p>
        <p className={styles.path}>{REPOSITORY}</p>
      </Group>
    </Section>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function Copy({ text }: { text: string }) {
  const [said, setSaid] = useState("Copy");
  return (
    <Key size="small" onClick={() => void navigator.clipboard.writeText(text).then(() => setSaid("Copied"), () => setSaid("Not copied"))}>
      {said}
    </Key>
  );
}
