// The settings strip's fields, holding what is typed into them.

import { useState } from "react";
import { FixedField, NumberField, Segmented } from "../src/ui";
import { SampleField } from "../src/frame";

export function StripFields({ sample: first = "wafer A3", after }: { sample?: string | undefined; after?: string | undefined }) {
  const [sample, setSample] = useState(first);
  const [amps, setAmps] = useState<number | null>(1e-3);
  const [volts, setVolts] = useState<number | null>(5);
  const [wires, setWires] = useState<2 | 4>(4);
  const [rate, setRate] = useState<number | null>(10);
  return (
    <>
      <SampleField value={sample} onChange={setSample} after={after} invalid={sample === ""} />
      <NumberField label="Current" unit="A" value={amps} onChange={setAmps} min={1e-9} max={1} />
      <NumberField label="Voltage limit" unit="V" digits={2} figures={4} value={volts} onChange={setVolts} min={0.001} max={60} />
      <Segmented
        label="Leads"
        options={[
          { value: 2, label: "2-wire" },
          { value: 4, label: "4-wire" },
        ]}
        value={wires}
        onChange={setWires}
      />
      <NumberField label="Rate" unit="Hz" digits={2} figures={3} value={rate} onChange={setRate} min={0.1} max={50} />
    </>
  );
}

export function MoreFields() {
  return (
    <>
      <FixedField label="Averages" value="5" />
      <FixedField label="Filter" value="moving, 10" />
      <FixedField label="NPLC" value="1" />
    </>
  );
}
