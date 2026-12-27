import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AppProvider } from "./app/AppContext";
import { Shell } from "./components/shell/Shell";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { UserPicker } from "./components/dialogs/UserPicker";
import { PromptDialog } from "./components/dialogs/PromptDialog";
import { SettingsDialog } from "./components/dialogs/SettingsDialog";
import { DataFolderDialog } from "./components/dialogs/DataFolderDialog";
import { RefusalScopeContext } from "./components/ui/EngineeringInput";
import { VIEWS } from "./views/registry";
import { shouldAskForDataFolder } from "./lib/dataFolder";
import { runGoing } from "./lib/runState";
import { followTheme } from "./lib/theme";
import { dataFolderDismissed, dismissDataFolder, useDataFolder } from "./state/dataFolder";
import { useSession } from "./state/session";
import { useUi } from "./state/ui";
import styles from "./App.module.css";

type DialogName = "user" | "settings" | null;

export default function App() {
  const ui = useUi();

  useEffect(
    () =>
      followTheme(ui.theme, window.matchMedia("(prefers-color-scheme: dark)"), (theme) => {
        document.documentElement.dataset.theme = theme;
      }),
    [ui.theme],
  );

  return (
    <AppProvider fallback={({ error }) => <Startup error={error} />}>
      <Workspace />
    </AppProvider>
  );
}

function Workspace() {
  const ui = useUi();
  const session = useSession();
  const [dialog, setDialog] = useState<DialogName>(null);
  const dataFolder = useDataFolder();
  const [folderDismissed, setFolderDismissed] = useState(dataFolderDismissed);

  // No operator, no measuring: the picker opens itself until one is chosen.
  // Never over a run, whose files are filed already and whose Stop it would cover.
  const running = runGoing(session.status);
  const showUserPicker = !running && (dialog === "user" || ui.username === null);
  useEffect(() => {
    if (running) setDialog((open) => (open === "user" ? null : open));
  }, [running]);
  // A question the run is blocked on goes on top of whatever is open, and
  // leaves it as it was: a dialog that was closed for it lost its edits.
  const prompt = session.status?.pending_prompt ?? null;
  const View = (VIEWS.find((v) => v.id === ui.view) ?? VIEWS[0]!).component;

  return (
    <>
      <Shell views={VIEWS} onOpenSettings={() => setDialog("settings")} onOpenUser={() => setDialog("user")}>
        {/* Around the view only: when one breaks, the run bar with Stop, the
            other views and the log stay. Leaving the view clears it. */}
        <ErrorBoundary scope="this view" key={ui.view}>
          <View />
        </ErrorBoundary>
      </Shell>
      {dataFolder !== null && shouldAskForDataFolder(dataFolder, folderDismissed) ? (
        // An installed app says where the files go before anything is measured.
        <DataFolderDialog
          state={dataFolder}
          onClose={() => {
            dismissDataFolder();
            setFolderDismissed(true);
          }}
        />
      ) : showUserPicker ? (
        <UserPicker onClose={() => setDialog(null)} />
      ) : dialog === "settings" ? (
        <RefusalScopeContext.Provider value="profile">
          <SettingsDialog onClose={() => setDialog(null)} />
        </RefusalScopeContext.Provider>
      ) : null}
      {prompt ? createPortal(<PromptDialog prompt={prompt} key={prompt.prompt_id} />, document.body) : null}
    </>
  );
}

function Startup({ error }: { error: string | null }) {
  return (
    <div className={styles.startup}>
      <div className={styles.startupCard} data-error={error !== null}>
        {error === null ? (
          <>
            <div className={styles.spinner} />
            <div>Starting the measurement backend…</div>
          </>
        ) : (
          <>
            <div className={styles.startupTitle}>The measurement backend did not start</div>
            <pre className={styles.startupError}>{error}</pre>
          </>
        )}
      </div>
    </div>
  );
}
