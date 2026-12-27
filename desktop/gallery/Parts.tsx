// The primitives in every state, on the panel (left) and in the display
// (right).

import { useState } from "react";
import {
  Base,
  FixedField,
  Key,
  Notice,
  NumberField,
  Readout,
  Reason,
  Segmented,
  Select,
  Stat,
  Stats,
  Switch,
  Table,
  TextField,
} from "../src/ui";
import { STATS } from "./data";

interface Spot {
  number: string;
  rs: string;
  note: string;
  out: boolean;
}

const SPOTS: Spot[] = [
  { number: "1", rs: "452.1", note: "", out: false },
  { number: "2", rs: "454.0", note: "", out: false },
  { number: "3", rs: "611.7", note: "near the edge", out: true },
];

export function Parts() {
  return (
    <Base>
      <div className="sheet">
        <Keys />
        <Fields />
        <Numbers />
        <Rows />
      </div>
    </Base>
  );
}

function Keys() {
  const [on, setOn] = useState(true);
  return (
    <section aria-label="Keys">
      <Key>Pause</Key>
      <Key aria-pressed="true">Resume</Key>
      <Key size="small">Log</Key>
      <Key disabled>Pause</Key>
      <Key kind="primary" size="large">
        Start
      </Key>
      <Key kind="primary" size="large" aria-disabled="true">
        Start
      </Key>
      <Key kind="hazard" size="large">
        Turn on 60 V
      </Key>
      <Key kind="stop" size="large">
        Stop
      </Key>
      <Switch label="Filter" checked={on} onChange={setOn} />
      <Switch label="Autozero" checked={!on} onChange={(next) => setOn(!next)} />
      <Switch label="Fixed by the test" checked disabled onChange={setOn} />
      <Reason>The voltage limit is above 60 V.</Reason>
      <Reason onGo={() => undefined}>Name the sample.</Reason>
    </section>
  );
}

function Fields() {
  const [name, setName] = useState("wafer A3");
  const [amps, setAmps] = useState<number | null>(1e-3);
  const [wires, setWires] = useState("4");
  const [silicon, setSilicon] = useState("n");
  return (
    <section aria-label="Fields">
      <TextField label="Sample" value={name} onChange={setName} />
      <TextField label="Sample" value="" placeholder="name" invalid onChange={setName} />
      <NumberField label="Current" unit="A" value={amps} onChange={setAmps} min={0} max={1} />
      <NumberField label="Averages" value={5} onChange={() => undefined} figures={3} />
      <NumberField label="Stop after" unit="s" nullable placeholder="until stopped" value={null} onChange={() => undefined} figures={9} />
      <Segmented
        label="Leads"
        options={[
          { value: "2", label: "2-wire" },
          { value: "4", label: "4-wire" },
        ]}
        value={wires}
        onChange={setWires}
      />
      <Select
        label="Dopant"
        options={[
          { value: "n", label: "n-type silicon" },
          { value: "p", label: "p-type silicon" },
        ]}
        value={silicon}
        onChange={setSilicon}
      />
      <FixedField label="Rate" value="10 Hz" />
    </section>
  );
}

function Numbers() {
  return (
    <section className="glass" aria-label="Readouts">
      <Readout size="medium" unit="Ω" reading={{ value: 102.4081, u: 0.0614 }} />
      <Readout size="small" unit="Ω" reading={{ value: 1234.4, u: 25 }} />
      <Readout size="small" unit="A" reading={{ value: -1.23456e-8 }} />
      <Readout size="small" unit="Ω" reading={{ value: 5012, bound: "≥" }} />
      <Readout size="small" unit="Ω" reading={{ value: null }} />
      <Readout size="small" unit="Ω" reading={{ value: 9.9e37 }} />
      <Readout size="small" unit="Ω" reading={{ value: 102.4081, u: 0.0614 }} state="lost" />
      <Stats>
        {STATS.map((stat) => (
          <Stat key={stat.label} {...stat} />
        ))}
      </Stats>
    </section>
  );
}

function Rows() {
  const [spot, setSpot] = useState("2");
  return (
    <section className="glass" aria-label="Tables and notices">
      <Table
        label="Spots"
        columns={[
          { id: "number", head: "Spot", text: true, cell: (row) => row.number },
          { id: "rs", head: "Rs, Ω/sq", cell: (row) => row.rs },
          { id: "note", head: "Note", text: true, minor: true, cell: (row) => row.note },
        ]}
        rows={SPOTS}
        rowKey={(row) => row.number}
        selected={spot}
        onSelect={(row) => setSpot(row.number)}
        excluded={(row) => row.out}
      />
      <Notice tone="attention" title="At the 5 V limit" action={<Key>Lower the current</Key>}>
        480 µA flows, not 1 mA.
      </Notice>
      <Notice tone="alarm" title="No answer from GPIB 24">
        Check the cable and that the instrument is on.
      </Notice>
    </section>
  );
}
