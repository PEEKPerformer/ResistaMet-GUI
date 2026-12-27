// The seam between a mode's screen and a named test. A test is its mode's
// screen inside this context: useModeSettings then starts from the test's
// values, the screen's run asks for the test and takes only its runs for its
// own, and Stage draws what the test adds. The views need not know.

import { createContext, useContext } from "react";
import type { Definition, Listed, TestRequest } from "../../generated/tests";
import type { Overrides } from "../../lib/overridesModel";

export const RunTestContext = createContext<Listed | null>(null);
export const useListedTest = (): Listed | null => useContext(RunTestContext);

/** The test a screen is for, with what was entered for it. */
export interface RunTest {
  listed: Listed;
  definition: Definition;
  inputs: Overrides;
  onInput: (name: string, value: unknown) => void;
  /** As a start and a preview ask for it. */
  request: TestRequest;
}
