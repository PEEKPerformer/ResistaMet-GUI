// The cable null of the tab: the number a run would take off, the last one
// measured on this PC's leads, and measuring a new one.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { offeredNull, shownNull, type CableNull, type NullShown } from "../../lib/cableNull";
import { reasonText } from "../../lib/apiError";
import { setCableNull, useCableNull } from "../../state/cableNull";
import { useOverrides } from "../../state/overrides";
import { useUi } from "../../state/ui";
import type { Run } from "../shared/useRun";

const KEY = "res_cable_null";

export interface Nulling {
  /** The backend can measure one. */
  offeredHere: boolean;
  shown: NullShown | null;
  /** Measured here by somebody, and not used on this tab. */
  offered: CableNull | null;
  /** "short": the tips have to be shorted now. */
  step: "idle" | "short" | "measuring";
  busy: boolean;
  problem: string | null;
  fourWire: boolean;
  /** The current it is measured at. */
  amps: number | null;
  begin: () => void;
  cancel: () => void;
  measure: () => void;
  use: (record: CableNull) => void;
  clear: () => void;
}

export function useNulling({ tab: name, onChange, locked }: Pick<Run, "tab" | "onChange" | "locked">): Nulling {
  const api = useApi();
  const { username } = useUi();
  const tab = useOverrides(name);
  const told = useCableNull();
  const record = told ?? null;
  const [step, setStep] = useState<Nulling["step"]>("idle");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    // From a backend without the route nothing is heard, and nothing offered.
    api.cableNull().then(setCableNull, () => undefined);
  }, [api]);

  const current = tab.res_test_current;
  const amps = typeof current === "number" ? current : null;
  const measure = () => {
    if (username === null || amps === null) return;
    setStep("measuring");
    setProblem(null);
    api
      .measureCableNull(username, amps)
      .then(
        (measured) => {
          setCableNull(measured);
          onChange(KEY, measured.resistance_ohm);
        },
        (reason: unknown) => setProblem(reasonText(reason)),
      )
      .finally(() => setStep("idle"));
  };
  return {
    offeredHere: told !== undefined,
    shown: shownNull(tab, record, new Date()),
    offered: offeredNull(tab, record),
    step: locked && step === "short" ? "idle" : step,
    busy: step === "measuring",
    problem,
    fourWire: tab.res_measurement_type === "4-wire",
    amps,
    begin: () => {
      setProblem(null);
      setStep("short");
    },
    cancel: () => setStep("idle"),
    measure,
    use: (measured) => onChange(KEY, measured.resistance_ohm),
    clear: () => onChange(KEY, 0),
  };
}
