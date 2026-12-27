// The rail: tests, manual modes, results, and who is measuring. What is in it
// comes from the app's registry; the rail only draws the entries.

import { ModeIcon, type Movement } from "../../instrument/plane/Plane";
import { Key } from "../../ui";
import { Brand } from "./Brand";
import styles from "./Rail.module.css";

export interface RailEntry<Id extends string = string> {
  id: Id;
  label: string;
  icon: Movement;
}

export interface RailGroup<Id extends string = string> {
  label: string;
  /** Named tests: their settings are fixed, and their icons are boxed. */
  tests?: boolean | undefined;
  entries: readonly RailEntry<Id>[];
}

export interface RailProps<Id extends string> {
  groups: readonly RailGroup<Id>[];
  /** At the foot, over the operator: Results, Settings. */
  foot?: readonly RailEntry<Id>[] | undefined;
  /** Under them: the log's drawer. */
  log?: { open: boolean; onToggle: () => void } | undefined;
  current: Id | null;
  /** The entry whose run is on. */
  live?: Id | null | undefined;
  onGo: (id: Id) => void;
  operator: {
    name: string | null;
    /** Absent during a run, which keeps the operator it was started by. */
    onChange?: (() => void) | undefined;
  };
}

export function Rail<Id extends string>({ groups, foot = [], log, current, live = null, onGo, operator }: RailProps<Id>) {
  const entry = ({ id, label, icon }: RailEntry<Id>, test = false) => (
    <li key={id}>
      <button type="button" className={styles.entry} aria-current={id === current ? "page" : undefined} onClick={() => onGo(id)}>
        <ModeIcon name={icon} test={test} />
        <span>{label}</span>
        {id === live ? <i className={styles.live} role="img" aria-label="running" /> : null}
      </button>
    </li>
  );
  return (
    <nav className={styles.rail} aria-label="Measurements">
      <Brand />
      <div className={styles.groups}>
        {groups.map((group) => (
          <section key={group.label} aria-label={group.label}>
            <h2 className={styles.heading}>{group.label}</h2>
            <ul>{group.entries.map((e) => entry(e, group.tests))}</ul>
          </section>
        ))}
      </div>
      <ul className={styles.foot}>
        {foot.map((e) => entry(e))}
        {log ? (
          <li>
            <button type="button" className={styles.entry} aria-expanded={log.open} onClick={log.onToggle}>
              <ModeIcon name="log" />
              <span>Log</span>
            </button>
          </li>
        ) : null}
      </ul>
      <div className={styles.operator}>
        <div>
          <small>{operator.onChange ? "Operator" : "Operator of this run"}</small>
          <span>{operator.name ?? "none"}</span>
        </div>
        {operator.onChange ? (
          <Key size="small" aria-label="Change operator" onClick={operator.onChange}>
            Change
          </Key>
        ) : null}
      </div>
    </nav>
  );
}
