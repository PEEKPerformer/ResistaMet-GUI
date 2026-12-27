// A mode's view with its run held over it, by itself or inside a named test.

import type { ComponentType } from "react";
import type { Mode } from "../../generated/settings";
import { RunContext, useNewRun } from "./useRun";

export function modeScreen(mode: Mode, View: ComponentType): ComponentType {
  return function ModeScreen() {
    return (
      <RunContext value={useNewRun(mode)}>
        <View />
      </RunContext>
    );
  };
}
