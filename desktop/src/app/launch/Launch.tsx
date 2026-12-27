// What is asked before anything is measured, one question at a time: settings
// that cannot be read, where the files go, and who is measuring. The last two
// are one page on a first launch. Not during a run, whose files are filed
// already.

import { useState } from "react";
import { shouldAskForDataFolder } from "../../lib/dataFolder";
import { runGoing } from "../../lib/runState";
import { dataFolderDismissed, dismissDataFolder, useDataFolder } from "../../state/dataFolder";
import { useSession } from "../../state/session";
import { setUsername, useUi } from "../../state/ui";
import { focusIsNowhere } from "../../ui";
import { FolderDialog } from "../../views/settings/Folder";
import { useApi } from "../AppContext";
import { FirstLaunch } from "./FirstLaunch";
import { UnreadableSettings } from "./UnreadableSettings";
import { useConfigStatus } from "./useConfigStatus";
import { useOperators } from "./useOperators";
import { WhoIsMeasuring } from "./WhoIsMeasuring";

export function Launch({ changingOperator, onOperator }: { changingOperator: boolean; onOperator: () => void }) {
  const api = useApi();
  const { username } = useUi();
  const going = runGoing(useSession().status);
  const config = useConfigStatus();
  const dataFolder = useDataFolder();
  const [folderDismissed, setFolderDismissed] = useState(false);
  const asking = changingOperator || username === null;
  const ready = !going && config.asked && !config.pending;
  const operators = useOperators(ready && asking);

  if (going || !config.asked) return null;
  if (config.pending) return <UnreadableSettings config={config} />;

  const folderSettled = () => {
    if (dataFolder !== null) dismissDataFolder(dataFolder);
    setFolderDismissed(true);
  };
  const choose = async (name: string) => {
    await api.addUser(name);
    setUsername(name);
    onOperator();
    // On to the next thing that is needed, once the dialog has let go of the
    // keyboard: a name for the sample.
    requestAnimationFrame(() => {
      if (!focusIsNowhere()) return;
      const labels = [...document.querySelectorAll<HTMLLabelElement>("main label")];
      labels.find((label) => label.textContent === "Sample")?.control?.focus();
    });
  };

  // Which question comes first depends on whether anybody is here yet.
  if (username === null && operators === null) return null;
  if (username === null && operators?.users.length === 0 && operators.error === null) {
    const first = async (name: string) => {
      // Going on is the answer to where the files go, too.
      folderSettled();
      await choose(name);
    };
    return <FirstLaunch folder={dataFolder?.managed ? dataFolder : null} onName={first} />;
  }
  if (dataFolder !== null && shouldAskForDataFolder(dataFolder, folderDismissed || dataFolderDismissed(dataFolder))) {
    return <FolderDialog state={dataFolder} onClose={folderSettled} />;
  }
  return asking && operators !== null ? <WhoIsMeasuring operators={operators} onChoose={choose} onClose={onOperator} /> : null;
}
