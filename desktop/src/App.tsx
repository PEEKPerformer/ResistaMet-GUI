import { useEffect, useState } from "react";
import { AppProvider } from "./app/AppContext";
import { AppRail } from "./app/AppRail";
import { AppRunBar } from "./app/AppRunBar";
import { ShellContext, useNewShell } from "./app/shell";
import { Launch } from "./app/launch/Launch";
import { Startup } from "./app/launch/Startup";
import { useTellSeenOff } from "./app/incidents/useTellSeenOff";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Frame } from "./frame";
import { runGoing } from "./lib/runState";
import { followTheme } from "./lib/theme";
import { useSession } from "./state/session";
import { useUi } from "./state/ui";
import { VIEWS } from "./views/registry";
import { Stage } from "./views/shared/Stage";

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
  const { status } = useSession();
  const shell = useNewShell();
  const [changingOperator, setChangingOperator] = useState(false);
  useTellSeenOff();
  const going = runGoing(status);
  useEffect(() => {
    if (going) setChangingOperator(false);
  }, [going]);

  const View = (VIEWS.find((v) => v.id === ui.view) ?? VIEWS[0]!).component;
  return (
    <ShellContext.Provider value={shell}>
      <Frame
        rail={<AppRail onChangeOperator={() => setChangingOperator(true)} />}
        bar={<AppRunBar stop={shell.stop} commands={shell.commands} />}
        // Not over a question a run waits on: that one comes first, and what
        // is open here is as it was left when it has its answer.
        over={
          <div hidden={status?.pending_prompt != null}>
            <Launch changingOperator={changingOperator} onOperator={() => setChangingOperator(false)} />
          </div>
        }
      >
        {/* Around the view only: when one breaks, the run bar with Stop, the
            rail and a question from a run stay. Leaving the view clears it. */}
        <ErrorBoundary scope="this view" key={ui.view} around={(broken) => <Stage>{broken}</Stage>}>
          <View />
        </ErrorBoundary>
      </Frame>
    </ShellContext.Provider>
  );
}
