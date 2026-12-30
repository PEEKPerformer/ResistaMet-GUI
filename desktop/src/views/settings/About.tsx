import { useEffect, useState } from "react";
import { version } from "../../../package.json";
import { useApi } from "../../app/AppContext";
import { DocumentationLink } from "../../app/DocumentationLink";
import type { Health } from "../../generated/session";
import { buildText, citation, COPYRIGHT, LICENCE, REPOSITORY, TYPEFACE } from "../../lib/about";
import { inTauri, invokeShell } from "../../shell/tauri";
import { Key } from "../../ui";
import { Fact, Group, Section } from "./Section";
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
        <Fact label="ResistaMet" value={version} />
        <Fact label="Measurement backend" value={health?.version ?? "not answering"} />
        <Fact label="Commit" value={health ? buildText(health) : "not known"} />
        <Fact label="Logs" value={logs ?? "in the terminal the backend was started from"} />
      </dl>
      <p>
        <DocumentationLink>Documentation</DocumentationLink>
      </p>
      <Group title="To cite">
        <div className={styles.line}>
          <p className={styles.cite}>{cite}</p>
          <Copy text={cite} />
        </div>
      </Group>
      <Group title="License">
        <p>
          {LICENCE}. {COPYRIGHT}.
        </p>
        <p>Typeface: {TYPEFACE}.</p>
        <p className={styles.path}>{REPOSITORY}</p>
        <Licences />
      </Group>
    </Section>
  );
}

/** Of every package in the installer, which their licences ask to go with it. */
function Licences() {
  const [text, setText] = useState<string | null>(null);
  const show = async () => {
    const reply = await fetch("/THIRD_PARTY.txt");
    setText(reply.ok ? await reply.text() : `Not found: ${reply.url}`);
  };
  return (
    <>
      <div>
        <Key size="small" aria-pressed={text !== null} onClick={() => (text === null ? void show() : setText(null))}>
          All licenses
        </Key>
      </div>
      {text === null ? null : (
        <pre className={styles.licences} tabIndex={0} aria-label="All licenses">
          {text}
        </pre>
      )}
    </>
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
