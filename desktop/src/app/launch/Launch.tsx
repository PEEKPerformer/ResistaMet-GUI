// What is asked before anything is measured, one question at a time: settings
// that cannot be read, where the files go, and who is measuring. Not during a
// run, whose files are filed already.

import { useState } from "react";
import { DataFolderDialog } from "../../components/dialogs/DataFolderDialog";
import { shouldAskForDataFolder } from "../../lib/dataFolder";
import { runGoing } from "../../lib/runState";
import { dataFolderDismissed, dismissDataFolder, useDataFolder } from "../../state/dataFolder";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { UnreadableSettings } from "./UnreadableSettings";
import { useConfigStatus } from "./useConfigStatus";
import { WhoIsMeasuring } from "./WhoIsMeasuring";

export function Launch({ changingOperator, onOperator }: { changingOperator: boolean; onOperator: () => void }) {
  const ui = useUi();
  const going = runGoing(useSession().status);
  const config = useConfigStatus();
  const dataFolder = useDataFolder();
  const [folderDismissed, setFolderDismissed] = useState(false);

  if (going || !config.asked) return null;
  if (config.pending) return <UnreadableSettings config={config} />;
  if (dataFolder !== null && shouldAskForDataFolder(dataFolder, folderDismissed || dataFolderDismissed(dataFolder))) {
    const close = () => {
      dismissDataFolder(dataFolder);
      setFolderDismissed(true);
    };
    return <DataFolderDialog state={dataFolder} onClose={close} />;
  }
  return changingOperator || ui.username === null ? <WhoIsMeasuring onClose={onOperator} /> : null;
}
