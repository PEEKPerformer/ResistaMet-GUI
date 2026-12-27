// The frame every view sits in: top bar, mode rail, main area, status log.

import { Fragment, useEffect, useRef, type ReactNode } from "react";
import { version } from "../../../package.json";
import logo from "../../assets/logo.svg";
import type { ViewEntry } from "../../views/registry";
import { Icons } from "../icons";
import { runGoing } from "../../lib/runState";
import { viewIndexForKey } from "../../lib/viewKeys";
import { useSession, clearLog } from "../../state/session";
import { useUi, setView, setLogOpen, setSampleName } from "../../state/ui";
import { BackendNotice } from "../BackendNotice";
import { CutOffNotice } from "../CutOffNotice";
import { OutputNotice } from "../OutputNotice";
import { RunBar } from "./RunBar";
import styles from "./Shell.module.css";

/** The modifier the shortcuts are written with on this keyboard. */
const MOD = /Mac/.test(navigator.platform) ? "⌘" : "Ctrl";

const SECTIONS: ViewEntry["section"][] = ["Measure", "Review"];

interface ShellProps {
  views: readonly ViewEntry[];
  children: ReactNode;
  onOpenSettings: () => void;
  onOpenUser: () => void;
}

export function Shell({ views, children, onOpenSettings, onOpenUser }: ShellProps) {
  const ui = useUi();
  useEffect(() => {
    // A dialog that is open keeps the keyboard, so this waits for it.
    const onKey = (e: KeyboardEvent) => {
      const index = viewIndexForKey(e, views.length);
      if (index === null) return;
      e.preventDefault();
      setView(views[index]!.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [views]);

  return (
    <div className={styles.shell} data-log-closed={!ui.logOpen}>
      <TopBar onOpenSettings={onOpenSettings} onOpenUser={onOpenUser} />
      <NavRail views={views} />
      <main className={styles.main}>
        <RunBar />
        <div className={styles.notices}>
          <BackendNotice />
          <CutOffNotice />
          <OutputNotice />
        </div>
        {children}
      </main>
      <StatusLog />
    </div>
  );
}

function TopBar({ onOpenSettings, onOpenUser }: Pick<ShellProps, "onOpenSettings" | "onOpenUser">) {
  const session = useSession();
  const ui = useUi();
  const running = runGoing(session.status);

  const instrument = session.instrument;
  const backendState = session.backendReachable === false ? "off" : session.connected ? "live" : "warn";
  const backendLabel =
    session.backendReachable === false
      ? "Backend unreachable"
      : session.connected
        ? "Connected"
        : session.backendReachable === null
          ? "Connecting"
          : "Reconnecting";

  return (
    <header className={styles.topbar}>
      <div className={styles.brand}>
        <img src={logo} alt="" />
        <span>ResistaMet</span>
        <span className={styles.brandVersion}>{version}</span>
      </div>

      <div className={styles.sample}>
        <span className={styles.sampleLabel}>Sample</span>
        <input
          className={`${styles.sampleInput} mono`}
          value={ui.sampleName}
          placeholder="name this sample"
          disabled={running}
          onChange={(e) => setSampleName(e.target.value)}
          spellCheck={false}
        />
      </div>

      <div className={styles.chips}>
        <span className={styles.chip} title={instrument ? instrument.idn : "No instrument identified yet"}>
          <Icons.plug />
          {instrument ? (
            <>
              <strong>Keithley {instrument.model}</strong>
              <span className="mono">{instrument.address}</span>
            </>
          ) : (
            "No instrument"
          )}
        </span>
        <span className={styles.chip} title="Connection to the measurement backend">
          <span className={styles.dot} data-state={backendState} />
          {backendLabel}
        </span>
        <button
          className={`${styles.chip} ${styles.chipButton}`}
          onClick={onOpenUser}
          type="button"
          disabled={running}
          title={running ? "The run is filed under its operator" : "Change the operator"}
        >
          <Icons.user />
          <strong>{ui.username ?? "Select user"}</strong>
        </button>
        <button
          className={`${styles.chip} ${styles.chipButton}`}
          onClick={onOpenSettings}
          type="button"
          title="Settings"
        >
          <Icons.settings />
        </button>
      </div>
    </header>
  );
}

function NavRail({ views }: Pick<ShellProps, "views">) {
  const ui = useUi();
  const session = useSession();
  const activeMode = session.status?.mode ?? null;
  const running = runGoing(session.status);

  return (
    <nav className={styles.rail} aria-label="Measurement modes">
      {SECTIONS.map((section) => (
        <Fragment key={section}>
          <div className={styles.railSection}>{section}</div>
          {views
            .filter((entry) => entry.section === section)
            .map(({ id, label, icon }) => {
              const Icon = Icons[icon];
              return (
                <button
                  key={id}
                  type="button"
                  className={styles.railItem}
                  aria-label={label}
                  title={`${label} (${MOD}+${views.findIndex((v) => v.id === id) + 1})`}
                  aria-current={ui.view === id ? "page" : undefined}
                  onClick={() => setView(id)}
                >
                  <Icon />
                  <span>{label}</span>
                  {running && activeMode === id ? <span className={styles.railRunning} /> : null}
                </button>
              );
            })}
        </Fragment>
      ))}
      <div className={styles.railSpacer} />
    </nav>
  );
}

function StatusLog() {
  const { log } = useSession();
  const ui = useUi();
  const bodyRef = useRef<HTMLDivElement>(null);
  const pinnedToBottom = useRef(true);

  useEffect(() => {
    const body = bodyRef.current;
    if (body && pinnedToBottom.current) body.scrollTop = body.scrollHeight;
  }, [log]);

  return (
    <section className={styles.log} aria-label="Status log">
      <div className={styles.logHeader}>
        Log
        <button type="button" onClick={clearLog} title="Clear the log">
          <Icons.trash size={12} /> Clear
        </button>
        <button
          type="button"
          className={styles.logToggle}
          onClick={() => setLogOpen(!ui.logOpen)}
          aria-expanded={ui.logOpen}
        >
          {ui.logOpen ? <Icons.chevronDown size={12} /> : <Icons.chevronUp size={12} />}
          {ui.logOpen ? "Hide" : "Show"}
        </button>
      </div>
      {ui.logOpen ? (
        <div
          className={styles.logBody}
          ref={bodyRef}
          onScroll={(e) => {
            const el = e.currentTarget;
            pinnedToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 8;
          }}
        >
          {log.length === 0 ? <div className={styles.logEmpty}>Nothing yet.</div> : null}
          {log.map((line) => (
            <div key={line.seq + ":" + line.t} className={styles.logLine} data-level={line.level}>
              <span className={styles.logTime}>{formatClock(line.t)}</span>
              <span>
                {line.message}
                {line.count > 1 ? <strong title={`Last at ${formatClock(line.lastT)}`}> ×{line.count}</strong> : null}
              </span>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}

function formatClock(unixSeconds: number): string {
  const d = new Date(unixSeconds * 1000);
  return d.toLocaleTimeString(undefined, { hour12: false });
}
