// The settings of the operator's profile and of this computer. Closing goes
// back to the view they were opened from.

import { RefusalScopeContext } from "../../components/ui/EngineeringInput";
import { SettingsDialog } from "../../components/dialogs/SettingsDialog";
import { leaveSettings } from "../../state/ui";
import { Stage } from "../shared/Stage";

export function SettingsView() {
  return (
    <Stage>
      <RefusalScopeContext.Provider value="profile">
        <SettingsDialog onClose={leaveSettings} />
      </RefusalScopeContext.Provider>
    </Stage>
  );
}
